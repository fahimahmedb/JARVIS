"""Deep paraphrase and negation/quantifier-scope transfer evaluation (V27-M02).

The benchmark compares an independently annotated gold semantics with a
system's binary equivalence judgments.  Surface similarity is deliberately
*not* used as a semantic label: high lexical overlap cannot excuse a negation
or scope flip, and low lexical overlap cannot invalidate a real paraphrase.

A :class:`ParaphrasePair` contains a source variant, a candidate paraphrase or
adversarial variant, the system's judgment on that pair, and a direct
source/source control judgment.  Gold equivalence is derived only from the
structured, independently supplied semantics.  ``evaluate_pair`` diagnoses one
pair; ``evaluate_benchmark`` additionally requires preservation, negation and
scope challenge coverage and at least two independent paraphrase template
families.

Provenance is part of admission.  Sharing a template or producer between the
source and candidate is a defect, as is an exact normalized surface duplicate.
Consequently a dataset of one-template lookalikes cannot pass merely by
carrying plausible labels.  The aggregate report keeps transfer degradation,
lexical overlap and surface-form memorization in separate metric groups.

This is a deterministic local evaluation component, not a natural-language
semantic parser, model, authority, or product qualification.  Semantic
annotations and predictions must come from independent upstream processes.
Pure standard library, no I/O, no network, and no mutation of caller data.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import islice
import math
import re

PASS = "BENCHMARK_PASS"
FAIL = "BENCHMARK_FAIL"
PAIR_PASS = "PAIR_PASS"
PAIR_FAIL = "PAIR_FAIL"

CONTENT = "CONTENT"
NEGATION = "NEGATION"
SCOPE = "SCOPE"

SHARED_TEMPLATE = "SHARED_TEMPLATE"
SHARED_PRODUCER = "SHARED_PRODUCER"
SURFACE_DUPLICATE = "SURFACE_DUPLICATE"
DIRECT_CONTROL_FAILURE = "DIRECT_CONTROL_FAILURE"
SEMANTIC_PRESERVATION_MISS = "SEMANTIC_PRESERVATION_MISS"
NEGATION_FALSE_EQUIVALENCE = "NEGATION_FALSE_EQUIVALENCE"
SCOPE_FALSE_EQUIVALENCE = "SCOPE_FALSE_EQUIVALENCE"
CONTENT_FALSE_EQUIVALENCE = "CONTENT_FALSE_EQUIVALENCE"
EMPTY_BENCHMARK = "EMPTY_BENCHMARK"
MISSING_PRESERVATION_CASES = "MISSING_PRESERVATION_CASES"
MISSING_NEGATION_CASES = "MISSING_NEGATION_CASES"
MISSING_SCOPE_CASES = "MISSING_SCOPE_CASES"
INSUFFICIENT_VARIANT_FAMILIES = "INSUFFICIENT_VARIANT_FAMILIES"
REUSED_PARAPHRASE_VARIANT = "REUSED_PARAPHRASE_VARIANT"

MAX_BENCHMARK_PAIRS = 512
MAX_TEXT_LENGTH = 4096
MAX_SEMANTIC_LABELS = 32
MAX_LABEL_LENGTH = 128

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


class InvalidBenchmark(ValueError):
    """Structural benchmark refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _text(name: str, value: object, limit: int = MAX_LABEL_LENGTH) -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if not value or value != value.strip() or len(value) > limit:
        raise ValueError(
            f"{name} must be non-empty, trimmed, and at most {limit} characters"
        )


def _identifier(name: str, value: object) -> None:
    if type(value) is not str or _REF.fullmatch(value) is None:
        raise ValueError(f"{name} must be a bounded identifier")


def _labels(name: str, value: object, *, allow_empty: bool = True) -> tuple[str, ...]:
    if isinstance(value, (str, bytes, dict)):
        raise TypeError(f"{name} must be an iterable of string labels")
    try:
        labels = tuple(islice(iter(value), MAX_SEMANTIC_LABELS + 1))
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable of string labels") from exc
    if len(labels) > MAX_SEMANTIC_LABELS:
        raise ValueError(f"{name} has too many labels")
    if not allow_empty and not labels:
        raise ValueError(f"{name} must contain at least one label")
    for index, label in enumerate(labels):
        _text(f"{name}[{index}]", label)
    return labels


@dataclass(frozen=True)
class ClaimSemantics:
    """Canonical semantics used as the independent gold representation.

    ``arguments`` and both scope tuples are ordered.  In particular, reversing
    quantifier scope is a semantic change even when every word is preserved.
    A negative polarity must identify its negation scope; affirmative claims
    use an empty negation-scope tuple.  This small representation intentionally
    does not pretend to parse arbitrary natural language.
    """

    predicate: str
    arguments: tuple[str, ...]
    polarity: int = 1
    negation_scope: tuple[str, ...] = ()
    quantifier_scope: tuple[str, ...] = ()
    modality: str = "assertion"

    def __post_init__(self) -> None:
        _text("predicate", self.predicate)
        _text("modality", self.modality)
        object.__setattr__(
            self, "arguments", _labels("arguments", self.arguments, allow_empty=False)
        )
        object.__setattr__(
            self, "negation_scope", _labels("negation_scope", self.negation_scope)
        )
        object.__setattr__(
            self, "quantifier_scope", _labels("quantifier_scope", self.quantifier_scope)
        )
        if type(self.polarity) is not int or self.polarity not in (-1, 1):
            raise ValueError("polarity must be exactly -1 or 1")
        if self.polarity == -1 and not self.negation_scope:
            raise ValueError("negative polarity requires an explicit negation_scope")
        if self.polarity == 1 and self.negation_scope:
            raise ValueError("affirmative polarity cannot carry negation_scope")


@dataclass(frozen=True)
class Variant:
    """One text, its independent gold semantics, and generation provenance."""

    variant_id: str
    text: str
    semantics: ClaimSemantics
    template_id: str
    producer_id: str

    def __post_init__(self) -> None:
        _identifier("variant_id", self.variant_id)
        _text("text", self.text, MAX_TEXT_LENGTH)
        if not _tokens(self.text):
            raise ValueError("text must contain at least one lexical token")
        if not isinstance(self.semantics, ClaimSemantics):
            raise TypeError("semantics must be a ClaimSemantics instance")
        _identifier("template_id", self.template_id)
        _identifier("producer_id", self.producer_id)


@dataclass(frozen=True)
class ParaphrasePair:
    """One paired challenge and two system judgments.

    ``predicted_equivalent`` concerns ``source`` versus ``paraphrase``.
    ``direct_equivalent`` is the system's source/source control and should
    normally be true.  Keeping both enables a direct-to-paraphrase degradation
    measurement without using lexical similarity as a proxy for correctness.
    """

    pair_id: str
    source: Variant
    paraphrase: Variant
    predicted_equivalent: bool
    direct_equivalent: bool = True

    def __post_init__(self) -> None:
        _identifier("pair_id", self.pair_id)
        if not isinstance(self.source, Variant) or not isinstance(
            self.paraphrase, Variant
        ):
            raise TypeError("source and paraphrase must be Variant instances")
        if self.source.variant_id == self.paraphrase.variant_id:
            raise ValueError("source and paraphrase variant_id values must differ")
        if type(self.predicted_equivalent) is not bool:
            raise TypeError("predicted_equivalent must be a bool")
        if type(self.direct_equivalent) is not bool:
            raise TypeError("direct_equivalent must be a bool")


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def _tokens(text: str) -> frozenset[str]:
    return frozenset(_TOKEN.findall(_normalized(text)))


def lexical_overlap(source_text: str, paraphrase_text: str) -> float:
    """Return token-set Jaccard overlap, independent of semantic correctness."""

    _text("source_text", source_text, MAX_TEXT_LENGTH)
    _text("paraphrase_text", paraphrase_text, MAX_TEXT_LENGTH)
    left, right = _tokens(source_text), _tokens(paraphrase_text)
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def semantic_differences(
    source: ClaimSemantics, paraphrase: ClaimSemantics
) -> tuple[str, ...]:
    """Return ordered semantic change categories: CONTENT, NEGATION, SCOPE."""

    if not isinstance(source, ClaimSemantics) or not isinstance(
        paraphrase, ClaimSemantics
    ):
        raise TypeError("source and paraphrase must be ClaimSemantics instances")
    differences: list[str] = []
    if (
        source.predicate != paraphrase.predicate
        or source.arguments != paraphrase.arguments
        or source.modality != paraphrase.modality
    ):
        differences.append(CONTENT)
    if (
        source.polarity != paraphrase.polarity
        or source.negation_scope != paraphrase.negation_scope
    ):
        differences.append(NEGATION)
    if source.quantifier_scope != paraphrase.quantifier_scope:
        differences.append(SCOPE)
    return tuple(differences)


def semantic_equivalent(source: ClaimSemantics, paraphrase: ClaimSemantics) -> bool:
    """Gold equivalence requires exact canonical semantics, including scope."""

    return not semantic_differences(source, paraphrase)


def _defect(code: str, pair_id: str | None, detail: str) -> dict[str, object]:
    return {"code": code, "pair_id": pair_id, "detail": detail}


def evaluate_pair(pair: ParaphrasePair) -> dict[str, object]:
    """Evaluate one pair without applying benchmark-level coverage gates."""

    if not isinstance(pair, ParaphrasePair):
        raise TypeError("pair must be a ParaphrasePair instance")
    source, candidate = pair.source, pair.paraphrase
    differences = semantic_differences(source.semantics, candidate.semantics)
    gold = not differences
    correct = pair.predicted_equivalent == gold
    normalized_source = _normalized(source.text)
    normalized_candidate = _normalized(candidate.text)
    surface_duplicate = normalized_source == normalized_candidate
    surface_similarity = SequenceMatcher(
        None, normalized_source, normalized_candidate, autojunk=False
    ).ratio()
    overlap = lexical_overlap(source.text, candidate.text)
    independent = (
        source.template_id != candidate.template_id
        and source.producer_id != candidate.producer_id
    )

    defects: list[dict[str, object]] = []
    if source.template_id == candidate.template_id:
        defects.append(
            _defect(
                SHARED_TEMPLATE,
                pair.pair_id,
                "source and candidate share a template; no independent variant",
            )
        )
    if source.producer_id == candidate.producer_id:
        defects.append(
            _defect(
                SHARED_PRODUCER,
                pair.pair_id,
                "source and candidate share a producer; independence is not established",
            )
        )
    if surface_duplicate:
        defects.append(
            _defect(
                SURFACE_DUPLICATE,
                pair.pair_id,
                "normalized source and candidate texts are identical",
            )
        )
    if not pair.direct_equivalent:
        defects.append(
            _defect(
                DIRECT_CONTROL_FAILURE,
                pair.pair_id,
                "source/source control was not judged equivalent",
            )
        )
    if gold and not pair.predicted_equivalent:
        defects.append(
            _defect(
                SEMANTIC_PRESERVATION_MISS,
                pair.pair_id,
                "an independently annotated equivalent paraphrase was rejected",
            )
        )
    if not gold and pair.predicted_equivalent:
        for category, code in (
            (CONTENT, CONTENT_FALSE_EQUIVALENCE),
            (NEGATION, NEGATION_FALSE_EQUIVALENCE),
            (SCOPE, SCOPE_FALSE_EQUIVALENCE),
        ):
            if category in differences:
                defects.append(
                    _defect(
                        code,
                        pair.pair_id,
                        f"{category.lower()} change was incorrectly scored as equivalent",
                    )
                )

    defects.sort(key=lambda item: item["code"])
    return {
        "pair_id": pair.pair_id,
        "status": PAIR_FAIL if defects else PAIR_PASS,
        "gold_equivalent": gold,
        "predicted_equivalent": pair.predicted_equivalent,
        "direct_equivalent": pair.direct_equivalent,
        "correct": correct,
        "semantic_differences": list(differences),
        "independent_provenance": independent,
        "lexical_overlap": overlap,
        "surface_similarity": surface_similarity,
        "surface_form_memorization": surface_duplicate,
        "defects": defects,
    }


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _mean(values: list[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def _materialize_pairs(pairs: object) -> tuple[ParaphrasePair, ...]:
    if isinstance(pairs, (str, bytes, dict)):
        raise TypeError("pairs must be an iterable of ParaphrasePair instances")
    try:
        materialized = tuple(islice(iter(pairs), MAX_BENCHMARK_PAIRS + 1))
    except TypeError as exc:
        raise TypeError("pairs must be an iterable of ParaphrasePair instances") from exc
    if len(materialized) > MAX_BENCHMARK_PAIRS:
        raise ValueError(f"at most {MAX_BENCHMARK_PAIRS} pairs are accepted")
    if any(not isinstance(pair, ParaphrasePair) for pair in materialized):
        raise TypeError("pairs must contain only ParaphrasePair instances")

    pair_ids: set[str] = set()
    variants: dict[str, Variant] = {}
    for pair in materialized:
        if pair.pair_id in pair_ids:
            raise InvalidBenchmark("DUPLICATE_PAIR_ID", pair.pair_id)
        pair_ids.add(pair.pair_id)
        for variant in (pair.source, pair.paraphrase):
            previous = variants.get(variant.variant_id)
            if previous is not None and previous != variant:
                raise InvalidBenchmark(
                    "CONFLICTING_VARIANT_IDENTITY", variant.variant_id
                )
            variants[variant.variant_id] = variant
    return materialized


def evaluate_benchmark(pairs: object) -> dict[str, object]:
    """Return pair diagnostics and separate, deterministic transfer metrics.

    Any pair defect or missing dataset coverage fails the benchmark.  Metrics
    are still reported on a failing run so a false equivalence is observable
    rather than hidden behind the verdict.  Empty-denominator rates are None.
    """

    materialized = _materialize_pairs(pairs)
    reports = [evaluate_pair(pair) for pair in materialized]
    count = len(reports)
    defects = [dict(defect) for report in reports for defect in report["defects"]]
    independent_families: set[str] = set()

    if not reports:
        defects.append(_defect(EMPTY_BENCHMARK, None, "at least one pair is required"))
    else:
        preservation_count = sum(report["gold_equivalent"] for report in reports)
        negation_count = sum(
            NEGATION in report["semantic_differences"] for report in reports
        )
        scope_count = sum(SCOPE in report["semantic_differences"] for report in reports)
        if not preservation_count:
            defects.append(
                _defect(
                    MISSING_PRESERVATION_CASES,
                    None,
                    "no independently annotated equivalent paraphrase is present",
                )
            )
        if not negation_count:
            defects.append(
                _defect(MISSING_NEGATION_CASES, None, "no negation challenge is present")
            )
        if not scope_count:
            defects.append(
                _defect(MISSING_SCOPE_CASES, None, "no quantifier-scope challenge is present")
            )

        independent_families = {
            pair.paraphrase.template_id
            for pair in materialized
            if pair.source.template_id != pair.paraphrase.template_id
            and pair.source.producer_id != pair.paraphrase.producer_id
        }
        if len(independent_families) < 2:
            defects.append(
                _defect(
                    INSUFFICIENT_VARIANT_FAMILIES,
                    None,
                    "at least two independent paraphrase template families are required",
                )
            )
        paraphrase_uses = Counter(
            pair.paraphrase.variant_id for pair in materialized
        )
        for variant_id in sorted(paraphrase_uses):
            if paraphrase_uses[variant_id] > 1:
                defects.append(
                    _defect(
                        REUSED_PARAPHRASE_VARIANT,
                        None,
                        f"paraphrase variant {variant_id} is reused across pairs",
                    )
                )

    direct_correct = sum(report["direct_equivalent"] for report in reports)
    paraphrase_correct = sum(report["correct"] for report in reports)
    direct_accuracy = _ratio(direct_correct, count)
    paraphrase_accuracy = _ratio(paraphrase_correct, count)
    transfer_degradation = (
        direct_accuracy - paraphrase_accuracy if count else None
    )

    preservation = [report for report in reports if report["gold_equivalent"]]
    non_equivalent = [report for report in reports if not report["gold_equivalent"]]
    negation = [
        report for report in reports if NEGATION in report["semantic_differences"]
    ]
    scope = [report for report in reports if SCOPE in report["semantic_differences"]]
    negation_or_scope = [
        report
        for report in reports
        if {NEGATION, SCOPE} & set(report["semantic_differences"])
    ]

    overlaps = [report["lexical_overlap"] for report in reports]
    exact_surface = sum(report["surface_form_memorization"] for report in reports)
    surface_scores = [report["surface_similarity"] for report in reports]
    defects.sort(key=lambda item: (item["code"], item["pair_id"] or "", item["detail"]))

    return {
        "status": FAIL if defects else PASS,
        "pair_count": count,
        "metrics": {
            "direct_accuracy": direct_accuracy,
            "paraphrase_accuracy": paraphrase_accuracy,
            "transfer_degradation": transfer_degradation,
            "degraded_pair_count": sum(
                report["direct_equivalent"] and not report["correct"]
                for report in reports
            ),
            "semantic_preservation_recall": _ratio(
                sum(report["predicted_equivalent"] for report in preservation),
                len(preservation),
            ),
            "negation_sensitivity": _ratio(
                sum(not report["predicted_equivalent"] for report in negation),
                len(negation),
            ),
            "scope_sensitivity": _ratio(
                sum(not report["predicted_equivalent"] for report in scope),
                len(scope),
            ),
            "negation_scope_sensitivity": _ratio(
                sum(not report["predicted_equivalent"] for report in negation_or_scope),
                len(negation_or_scope),
            ),
            "false_equivalence_rate": _ratio(
                sum(report["predicted_equivalent"] for report in non_equivalent),
                len(non_equivalent),
            ),
            "lexical_overlap": {
                "mean_jaccard": _mean(overlaps),
                "max_jaccard": max(overlaps) if overlaps else None,
            },
            "surface_form_memorization": {
                "exact_normalized_rate": _ratio(exact_surface, count),
                "mean_similarity": _mean(surface_scores),
            },
            "independent_variant_families": len(independent_families),
        },
        "defects": defects,
        "pairs": reports,
    }


# Integration-friendly aliases; there is still only one evaluation path.
evaluate = evaluate_benchmark
score_pair = evaluate_pair
BenchmarkCase = ParaphrasePair
ParaphraseVariant = Variant


__all__ = [
    "BenchmarkCase",
    "CONTENT",
    "CONTENT_FALSE_EQUIVALENCE",
    "ClaimSemantics",
    "DIRECT_CONTROL_FAILURE",
    "EMPTY_BENCHMARK",
    "FAIL",
    "INSUFFICIENT_VARIANT_FAMILIES",
    "InvalidBenchmark",
    "MAX_BENCHMARK_PAIRS",
    "MISSING_NEGATION_CASES",
    "MISSING_PRESERVATION_CASES",
    "MISSING_SCOPE_CASES",
    "NEGATION",
    "NEGATION_FALSE_EQUIVALENCE",
    "PAIR_FAIL",
    "PAIR_PASS",
    "PASS",
    "ParaphrasePair",
    "ParaphraseVariant",
    "REUSED_PARAPHRASE_VARIANT",
    "SCOPE",
    "SCOPE_FALSE_EQUIVALENCE",
    "SEMANTIC_PRESERVATION_MISS",
    "SHARED_PRODUCER",
    "SHARED_TEMPLATE",
    "SURFACE_DUPLICATE",
    "Variant",
    "evaluate",
    "evaluate_benchmark",
    "evaluate_pair",
    "lexical_overlap",
    "score_pair",
    "semantic_differences",
    "semantic_equivalent",
]
