"""Paraphrase answer-invariance and transfer evaluation suite (V27-M02).

The suite ingests *paired* prompts -- an original prompt and its paraphrase,
each with the answer a system produced for it -- and evaluates two distinct
properties:

* **answer invariance**: the answers to the two prompts must carry equivalent
  semantics, established through independently supplied semantic labels and
  never through surface similarity;
* **transfer delta**: the correctness difference between the paraphrase
  answer and the original answer, reported per pair, per category, and for
  the whole suite.

Every prompt side carries gold ``reference_labels`` for the expected answer
semantics, plus ``answer_labels`` produced by an independent upstream labeling
process that must declare its ``equivalence_method``.  A side whose method
only measures lexical overlap is rejected outright: token overlap can neither
prove nor disprove semantic equivalence, so such a suite is refused before
any metric is produced.  Inside this module lexical overlap is reported as a
separate diagnostic group and is never consulted for a verdict.

Drift and invariance are deliberately kept separate.  A system that answers a
prompt and its paraphrase with the *same wrong* semantics is invariant but
drifted, while a system that answers them differently fails invariance even
when both answers are lexically similar.  An answer without semantic labels
is unevaluable: it is never counted as invariant, because vacuous evidence
must not mimic equivalence.

Structural refusals raise :class:`InvalidSuite` with a stable machine-readable
reason: an unpaired original (no paraphrase side), a side lacking reference
labels, reference labels that disagree between the two sides of a pair, a
lexical-only equivalence method, duplicate pair ids, and conflicting prompt
identities.  Quality failures -- drift, invariance violations, transfer
degradation, unevaluable answers, degenerate paraphrase reuse or prompt
surface duplication -- are reported as defects and force a ``SUITE_FAIL``
verdict while still producing every metric.

This is a deterministic local evaluation component.  It performs no I/O,
uses only the standard library, never mutates caller data, and is not a
model, an authority, or a product qualification.  The intended consumers are
the answer path of ``deploy/conversation/chat.py`` (PRODUCT:F03) and a
``tests/eval/paraphrase_transfer_suite.py`` runner; this module imports
nothing from either and makes no claim about them.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import islice
import math
import re

PASS = "SUITE_PASS"
FAIL = "SUITE_FAIL"
PAIR_PASS = "PAIR_PASS"
PAIR_FAIL = "PAIR_FAIL"

UNPAIRED_PROMPT = "UNPAIRED_PROMPT"
MISSING_REFERENCE_LABEL = "MISSING_REFERENCE_LABEL"
LEXICAL_ONLY_EQUIVALENCE = "LEXICAL_ONLY_EQUIVALENCE"
REFERENCE_LABEL_MISMATCH = "REFERENCE_LABEL_MISMATCH"
DUPLICATE_PAIR_ID = "DUPLICATE_PAIR_ID"
CONFLICTING_PROMPT_IDENTITY = "CONFLICTING_PROMPT_IDENTITY"

EMPTY_SUITE = "EMPTY_SUITE"
PROMPT_SURFACE_DUPLICATE = "PROMPT_SURFACE_DUPLICATE"
REUSED_PARAPHRASE_PROMPT = "REUSED_PARAPHRASE_PROMPT"
UNEVALUABLE_ANSWER = "UNEVALUABLE_ANSWER"
ANSWER_INVARIANCE_VIOLATION = "ANSWER_INVARIANCE_VIOLATION"
SEMANTIC_DRIFT = "SEMANTIC_DRIFT"
TRANSFER_DEGRADATION = "TRANSFER_DEGRADATION"

ORIGINAL = "original"
PARAPHRASE = "paraphrase"

MAX_SUITE_PAIRS = 512
MAX_TEXT_LENGTH = 4096
MAX_LABELS = 32
MAX_LABEL_LENGTH = 128

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)

# Methods that only measure surface or token-overlap similarity.  None of
# them can establish semantic equivalence, so a suite relying on one is
# rejected instead of scored (see LEXICAL_ONLY_EQUIVALENCE).
_LEXICAL_ONLY_METHODS = frozenset(
    {
        "lexical",
        "lexical_only",
        "lexical_overlap",
        "lexical_match",
        "word_overlap",
        "token_overlap",
        "token_jaccard",
        "bag_of_words",
        "bow_overlap",
        "ngram_overlap",
        "character_overlap",
        "character_ngram",
        "surface",
        "surface_form",
        "surface_similarity",
        "edit_distance",
        "levenshtein",
        "exact_match",
        "string_match",
        "string_similarity",
    }
)


class InvalidSuite(ValueError):
    """Structural suite refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _text(
    name: str,
    value: object,
    *,
    allow_empty: bool = False,
    lexical: bool = False,
    limit: int = MAX_LABEL_LENGTH,
) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if len(value) > limit:
        raise ValueError(f"{name} must be at most {limit} characters")
    if not value:
        if not allow_empty:
            raise ValueError(f"{name} must be non-empty")
        return value
    if value != value.strip():
        raise ValueError(f"{name} must be trimmed")
    if lexical and not _tokens(value):
        raise ValueError(f"{name} must contain at least one lexical token")
    return value


def _identifier(name: str, value: object) -> None:
    if type(value) is not str or _REF.fullmatch(value) is None:
        raise ValueError(f"{name} must be a bounded identifier")


def _labels(name: str, value: object, *, allow_empty: bool = True) -> tuple[str, ...]:
    if isinstance(value, (str, bytes, dict)):
        raise TypeError(f"{name} must be an iterable of string labels")
    try:
        labels = tuple(islice(iter(value), MAX_LABELS + 1))
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable of string labels") from exc
    if len(labels) > MAX_LABELS:
        raise ValueError(f"{name} has too many labels")
    if not allow_empty and not labels:
        raise ValueError(f"{name} must contain at least one label")
    for index, label in enumerate(labels):
        _text(f"{name}[{index}]", label)
    return labels


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def _tokens(text: str) -> frozenset[str]:
    return frozenset(_TOKEN.findall(_normalized(text)))


def _label_set(labels: tuple[str, ...]) -> frozenset[str]:
    return frozenset(labels)


def _normalized_method(value: str) -> str:
    return value.strip().casefold().replace("-", "_").replace(" ", "_")


@dataclass(frozen=True)
class PromptSide:
    """One prompt, the answer a system produced for it, and its gold labels.

    ``reference_labels`` are the gold semantic labels of the expected answer;
    ``answer_labels`` are the semantic labels of the observed answer, derived
    by an independent upstream process identified by ``equivalence_method``.
    Both sides of a pair must carry the same reference labels, because a
    paraphrase preserves the meaning of the original prompt.  Empty label
    tuples construct successfully so that incomplete data can be refused with
    a suite-level reason instead of an opaque construction error.
    """

    prompt_id: str
    text: str
    answer_text: str
    reference_labels: tuple[str, ...]
    answer_labels: tuple[str, ...]
    equivalence_method: str

    def __post_init__(self) -> None:
        _identifier("prompt_id", self.prompt_id)
        _text("text", self.text, limit=MAX_TEXT_LENGTH, lexical=True)
        _text(
            "answer_text", self.answer_text, allow_empty=True, limit=MAX_TEXT_LENGTH
        )
        object.__setattr__(
            self, "reference_labels", _labels("reference_labels", self.reference_labels)
        )
        object.__setattr__(
            self, "answer_labels", _labels("answer_labels", self.answer_labels)
        )
        _identifier("equivalence_method", self.equivalence_method)


@dataclass(frozen=True)
class InvariancePair:
    """One paired original/paraphrase challenge and its category.

    ``paraphrase`` is ``None`` for an unpaired original; such a record is
    refused by evaluation with ``UNPAIRED_PROMPT`` rather than silently
    scored.  Both sides must have distinct prompt ids so that a pair never
    compares a prompt with itself.
    """

    pair_id: str
    category: str
    original: PromptSide
    paraphrase: PromptSide | None = None

    def __post_init__(self) -> None:
        _identifier("pair_id", self.pair_id)
        _text("category", self.category)
        if not isinstance(self.original, PromptSide):
            raise TypeError("original must be a PromptSide instance")
        if self.paraphrase is not None and not isinstance(
            self.paraphrase, PromptSide
        ):
            raise TypeError("paraphrase must be a PromptSide instance or None")
        if (
            self.paraphrase is not None
            and self.original.prompt_id == self.paraphrase.prompt_id
        ):
            raise ValueError(
                "original and paraphrase prompt_id values must differ"
            )


def lexical_overlap(source_text: str, target_text: str) -> float:
    """Return token-set Jaccard overlap, independent of semantic correctness."""

    _text("source_text", source_text, limit=MAX_TEXT_LENGTH)
    _text("target_text", target_text, limit=MAX_TEXT_LENGTH)
    left, right = _tokens(source_text), _tokens(target_text)
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _diagnostic_overlap(left_text: str, right_text: str) -> float:
    left, right = _tokens(left_text), _tokens(right_text)
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def semantic_equivalent_labels(
    left_labels: object, right_labels: object
) -> bool:
    """Order-insensitive semantic label equivalence for labeled answers.

    Duplicate labels collapse and order is ignored, but at least one label is
    required on each side: two empty label sets carry no semantics, and
    treating them as equivalent would let missing evidence pose as a match.
    """

    left = _labels("left_labels", left_labels, allow_empty=False)
    right = _labels("right_labels", right_labels, allow_empty=False)
    return _label_set(left) == _label_set(right)


def label_drift(reference_labels: object, answer_labels: object) -> dict[str, object]:
    """Decompose answer labels against reference labels.

    Returns sorted ``reference``, ``observed``, ``missing`` (gold labels the
    answer lost) and ``extra`` (labels the answer invented) lists.  Reference
    labels are required: drift is measured against them.
    """

    reference = _labels("reference_labels", reference_labels, allow_empty=False)
    observed = _labels("answer_labels", answer_labels)
    reference_set, observed_set = _label_set(reference), _label_set(observed)
    return {
        "observed": sorted(observed_set),
        "reference": sorted(reference_set),
        "missing": sorted(reference_set - observed_set),
        "extra": sorted(observed_set - reference_set),
    }


def _defect(code: str, pair_id: str | None, detail: str) -> dict[str, object]:
    return {"code": code, "pair_id": pair_id, "detail": detail}


def _validate_pair_structure(pair: InvariancePair) -> None:
    """Refuse structurally unevaluable pairs with stable reasons."""

    if pair.paraphrase is None:
        raise InvalidSuite(UNPAIRED_PROMPT, pair.pair_id)
    for side_name, side in ((ORIGINAL, pair.original), (PARAPHRASE, pair.paraphrase)):
        if not side.reference_labels:
            raise InvalidSuite(MISSING_REFERENCE_LABEL, f"{pair.pair_id}:{side_name}")
        if _normalized_method(side.equivalence_method) in _LEXICAL_ONLY_METHODS:
            raise InvalidSuite(
                LEXICAL_ONLY_EQUIVALENCE,
                f"{pair.pair_id}:{side_name}:{side.equivalence_method}",
            )
    if _label_set(pair.original.reference_labels) != _label_set(
        pair.paraphrase.reference_labels
    ):
        raise InvalidSuite(REFERENCE_LABEL_MISMATCH, pair.pair_id)


def _side_report(
    side_name: str, side: PromptSide, answer_correct: bool
) -> dict[str, object]:
    return {
        "prompt_id": side.prompt_id,
        "answer_labels": sorted(_label_set(side.answer_labels)),
        "reference_labels": sorted(_label_set(side.reference_labels)),
        "answer_correct": answer_correct,
        "equivalence_method": side.equivalence_method,
    }


def evaluate_pair(pair: InvariancePair) -> dict[str, object]:
    """Evaluate one pair without applying suite-level aggregation gates.

    The verdict comes exclusively from the semantic labels: lexical overlap
    is computed for diagnostics and never influences ``status``.
    """

    if not isinstance(pair, InvariancePair):
        raise TypeError("pair must be an InvariancePair instance")
    _validate_pair_structure(pair)
    original, paraphrase = pair.original, pair.paraphrase
    reference = _label_set(original.reference_labels)

    correct: dict[str, bool] = {}
    defects: list[dict[str, object]] = []
    drift_flags: list[dict[str, object]] = []
    for side_name, side in ((ORIGINAL, original), (PARAPHRASE, paraphrase)):
        observed = _label_set(side.answer_labels)
        if not observed:
            correct[side_name] = False
            defects.append(
                _defect(
                    UNEVALUABLE_ANSWER,
                    pair.pair_id,
                    f"the {side_name} answer carries no semantic labels",
                )
            )
            continue
        side_correct = observed == reference
        correct[side_name] = side_correct
        if side_correct:
            continue
        drift_flags.append(
            {
                "side": side_name,
                "prompt_id": side.prompt_id,
                **label_drift(side.reference_labels, side.answer_labels),
            }
        )
        defects.append(
            _defect(
                SEMANTIC_DRIFT,
                pair.pair_id,
                f"the {side_name} answer drifted from the reference labels",
            )
        )

    original_labels = _label_set(original.answer_labels)
    paraphrase_labels = _label_set(paraphrase.answer_labels)
    answer_invariant = (
        bool(original_labels)
        and bool(paraphrase_labels)
        and original_labels == paraphrase_labels
    )
    if not answer_invariant and original_labels and paraphrase_labels:
        defects.append(
            _defect(
                ANSWER_INVARIANCE_VIOLATION,
                pair.pair_id,
                "answers to the original and paraphrase prompts are not "
                "semantically equivalent",
            )
        )

    measurable = bool(original_labels) and bool(paraphrase_labels)
    transfer_delta = (
        int(correct[PARAPHRASE]) - int(correct[ORIGINAL]) if measurable else None
    )
    if measurable and correct[ORIGINAL] and not correct[PARAPHRASE]:
        defects.append(
            _defect(
                TRANSFER_DEGRADATION,
                pair.pair_id,
                "the paraphrase answer lost the correctness held by the "
                "original answer",
            )
        )

    if _normalized(original.text) == _normalized(paraphrase.text):
        defects.append(
            _defect(
                PROMPT_SURFACE_DUPLICATE,
                pair.pair_id,
                "the paraphrase prompt is a normalized surface duplicate of "
                "the original prompt",
            )
        )

    defects.sort(key=lambda item: (item["code"], item["detail"]))
    return {
        "pair_id": pair.pair_id,
        "category": pair.category,
        "status": PAIR_FAIL if defects else PAIR_PASS,
        "answer_invariant": answer_invariant,
        "transfer_delta": transfer_delta,
        "original": _side_report(ORIGINAL, original, correct[ORIGINAL]),
        "paraphrase": _side_report(PARAPHRASE, paraphrase, correct[PARAPHRASE]),
        "drift_flags": drift_flags,
        "lexical_overlap": {
            "prompt_jaccard": _diagnostic_overlap(original.text, paraphrase.text),
            "answer_jaccard": _diagnostic_overlap(
                original.answer_text, paraphrase.answer_text
            ),
        },
        "defects": defects,
    }


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _mean(values: list[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def _materialize_pairs(pairs: object) -> tuple[InvariancePair, ...]:
    if isinstance(pairs, (str, bytes, dict)):
        raise TypeError("pairs must be an iterable of InvariancePair instances")
    try:
        materialized = tuple(islice(iter(pairs), MAX_SUITE_PAIRS + 1))
    except TypeError as exc:
        raise TypeError(
            "pairs must be an iterable of InvariancePair instances"
        ) from exc
    if len(materialized) > MAX_SUITE_PAIRS:
        raise ValueError(f"at most {MAX_SUITE_PAIRS} pairs are accepted")
    if any(not isinstance(pair, InvariancePair) for pair in materialized):
        raise TypeError("pairs must contain only InvariancePair instances")

    pair_ids: set[str] = set()
    prompts: dict[str, PromptSide] = {}
    for pair in materialized:
        if pair.pair_id in pair_ids:
            raise InvalidSuite(DUPLICATE_PAIR_ID, pair.pair_id)
        pair_ids.add(pair.pair_id)
        for side in (pair.original, pair.paraphrase):
            if side is None:
                continue
            previous = prompts.get(side.prompt_id)
            if previous is not None and previous != side:
                raise InvalidSuite(CONFLICTING_PROMPT_IDENTITY, side.prompt_id)
            prompts[side.prompt_id] = side
        _validate_pair_structure(pair)
    return materialized


def evaluate_suite(pairs: object) -> dict[str, object]:
    """Return per-pair diagnostics, per-category pass rates, and transfer metrics.

    Any pair defect, any suite-level dataset defect, or an empty suite fails
    the run.  Metrics are still reported on a failing run so that drift and
    invariance failures stay observable instead of hidden behind the
    verdict.  Empty-denominator rates are ``None``; a transfer delta that no
    pair can support (no evaluable answer labels on both sides) is ``None``
    rather than a fabricated zero.
    """

    materialized = _materialize_pairs(pairs)
    reports = [evaluate_pair(pair) for pair in materialized]
    count = len(reports)
    defects = [dict(defect) for report in reports for defect in report["defects"]]

    if not reports:
        defects.append(_defect(EMPTY_SUITE, None, "at least one pair is required"))

    paraphrase_uses = Counter(
        pair.paraphrase.prompt_id for pair in materialized  # type: ignore[union-attr]
    )
    for prompt_id in sorted(paraphrase_uses):
        if paraphrase_uses[prompt_id] > 1:
            defects.append(
                _defect(
                    REUSED_PARAPHRASE_PROMPT,
                    None,
                    f"paraphrase prompt {prompt_id} is reused across pairs",
                )
            )

    categories: dict[str, dict[str, int]] = {}
    for pair, report in zip(materialized, reports):
        entry = categories.get(pair.category)
        if entry is None:
            entry = {
                "pair_count": 0,
                "passed": 0,
                "transfer_total": 0,
                "transfer_measured": 0,
            }
            categories[pair.category] = entry
        entry["pair_count"] += 1
        entry["passed"] += report["status"] == PAIR_PASS
        if report["transfer_delta"] is not None:
            entry["transfer_total"] += report["transfer_delta"]
            entry["transfer_measured"] += 1
    per_category = [
        {
            "category": category,
            "pair_count": entry["pair_count"],
            "passed": entry["passed"],
            "pass_rate": entry["passed"] / entry["pair_count"],
            "transfer_delta": (
                entry["transfer_total"] / entry["transfer_measured"]
                if entry["transfer_measured"]
                else None
            ),
        }
        for category, entry in sorted(categories.items())
    ]

    deltas = [
        report["transfer_delta"]
        for report in reports
        if report["transfer_delta"] is not None
    ]
    prompt_jaccards = [
        report["lexical_overlap"]["prompt_jaccard"] for report in reports
    ]
    answer_jaccards = [
        report["lexical_overlap"]["answer_jaccard"] for report in reports
    ]
    metrics: dict[str, object] = {
        "invariance_rate": _ratio(
            sum(report["answer_invariant"] for report in reports), count
        ),
        "original_answer_accuracy": _ratio(
            sum(report["original"]["answer_correct"] for report in reports), count
        ),
        "paraphrase_answer_accuracy": _ratio(
            sum(report["paraphrase"]["answer_correct"] for report in reports), count
        ),
        "transfer_delta": _mean(deltas),
        "degraded_pair_count": sum(1 for delta in deltas if delta < 0),
        "improved_pair_count": sum(1 for delta in deltas if delta > 0),
        "drift_rate": _ratio(
            sum(bool(report["drift_flags"]) for report in reports), count
        ),
        "lexical_overlap": {
            "mean_prompt_jaccard": _mean(prompt_jaccards),
            "max_prompt_jaccard": max(prompt_jaccards) if prompt_jaccards else None,
            "mean_answer_jaccard": _mean(answer_jaccards),
            "max_answer_jaccard": max(answer_jaccards) if answer_jaccards else None,
        },
    }

    defects.sort(key=lambda item: (item["code"], item["pair_id"] or "", item["detail"]))
    return {
        "status": FAIL if defects else PASS,
        "pair_count": count,
        "per_category": per_category,
        "metrics": metrics,
        "defects": defects,
        "pairs": reports,
    }


# Integration-friendly aliases; there is still only one evaluation path.
evaluate = evaluate_suite
score_pair = evaluate_pair
SuiteCase = InvariancePair
PromptRecord = PromptSide

__all__ = [
    "ANSWER_INVARIANCE_VIOLATION",
    "CONFLICTING_PROMPT_IDENTITY",
    "DUPLICATE_PAIR_ID",
    "EMPTY_SUITE",
    "FAIL",
    "InvariancePair",
    "InvalidSuite",
    "LEXICAL_ONLY_EQUIVALENCE",
    "MAX_LABELS",
    "MAX_LABEL_LENGTH",
    "MAX_SUITE_PAIRS",
    "MAX_TEXT_LENGTH",
    "MISSING_REFERENCE_LABEL",
    "ORIGINAL",
    "PAIR_FAIL",
    "PAIR_PASS",
    "PARAPHRASE",
    "PROMPT_SURFACE_DUPLICATE",
    "PromptRecord",
    "PromptSide",
    "PASS",
    "REFERENCE_LABEL_MISMATCH",
    "REUSED_PARAPHRASE_PROMPT",
    "SEMANTIC_DRIFT",
    "SuiteCase",
    "TRANSFER_DEGRADATION",
    "UNPAIRED_PROMPT",
    "UNEVALUABLE_ANSWER",
    "evaluate",
    "evaluate_pair",
    "evaluate_suite",
    "label_drift",
    "lexical_overlap",
    "score_pair",
    "semantic_equivalent_labels",
]
