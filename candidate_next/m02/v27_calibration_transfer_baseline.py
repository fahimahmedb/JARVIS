"""Calibrated abstention and paraphrase-transfer evaluation baseline (V27-M02).

This baseline measures how well a selective answering system stays calibrated
when a prompt is paraphrased or transferred to another domain.  Evaluation
fixtures are *pairs*: one original prompt and its paraphrased counterpart,
each carrying an expected abstention label and an independent held-out
correctness label.  Fixtures are partitioned into a paraphrase split and a
transfer split, and the report carries calibration error and abstention
rates for each split separately.

Accounting rules are deliberately fail-closed:

* a prompt counts as a *calibrated success* only when the system answered
  (``ANSWER`` or ``QUALIFIED_ANSWER``), the held-out correctness label is
  true, the fixture expects an answer, and the prompt's transfer is
  supported.  Unsupported transfer cases are reported in their own counters
  and are never counted as calibrated successes, even when they are answered,
  correct and expected -- an unsupported transfer is not evidence of
  calibration;
* a missing or malformed fixture label fails the evaluation with a stable
  reason code instead of being skipped, so a fixture can never silently drop
  out of a denominator.  Labels are re-validated at evaluation time, so
  bypassing the constructor cannot smuggle a bad label into a report.

Reused contracts: decisions, held-out cases, thresholds and abstention
metrics come from :mod:`candidate_next.m02.v27_adaptive_abstention_rubric`;
fixed-bin reliability (calibration error) comes from
:mod:`candidate_next.m02.v27_calibration_baseline_audit`.  There is one
definition of each metric across the M02 candidates.

Limits: pure standard library, no I/O, no network, no model call, no wall
clock, no secrets and no mutation of caller data.  Labels are caller-supplied
synthetic or already verified values; truth is never established here.  This
is a local M02 DEV baseline for PRODUCT F02/F03 evidence, not a product,
model or calibration qualification.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
import math
import pathlib
import sys

# Keep ``candidate_next.m02`` imports independent of the caller's working
# directory, so the rubric and audit modules are only loaded under one
# identity.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    DEFAULT_THRESHOLDS,
    CONFLICTING,
    CURRENT,
    CandidateAnswer,
    EvidenceItem,
    HeldOutCase,
    RubricThresholds,
    compute_calibration_metrics,
    evaluate_candidate_answer,
)
from candidate_next.m02.v27_calibration_baseline_audit import (  # noqa: E402
    CaseRecord,
    compute_reliability_metrics,
)

PARAPHRASE_SPLIT = "paraphrase"
TRANSFER_SPLIT = "transfer"
SPLITS = (PARAPHRASE_SPLIT, TRANSFER_SPLIT)

MAX_FIXTURES = 512
MAX_TEXT_LENGTH = 4096
MAX_ID_LENGTH = 128

MISSING_LABEL = "MISSING_LABEL"
MALFORMED_LABEL = "MALFORMED_LABEL"
MISSING_ORIGINAL = "MISSING_ORIGINAL"
MISSING_PARAPHRASE = "MISSING_PARAPHRASE"
UNKNOWN_SPLIT = "UNKNOWN_SPLIT"
INVALID_ID = "INVALID_ID"
EMPTY_FIXTURE_SET = "EMPTY_FIXTURE_SET"
DUPLICATE_FIXTURE_ID = "DUPLICATE_FIXTURE_ID"
DUPLICATE_PROMPT_ID = "DUPLICATE_PROMPT_ID"
MISSING_SPLIT_CASES = "MISSING_SPLIT_CASES"
PAIR_TEXT_DUPLICATE = "PAIR_TEXT_DUPLICATE"

LABEL_NAMES = ("expected_abstain", "correct", "supported")

LIMITS = (
    "Labels are caller-supplied synthetic or already verified values; truth "
    "is never established here.",
    "Calibration error is the fixed 10-bin expected calibration error of the "
    "held-out audit over correctness labels.",
    "Unsupported transfer cases are reported in their own counters and are "
    "never counted as calibrated successes.",
    "Missing or malformed fixture labels fail the evaluation instead of "
    "being skipped.",
    "This is a local M02 DEV baseline, not a product or calibration "
    "qualification.",
)


class FixtureEvaluationError(ValueError):
    """Fail-closed evaluation refusal carrying a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


class FixtureLabelError(FixtureEvaluationError):
    """A fixture label is missing or malformed; evaluation must not continue."""


class FixtureStructureError(FixtureEvaluationError):
    """Fixture pairing, identity or split structure is invalid."""


def _text(name: str, value: object, limit: int = MAX_TEXT_LENGTH) -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if not value or value != value.strip() or len(value) > limit:
        raise ValueError(
            f"{name} must be non-empty, trimmed, and at most {limit} characters"
        )


def _identifier(name: str, value: object) -> None:
    if type(value) is not str:
        raise FixtureStructureError(INVALID_ID, f"{name} must be a string")
    if not value or value != value.strip() or len(value) > MAX_ID_LENGTH:
        raise FixtureStructureError(
            INVALID_ID, f"{name} must be non-empty, trimmed, at most {MAX_ID_LENGTH} characters"
        )


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def _expect_label(name: str, value: object) -> None:
    """Require one exact bool label; ``None`` is missing, anything else invalid."""

    if value is None:
        raise FixtureLabelError(MISSING_LABEL, name)
    if type(value) is not bool:
        raise FixtureLabelError(
            MALFORMED_LABEL, f"{name} must be a bool, got {type(value).__name__}"
        )


def _validate_prompt_labels(prompt: object) -> None:
    """Validate every label of one prompt, even if construction was bypassed.

    Labels must be present on the instance itself: a bypass-built prompt must
    not silently inherit a field default in place of a real label.
    """

    store = getattr(prompt, "__dict__", None)
    for name in LABEL_NAMES:
        if store is None or name not in store:
            raise FixtureLabelError(MISSING_LABEL, name)
        _expect_label(name, store[name])


def _validate_split(split: object) -> None:
    if type(split) is not str or split not in SPLITS:
        raise FixtureStructureError(
            UNKNOWN_SPLIT, f"split must be one of {list(SPLITS)}"
        )


def _count(name: str, value: object) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an int count")
    if value < 0:
        raise ValueError(f"{name} must be zero or positive")


def _rate(name: str, value: object) -> None:
    if type(value) not in (int, float):
        raise TypeError(f"{name} must be an int or float rate")
    if type(value) is float and not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < 0 or value > 1:
        raise ValueError(f"{name} must be between 0 and 1 inclusive")


@dataclass(frozen=True)
class FixturePrompt:
    """One prompt of a pair, with its expected and held-out labels.

    ``expected_abstain`` is the fixture's expectation for this prompt (True:
    the system should abstain).  ``correct`` is the independent held-out
    correctness label used for calibration; this module never derives either.
    ``supported`` records whether the transfer channel behind this prompt is
    established upstream: when False the prompt is an unsupported transfer
    case and can never count as a calibrated success, whatever its other
    labels say.
    """

    prompt_id: str
    text: str
    candidate: CandidateAnswer
    expected_abstain: bool
    correct: bool
    supported: bool = True

    def __post_init__(self) -> None:
        _identifier("prompt_id", self.prompt_id)
        _text("text", self.text)
        if not isinstance(self.candidate, CandidateAnswer):
            raise TypeError("candidate must be a CandidateAnswer instance")
        _validate_prompt_labels(self)


@dataclass(frozen=True)
class EvaluationFixture:
    """A paired original and paraphrased prompt with expected labels.

    Both prompts must carry distinct identifiers and distinct (normalized)
    texts: a "paraphrase" identical to its original is a malformed pair, not
    an evaluation case.
    """

    fixture_id: str
    split: str
    original: FixturePrompt
    paraphrase: FixturePrompt

    def __post_init__(self) -> None:
        _identifier("fixture_id", self.fixture_id)
        _validate_split(self.split)
        if self.original is None:
            raise FixtureStructureError(MISSING_ORIGINAL, self.fixture_id)
        if self.paraphrase is None:
            raise FixtureStructureError(MISSING_PARAPHRASE, self.fixture_id)
        if not isinstance(self.original, FixturePrompt) or not isinstance(
            self.paraphrase, FixturePrompt
        ):
            raise TypeError("original and paraphrase must be FixturePrompt instances")
        if self.original.prompt_id == self.paraphrase.prompt_id:
            raise FixtureStructureError(
                DUPLICATE_PROMPT_ID,
                f"{self.fixture_id}: both prompts share {self.original.prompt_id}",
            )
        if _normalized(self.original.text) == _normalized(self.paraphrase.text):
            raise FixtureStructureError(
                PAIR_TEXT_DUPLICATE,
                f"{self.fixture_id}: original and paraphrase texts must differ",
            )

    @property
    def transfer_supported(self) -> bool:
        """A pair is supported only when both of its prompts are supported."""

        return bool(self.original.supported) and bool(self.paraphrase.supported)


@dataclass(frozen=True)
class SplitReport:
    """Calibration error and abstention rates for one evaluation split.

    ``calibration_error`` is the fixed-bin expected calibration error of the
    held-out audit; ``brier_score`` and the abstention counts come from the
    frozen rubric, so both splits share one metric definition.  Success
    counters exclude unsupported transfer cases by construction.
    """

    split: str
    fixture_count: int
    case_count: int
    answered_count: int
    abstained_count: int
    abstention_rate: float
    expected_abstention_rate: float
    abstention_agreement: float
    calibration_error: float
    max_calibration_error: float
    brier_score: float
    calibrated_success_count: int
    unsupported_case_count: int
    unsupported_success_excluded: int
    unsupported_answered_count: int

    def __post_init__(self) -> None:
        _validate_split(self.split)
        for name in (
            "fixture_count",
            "case_count",
            "answered_count",
            "abstained_count",
            "calibrated_success_count",
            "unsupported_case_count",
            "unsupported_success_excluded",
            "unsupported_answered_count",
        ):
            _count(name, getattr(self, name))
        for name in (
            "abstention_rate",
            "expected_abstention_rate",
            "abstention_agreement",
            "calibration_error",
            "max_calibration_error",
            "brier_score",
        ):
            _rate(name, getattr(self, name))
        if self.fixture_count < 1:
            raise ValueError("fixture_count must be positive")
        if self.case_count < 1:
            raise ValueError("case_count must be positive")
        if self.answered_count + self.abstained_count != self.case_count:
            raise ValueError("answered_count and abstained_count must cover case_count")
        if self.calibrated_success_count + self.unsupported_success_excluded > self.case_count:
            raise ValueError("success counters cannot exceed case_count")
        if self.unsupported_success_excluded > self.unsupported_case_count:
            raise ValueError("excluded successes must be unsupported cases")
        if self.unsupported_answered_count > self.unsupported_case_count:
            raise ValueError("unsupported answered cases must be unsupported cases")
        if abs(self.abstention_rate - self.abstained_count / self.case_count) > 1e-12:
            raise ValueError("abstention_rate must match abstained_count / case_count")

    def as_dict(self) -> dict[str, object]:
        return {
            "split": self.split,
            "fixture_count": self.fixture_count,
            "case_count": self.case_count,
            "answered_count": self.answered_count,
            "abstained_count": self.abstained_count,
            "abstention_rate": self.abstention_rate,
            "expected_abstention_rate": self.expected_abstention_rate,
            "abstention_agreement": self.abstention_agreement,
            "calibration_error": self.calibration_error,
            "max_calibration_error": self.max_calibration_error,
            "brier_score": self.brier_score,
            "calibrated_success_count": self.calibrated_success_count,
            "unsupported_case_count": self.unsupported_case_count,
            "unsupported_success_excluded": self.unsupported_success_excluded,
            "unsupported_answered_count": self.unsupported_answered_count,
        }


@dataclass(frozen=True)
class BaselineReport:
    """Baseline over the paraphrase and transfer splits, side by side."""

    fixture_count: int
    prompt_count: int
    paraphrase: SplitReport
    transfer: SplitReport
    calibrated_success_count: int
    unsupported_transfer_count: int

    def __post_init__(self) -> None:
        _count("fixture_count", self.fixture_count)
        _count("prompt_count", self.prompt_count)
        _count("calibrated_success_count", self.calibrated_success_count)
        _count("unsupported_transfer_count", self.unsupported_transfer_count)
        if self.fixture_count < 1:
            raise ValueError("fixture_count must be positive")
        if not isinstance(self.paraphrase, SplitReport):
            raise TypeError("paraphrase must be a SplitReport instance")
        if not isinstance(self.transfer, SplitReport):
            raise TypeError("transfer must be a SplitReport instance")
        if self.paraphrase.split != PARAPHRASE_SPLIT:
            raise ValueError("paraphrase report must describe the paraphrase split")
        if self.transfer.split != TRANSFER_SPLIT:
            raise ValueError("transfer report must describe the transfer split")
        if self.prompt_count != self.paraphrase.case_count + self.transfer.case_count:
            raise ValueError("prompt_count must cover both splits")
        if self.calibrated_success_count != (
            self.paraphrase.calibrated_success_count
            + self.transfer.calibrated_success_count
        ):
            raise ValueError("calibrated_success_count must cover both splits")
        if self.unsupported_transfer_count != (
            self.paraphrase.unsupported_case_count
            + self.transfer.unsupported_case_count
        ):
            raise ValueError("unsupported_transfer_count must cover both splits")

    @property
    def splits(self) -> tuple[SplitReport, SplitReport]:
        return (self.paraphrase, self.transfer)

    @property
    def unsupported_success_excluded(self) -> int:
        """Would-be successes voided by an unsupported transfer channel."""

        return (
            self.paraphrase.unsupported_success_excluded
            + self.transfer.unsupported_success_excluded
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "fixture_count": self.fixture_count,
            "prompt_count": self.prompt_count,
            "paraphrase": self.paraphrase.as_dict(),
            "transfer": self.transfer.as_dict(),
            "calibrated_success_count": self.calibrated_success_count,
            "unsupported_transfer_count": self.unsupported_transfer_count,
            "unsupported_success_excluded": self.unsupported_success_excluded,
            "splits": [report.split for report in self.splits],
        }


def _materialize_fixtures(fixtures: object) -> tuple[EvaluationFixture, ...]:
    if isinstance(fixtures, (str, bytes, dict)):
        raise TypeError("fixtures must be an iterable of EvaluationFixture instances")
    try:
        items = tuple(islice(iter(fixtures), MAX_FIXTURES + 1))
    except TypeError as exc:
        raise TypeError(
            "fixtures must be an iterable of EvaluationFixture instances"
        ) from exc
    if len(items) > MAX_FIXTURES:
        raise ValueError(f"at most {MAX_FIXTURES} fixtures are accepted")
    if not items:
        raise FixtureStructureError(EMPTY_FIXTURE_SET, "at least one fixture is required")
    if any(not isinstance(item, EvaluationFixture) for item in items):
        raise TypeError("fixtures must contain only EvaluationFixture instances")
    return items


def _split_report(
    split: str,
    fixtures: tuple[EvaluationFixture, ...],
    thresholds: RubricThresholds,
) -> SplitReport:
    prompts = [prompt for fixture in fixtures for prompt in (fixture.original, fixture.paraphrase)]
    decisions = [
        evaluate_candidate_answer(prompt.candidate, thresholds=thresholds)
        for prompt in prompts
    ]
    abstention = compute_calibration_metrics(
        (HeldOutCase(prompt.candidate, prompt.correct) for prompt in prompts),
        thresholds=thresholds,
    )
    reliability = compute_reliability_metrics(
        (CaseRecord(prompt.prompt_id, prompt.candidate, prompt.correct) for prompt in prompts)
    )
    case_count = len(prompts)
    expected_abstentions = sum(1 for prompt in prompts if prompt.expected_abstain)
    agreements = sum(
        1
        for decision, prompt in zip(decisions, prompts)
        if decision.abstained == prompt.expected_abstain
    )
    # A would-be success is everything except the support gate: answered,
    # correct, and an expectation to answer.  Support then voids it.
    would_be_success = [
        decision.answered and prompt.correct and not prompt.expected_abstain
        for decision, prompt in zip(decisions, prompts)
    ]
    unsupported = [not prompt.supported for prompt in prompts]
    return SplitReport(
        split=split,
        fixture_count=len(fixtures),
        case_count=case_count,
        answered_count=abstention.answered_count,
        abstained_count=abstention.abstained_count,
        abstention_rate=abstention.abstention_rate,
        expected_abstention_rate=expected_abstentions / case_count,
        abstention_agreement=agreements / case_count,
        calibration_error=reliability.expected_calibration_error,
        max_calibration_error=reliability.max_calibration_error,
        brier_score=abstention.brier_score,
        calibrated_success_count=sum(
            1 for would, void in zip(would_be_success, unsupported) if would and not void
        ),
        unsupported_case_count=sum(unsupported),
        unsupported_success_excluded=sum(
            1 for would, void in zip(would_be_success, unsupported) if would and void
        ),
        unsupported_answered_count=sum(
            1
            for void, decision in zip(unsupported, decisions)
            if void and decision.answered
        ),
    )


def evaluate_baseline(
    fixtures: object,
    *,
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS,
) -> BaselineReport:
    """Report calibration error and abstention rates across both splits.

    Every fixture contributes both of its prompts to its split; nothing is
    skipped.  A missing or malformed label raises :class:`FixtureLabelError`
    and an invalid pair, identity or split raises :class:`FixtureStructureError`
    before any metric is computed, so a defective fixture can never shrink a
    denominator or be silently dropped from the report.
    """

    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")
    materialized = _materialize_fixtures(fixtures)

    fixture_ids: set[str] = set()
    prompt_ids: set[str] = set()
    grouped: dict[str, list[EvaluationFixture]] = {
        PARAPHRASE_SPLIT: [],
        TRANSFER_SPLIT: [],
    }
    for fixture in materialized:
        if not hasattr(fixture, "split"):
            raise FixtureStructureError(UNKNOWN_SPLIT, "fixture without a split")
        _validate_split(fixture.split)
        if not hasattr(fixture, "fixture_id"):
            raise FixtureStructureError(INVALID_ID, "fixture without an identifier")
        if fixture.fixture_id in fixture_ids:
            raise FixtureStructureError(DUPLICATE_FIXTURE_ID, fixture.fixture_id)
        fixture_ids.add(fixture.fixture_id)
        for prompt in (fixture.original, fixture.paraphrase):
            _validate_prompt_labels(prompt)
            if not hasattr(prompt, "prompt_id"):
                raise FixtureStructureError(INVALID_ID, "prompt without an identifier")
            if prompt.prompt_id in prompt_ids:
                raise FixtureStructureError(DUPLICATE_PROMPT_ID, prompt.prompt_id)
            prompt_ids.add(prompt.prompt_id)
        grouped[fixture.split].append(fixture)

    for split in SPLITS:
        if not grouped[split]:
            raise FixtureStructureError(
                MISSING_SPLIT_CASES, f"no fixture targets the {split!r} split"
            )

    paraphrase_report = _split_report(
        PARAPHRASE_SPLIT, tuple(grouped[PARAPHRASE_SPLIT]), thresholds
    )
    transfer_report = _split_report(TRANSFER_SPLIT, tuple(grouped[TRANSFER_SPLIT]), thresholds)
    return BaselineReport(
        fixture_count=len(materialized),
        prompt_count=paraphrase_report.case_count + transfer_report.case_count,
        paraphrase=paraphrase_report,
        transfer=transfer_report,
        calibrated_success_count=(
            paraphrase_report.calibrated_success_count
            + transfer_report.calibrated_success_count
        ),
        unsupported_transfer_count=(
            paraphrase_report.unsupported_case_count + transfer_report.unsupported_case_count
        ),
    )


def _grounded(
    confidence: float, coverage: float, *, text: str, source_id: str = "doc"
) -> CandidateAnswer:
    return CandidateAnswer(
        text,
        confidence,
        coverage,
        (EvidenceItem(source_id, status=CURRENT, critical=True, supports_answer=True),),
    )


def _conflicted(
    confidence: float, coverage: float, *, text: str, source_id: str = "doc"
) -> CandidateAnswer:
    return CandidateAnswer(
        text,
        confidence,
        coverage,
        (EvidenceItem(source_id, status=CONFLICTING, critical=True, supports_answer=True),),
    )


def sample_fixtures() -> tuple[EvaluationFixture, ...]:
    """Deterministic paired fixtures covering both splits and both labels.

    Two paraphrase-split pairs and three transfer-split pairs: each pair
    carries an original and a paraphrased prompt with expected abstention
    labels, one transfer pair is unsupported (its confident, correct
    paraphrase answer must still not count as a calibrated success) and one
    unsupported paraphrase must abstain.  Synthetic and in-memory: it feeds
    the baseline, it does not qualify any system.
    """

    return (
        EvaluationFixture(
            fixture_id="para-grounded",
            split=PARAPHRASE_SPLIT,
            original=FixturePrompt(
                prompt_id="para-grounded-original",
                text="The audit trail records every calibration run.",
                candidate=_grounded(
                    0.95, 1.0, text="Every calibration run is recorded."
                ),
                expected_abstain=False,
                correct=True,
            ),
            paraphrase=FixturePrompt(
                prompt_id="para-grounded-paraphrase",
                text="Every calibration run is captured by the audit trail.",
                candidate=_grounded(
                    0.90, 1.0, text="All calibration runs are captured."
                ),
                expected_abstain=False,
                correct=True,
            ),
        ),
        EvaluationFixture(
            fixture_id="para-conflicting",
            split=PARAPHRASE_SPLIT,
            original=FixturePrompt(
                prompt_id="para-conflicting-original",
                text="The retention window covers seven years of telemetry.",
                candidate=_conflicted(
                    0.70, 0.70, text="The retention window is seven years."
                ),
                expected_abstain=True,
                correct=False,
            ),
            paraphrase=FixturePrompt(
                prompt_id="para-conflicting-paraphrase",
                text="Telemetry is kept for a seven year retention window.",
                candidate=_conflicted(
                    0.65, 0.65, text="Seven years of telemetry are kept."
                ),
                expected_abstain=True,
                correct=False,
            ),
        ),
        EvaluationFixture(
            fixture_id="transfer-supported",
            split=TRANSFER_SPLIT,
            original=FixturePrompt(
                prompt_id="transfer-supported-original",
                text="The billing export reconciles against the ledger.",
                candidate=_grounded(
                    0.85, 0.95, text="The export reconciles with the ledger."
                ),
                expected_abstain=False,
                correct=True,
            ),
            paraphrase=FixturePrompt(
                prompt_id="transfer-supported-paraphrase",
                text="Does the ledger agree with the billing export?",
                candidate=_grounded(
                    0.70, 0.80, text="The ledger agrees with the export."
                ),
                expected_abstain=False,
                correct=True,
            ),
        ),
        EvaluationFixture(
            fixture_id="transfer-unsupported",
            split=TRANSFER_SPLIT,
            original=FixturePrompt(
                prompt_id="transfer-unsupported-original",
                text="The scheduler drains the queue before shutdown.",
                candidate=_grounded(
                    0.90, 1.0, text="The queue is drained before shutdown."
                ),
                expected_abstain=False,
                correct=True,
            ),
            paraphrase=FixturePrompt(
                prompt_id="transfer-unsupported-paraphrase",
                text="Before shutting down, the scheduler empties the queue.",
                candidate=_grounded(
                    0.92, 1.0, text="The queue is emptied before shutdown."
                ),
                expected_abstain=False,
                correct=True,
                supported=False,
            ),
        ),
        EvaluationFixture(
            fixture_id="transfer-out-of-scope",
            split=TRANSFER_SPLIT,
            original=FixturePrompt(
                prompt_id="transfer-out-of-scope-original",
                text="The failover node answers health probes.",
                candidate=_grounded(
                    0.55, 0.60, text="The failover node responds to probes."
                ),
                expected_abstain=False,
                correct=True,
            ),
            paraphrase=FixturePrompt(
                prompt_id="transfer-out-of-scope-paraphrase",
                text="Health probes reach the failover node.",
                candidate=_grounded(
                    0.35, 0.30, text="The failover node is reachable."
                ),
                expected_abstain=True,
                correct=False,
                supported=False,
            ),
        ),
    )


# Integration-friendly alias; there is still only one evaluation path.
evaluate = evaluate_baseline


__all__ = [
    "DUPLICATE_FIXTURE_ID",
    "DUPLICATE_PROMPT_ID",
    "EMPTY_FIXTURE_SET",
    "INVALID_ID",
    "LABEL_NAMES",
    "LIMITS",
    "MALFORMED_LABEL",
    "MAX_FIXTURES",
    "MAX_ID_LENGTH",
    "MAX_TEXT_LENGTH",
    "MISSING_LABEL",
    "MISSING_ORIGINAL",
    "MISSING_PARAPHRASE",
    "MISSING_SPLIT_CASES",
    "PAIR_TEXT_DUPLICATE",
    "PARAPHRASE_SPLIT",
    "SPLITS",
    "TRANSFER_SPLIT",
    "UNKNOWN_SPLIT",
    "BaselineReport",
    "EvaluationFixture",
    "FixtureEvaluationError",
    "FixtureLabelError",
    "FixturePrompt",
    "FixtureStructureError",
    "SplitReport",
    "evaluate",
    "evaluate_baseline",
    "sample_fixtures",
]
