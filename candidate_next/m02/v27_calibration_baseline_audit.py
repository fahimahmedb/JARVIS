"""Held-out audit of calibration baselines and abstention thresholds.

This module audits calibration claims against held-out evidence under a strict
split discipline.  Abstention thresholds are tuned on a *selection* split only;
every reported calibration number is computed on a disjoint held-out
*evaluation* split.  A claim is accepted only when it documents its threshold
selection, carries a held-out report with baseline, reliability and abstention
metrics, and demonstrably shares no case with the evaluation split.

Verdicts are deliberately asymmetric and fail-closed:

* ``REJECT`` -- the claim lacks required held-out baseline evidence (missing
  report, missing baseline/reliability/abstention metrics, baseline computed on
  a split other than the held-out evaluation split, undeclared or inconsistent
  case provenance, or a threshold selection that is not reproducible from its
  own documented trials).
* ``FAIL`` -- abstention thresholds were tuned on the evaluation split, either
  declared directly or concealed behind overlapping case identifiers.

Reused contracts: candidate shapes, rubric thresholds and the abstention
metrics come from :mod:`candidate_next.m02.v27_adaptive_abstention_rubric`, so
baseline, reliability and abstention numbers share one decision definition.
The audit cross-checks documented trials for internal reproducibility; raw
selection cases must be supplied to recompute a trial table.

Limits: this is a pure stdlib adapter for synthetic or already verified labels.
It performs no I/O, no network access, no wall-clock or random reads, no model
call and no production mutation.  It is a local M02 DEV candidate for PRODUCT
F02 evidence handling, not a product, model or calibration qualification.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
import math
import pathlib
import sys
from typing import Optional

# Keep ``candidate_next.m02`` imports independent of the caller's working
# directory, so the rubric module is only ever loaded under one identity.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    CalibrationMetrics,
    CandidateAnswer,
    DEFAULT_THRESHOLDS,
    HeldOutCase,
    RubricThresholds,
    compute_calibration_metrics,
)

SELECTION_SPLIT = "selection"
EVALUATION_SPLIT = "evaluation"

PASS = "PASS"
REJECT = "REJECT"
FAIL = "FAIL"

OBJECTIVE_ABSTENTION_F1 = "abstention_f1"
SUPPORTED_OBJECTIVES = frozenset((OBJECTIVE_ABSTENTION_F1,))

RELIABILITY_BINS = 10
MAX_CASES = 10000
MAX_GRID_POINTS = 101
MAX_ID_LENGTH = 128
MAX_LABEL_LENGTH = 64

DEFAULT_THRESHOLD_GRID = tuple(round(point / 20.0, 2) for point in range(21))

MISSING_THRESHOLD_SELECTION = "MISSING_THRESHOLD_SELECTION"
MISSING_HELD_OUT_REPORT = "MISSING_HELD_OUT_REPORT"
MISSING_HELD_OUT_BASELINE = "MISSING_HELD_OUT_BASELINE"
MISSING_RELIABILITY_METRICS = "MISSING_RELIABILITY_METRICS"
MISSING_ABSTENTION_METRICS = "MISSING_ABSTENTION_METRICS"
BASELINE_NOT_HELD_OUT = "BASELINE_NOT_HELD_OUT"
HELD_OUT_CASE_MISMATCH = "HELD_OUT_CASE_MISMATCH"
EMPTY_EVALUATION_SPLIT = "EMPTY_EVALUATION_SPLIT"
DUPLICATE_CASE_ID = "DUPLICATE_CASE_ID"
SELECTION_PROVENANCE_MISMATCH = "SELECTION_PROVENANCE_MISMATCH"
THRESHOLD_TUNING_SPLIT_UNDECLARED = "THRESHOLD_TUNING_SPLIT_UNDECLARED"
THRESHOLD_SELECTION_NOT_REPRODUCIBLE = "THRESHOLD_SELECTION_NOT_REPRODUCIBLE"
EVIDENCE_CASE_MISMATCH = "EVIDENCE_CASE_MISMATCH"
EVIDENCE_NOT_REPRODUCIBLE = "EVIDENCE_NOT_REPRODUCIBLE"

THRESHOLDS_TUNED_ON_EVALUATION_SPLIT = "THRESHOLDS_TUNED_ON_EVALUATION_SPLIT"
EVALUATION_SPLIT_LEAKAGE = "EVALUATION_SPLIT_LEAKAGE"

REJECT_REASONS = frozenset(
    (
        MISSING_THRESHOLD_SELECTION,
        MISSING_HELD_OUT_REPORT,
        MISSING_HELD_OUT_BASELINE,
        MISSING_RELIABILITY_METRICS,
        MISSING_ABSTENTION_METRICS,
        BASELINE_NOT_HELD_OUT,
        HELD_OUT_CASE_MISMATCH,
        EMPTY_EVALUATION_SPLIT,
        DUPLICATE_CASE_ID,
        SELECTION_PROVENANCE_MISMATCH,
        THRESHOLD_TUNING_SPLIT_UNDECLARED,
        THRESHOLD_SELECTION_NOT_REPRODUCIBLE,
        EVIDENCE_CASE_MISMATCH,
        EVIDENCE_NOT_REPRODUCIBLE,
    )
)
FAIL_REASONS = frozenset(
    (THRESHOLDS_TUNED_ON_EVALUATION_SPLIT, EVALUATION_SPLIT_LEAKAGE)
)

LIMITS = (
    "Thresholds are tuned on the selection split only; reported metrics come "
    "from the held-out evaluation split.",
    "Labels are caller-supplied synthetic or already verified correctness "
    "values; truth is never established here.",
    "Documented trials are checked for internal reproducibility; recomputing "
    "them requires the raw selection cases.",
    "This is a local M02 DEV candidate, not a product or model qualification.",
)


class CalibrationAuditError(ValueError):
    """Fail-closed base error carrying a verdict and stable reason codes."""

    def __init__(self, verdict: str, reasons: Iterable[str]):
        self.verdict = verdict
        self.reasons = tuple(reasons)
        super().__init__(f"{verdict}: {', '.join(self.reasons)}")


class CalibrationClaimRejected(CalibrationAuditError):
    """``REJECT``: the claim lacks required held-out baseline evidence."""

    def __init__(self, reasons: Iterable[str]):
        super().__init__(REJECT, reasons)


class EvaluationSplitLeakageError(CalibrationAuditError):
    """``FAIL``: abstention thresholds were tuned on the evaluation split."""

    def __init__(self, reasons: Iterable[str]):
        super().__init__(FAIL, reasons)


def _probability(name: str, value: object) -> None:
    """Require a finite int/float probability; bool and numeric text are invalid."""

    if type(value) not in (int, float):
        raise TypeError(f"{name} must be an int or float probability")
    if type(value) is float and not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < 0 or value > 1:
        raise ValueError(f"{name} must be between 0 and 1 inclusive")


def _text(name: str, value: object, limit: int) -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a string")
    if not value or len(value) > limit or value != value.strip():
        raise ValueError(
            f"{name} must be non-empty, trimmed, and at most {limit} characters"
        )


def _count(name: str, value: object) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an int count")
    if value < 0:
        raise ValueError(f"{name} must be zero or positive")


def _sequence(name: str, values: object, limit: int) -> tuple:
    """Materialize a bounded non-string iterable exactly once."""

    if isinstance(values, (str, bytes, dict)):
        raise TypeError(f"{name} must be an iterable")
    try:
        items = tuple(islice(iter(values), limit + 1))
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable") from exc
    if len(items) > limit:
        raise ValueError(f"at most {limit} entries are accepted in {name}")
    return items


def _id_tuple(name: str, values: object) -> tuple[str, ...]:
    items = _sequence(name, values, MAX_CASES)
    for item in items:
        _text(f"{name} entry", item, MAX_ID_LENGTH)
    return items


def _grid(name: str, values: object) -> tuple[float, ...]:
    items = _sequence(name, values, MAX_GRID_POINTS)
    if not items:
        raise ValueError(f"{name} must contain at least one threshold")
    for item in items:
        _probability(f"{name} entry", item)
    points = tuple(float(item) for item in items)
    if len(set(points)) != len(points):
        raise ValueError(f"{name} values must be unique")
    return points


def _records(name: str, values: object) -> tuple["CaseRecord", ...]:
    items = _sequence(name, values, MAX_CASES)
    if not items:
        raise ValueError(f"at least one case is required in {name}")
    if any(not isinstance(item, CaseRecord) for item in items):
        raise TypeError(f"{name} must contain only CaseRecord instances")
    return items


def _optional_probability(name: str, value: object) -> None:
    if value is not None:
        _probability(name, value)


def _number(name: str, value: object, *, bound: Optional[float] = None) -> None:
    """Require a finite int/float; optionally bound its magnitude."""

    if type(value) not in (int, float):
        raise TypeError(f"{name} must be an int or float")
    if type(value) is float and not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if bound is not None and abs(value) > bound:
        raise ValueError(f"{name} magnitude must be at most {bound}")


def _optional_number(name: str, value: object, *, bound: Optional[float] = None) -> None:
    if value is not None:
        _number(name, value, bound=bound)


@dataclass(frozen=True)
class CaseRecord:
    """One candidate answer with its case identifier and held-out label.

    ``correct`` is the independent held-out correctness label; this module
    never derives it and never inspects answer text.
    """

    case_id: str
    candidate: CandidateAnswer
    correct: bool

    def __post_init__(self) -> None:
        _text("case_id", self.case_id, MAX_ID_LENGTH)
        if not isinstance(self.candidate, CandidateAnswer):
            raise TypeError("candidate must be a CandidateAnswer")
        if type(self.correct) is not bool:
            raise TypeError("correct must be a bool")

    def as_dict(self) -> dict[str, object]:
        return {
            "case_id": self.case_id,
            "confidence": float(self.candidate.confidence),
            "correct": self.correct,
        }


@dataclass(frozen=True)
class PolicyMetrics:
    """Answer/abstain counts of a reference policy over held-out labels."""

    case_count: int
    answered_count: int
    abstained_count: int
    answer_accuracy: Optional[float]
    abstention_precision: Optional[float]
    abstention_recall: Optional[float]

    def __post_init__(self) -> None:
        for name in ("case_count", "answered_count", "abstained_count"):
            _count(name, getattr(self, name))
        if self.case_count < 1:
            raise ValueError("case_count must be positive")
        if self.answered_count + self.abstained_count != self.case_count:
            raise ValueError("answered_count and abstained_count must cover case_count")
        for name in (
            "answer_accuracy",
            "abstention_precision",
            "abstention_recall",
        ):
            _optional_probability(name, getattr(self, name))

    @property
    def selective_coverage(self) -> float:
        return self.answered_count / self.case_count

    @property
    def abstention_rate(self) -> float:
        return self.abstained_count / self.case_count

    def as_dict(self) -> dict[str, object]:
        return {
            "case_count": self.case_count,
            "answered_count": self.answered_count,
            "abstained_count": self.abstained_count,
            "answer_accuracy": self.answer_accuracy,
            "abstention_precision": self.abstention_precision,
            "abstention_recall": self.abstention_recall,
            "selective_coverage": self.selective_coverage,
            "abstention_rate": self.abstention_rate,
        }


@dataclass(frozen=True)
class BaselineMetrics:
    """Held-out baseline comparison for the reported calibration numbers.

    ``selection_base_rate`` is fitted on the selection split only; the constant
    predictor is therefore a genuine held-out baseline rather than an
    evaluation-split oracle.  ``brier_skill_score`` is ``None`` when the
    constant baseline incurs no error at all.
    """

    selection_base_rate: float
    constant_predictor_brier: float
    model_brier: float
    brier_skill_score: Optional[float]
    always_answer: PolicyMetrics
    always_abstain: PolicyMetrics

    def __post_init__(self) -> None:
        _probability("selection_base_rate", self.selection_base_rate)
        _probability("constant_predictor_brier", self.constant_predictor_brier)
        _probability("model_brier", self.model_brier)
        # A skill score is unbounded below: a model can be far worse than its
        # constant baseline, and the report must say so instead of rejecting.
        _optional_number("brier_skill_score", self.brier_skill_score)
        for name in ("always_answer", "always_abstain"):
            if not isinstance(getattr(self, name), PolicyMetrics):
                raise TypeError(f"{name} must be a PolicyMetrics instance")

    def as_dict(self) -> dict[str, object]:
        return {
            "selection_base_rate": self.selection_base_rate,
            "constant_predictor_brier": self.constant_predictor_brier,
            "model_brier": self.model_brier,
            "brier_skill_score": self.brier_skill_score,
            "always_answer": self.always_answer.as_dict(),
            "always_abstain": self.always_abstain.as_dict(),
        }


@dataclass(frozen=True)
class ReliabilityBin:
    """One fixed-width confidence bin of the reliability table."""

    index: int
    lower: float
    upper: float
    count: int
    mean_confidence: float
    accuracy: float
    absolute_error: float

    def __post_init__(self) -> None:
        _count("index", self.index)
        if self.index >= RELIABILITY_BINS:
            raise ValueError("index must address a configured reliability bin")
        _count("count", self.count)
        if self.count < 1:
            raise ValueError("count must be positive")
        _probability("lower", self.lower)
        _probability("upper", self.upper)
        _probability("mean_confidence", self.mean_confidence)
        _probability("accuracy", self.accuracy)
        _probability("absolute_error", self.absolute_error)

    def as_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "lower": self.lower,
            "upper": self.upper,
            "count": self.count,
            "mean_confidence": self.mean_confidence,
            "accuracy": self.accuracy,
            "absolute_error": self.absolute_error,
        }


@dataclass(frozen=True)
class ReliabilityMetrics:
    """Confidence reliability on the held-out evaluation split."""

    case_count: int
    bin_count: int
    mean_confidence: float
    observed_accuracy: float
    calibration_in_the_large: float
    expected_calibration_error: float
    max_calibration_error: float
    bins: tuple[ReliabilityBin, ...]

    def __post_init__(self) -> None:
        _count("case_count", self.case_count)
        if self.case_count < 1:
            raise ValueError("case_count must be positive")
        _count("bin_count", self.bin_count)
        if self.bin_count != RELIABILITY_BINS:
            raise ValueError("bin_count must match the configured reliability bins")
        for name in (
            "mean_confidence",
            "observed_accuracy",
            "expected_calibration_error",
            "max_calibration_error",
        ):
            _probability(name, getattr(self, name))
        _number("calibration_in_the_large", self.calibration_in_the_large, bound=1.0)
        bins = _sequence("bins", self.bins, RELIABILITY_BINS)
        if any(not isinstance(item, ReliabilityBin) for item in bins):
            raise TypeError("bins must contain only ReliabilityBin instances")
        if sum(item.count for item in bins) != self.case_count:
            raise ValueError("bin counts must cover case_count")
        object.__setattr__(self, "bins", bins)

    def as_dict(self) -> dict[str, object]:
        return {
            "case_count": self.case_count,
            "bin_count": self.bin_count,
            "mean_confidence": self.mean_confidence,
            "observed_accuracy": self.observed_accuracy,
            "calibration_in_the_large": self.calibration_in_the_large,
            "expected_calibration_error": self.expected_calibration_error,
            "max_calibration_error": self.max_calibration_error,
            "bins": [item.as_dict() for item in self.bins],
        }


@dataclass(frozen=True)
class ThresholdTrial:
    """One documented grid point of the abstention-threshold selection."""

    threshold: float
    objective: str
    objective_value: float
    case_count: int
    answered_count: int
    abstained_count: int
    selective_coverage: float
    answer_accuracy: Optional[float]
    abstention_precision: Optional[float]
    abstention_recall: Optional[float]

    def __post_init__(self) -> None:
        _probability("threshold", self.threshold)
        _text("objective", self.objective, MAX_LABEL_LENGTH)
        _probability("objective_value", self.objective_value)
        for name in ("case_count", "answered_count", "abstained_count"):
            _count(name, getattr(self, name))
        if self.case_count < 1:
            raise ValueError("case_count must be positive")
        if self.answered_count + self.abstained_count != self.case_count:
            raise ValueError("answered_count and abstained_count must cover case_count")
        _probability("selective_coverage", self.selective_coverage)
        _optional_probability("answer_accuracy", self.answer_accuracy)
        _optional_probability("abstention_precision", self.abstention_precision)
        _optional_probability("abstention_recall", self.abstention_recall)

    def as_dict(self) -> dict[str, object]:
        return {
            "threshold": self.threshold,
            "objective": self.objective,
            "objective_value": self.objective_value,
            "case_count": self.case_count,
            "answered_count": self.answered_count,
            "abstained_count": self.abstained_count,
            "selective_coverage": self.selective_coverage,
            "answer_accuracy": self.answer_accuracy,
            "abstention_precision": self.abstention_precision,
            "abstention_recall": self.abstention_recall,
        }


@dataclass(frozen=True)
class ThresholdSelection:
    """Fully documented abstention-threshold selection on the selection split.

    ``trials`` must document every ``grid`` point exactly once and in order, so
    the winner is reproducible from the recorded objective values alone.
    """

    tuned_on: str
    selection_case_ids: tuple[str, ...]
    objective: str
    grid: tuple[float, ...]
    trials: tuple[ThresholdTrial, ...]
    selected: float

    def __post_init__(self) -> None:
        _text("tuned_on", self.tuned_on, MAX_LABEL_LENGTH)
        object.__setattr__(
            self, "selection_case_ids", _id_tuple("selection_case_ids", self.selection_case_ids)
        )
        _text("objective", self.objective, MAX_LABEL_LENGTH)
        if self.objective not in SUPPORTED_OBJECTIVES:
            raise ValueError(
                f"objective must be one of {sorted(SUPPORTED_OBJECTIVES)}"
            )
        grid = _grid("grid", self.grid)
        object.__setattr__(self, "grid", grid)
        trials = _sequence("trials", self.trials, MAX_GRID_POINTS)
        if any(not isinstance(item, ThresholdTrial) for item in trials):
            raise TypeError("trials must contain only ThresholdTrial instances")
        if len(trials) != len(grid):
            raise ValueError("trials must document every grid point exactly once")
        for point, trial in zip(grid, trials):
            if float(trial.threshold) != point:
                raise ValueError("trial thresholds must match the grid in order")
            if trial.objective != self.objective:
                raise ValueError("trial objectives must match the declared objective")
        _probability("selected", self.selected)
        selected = float(self.selected)
        if selected not in grid:
            raise ValueError("selected must be a documented grid point")
        object.__setattr__(self, "trials", trials)
        object.__setattr__(self, "selected", selected)

    @property
    def thresholds(self) -> RubricThresholds:
        """Map the tuned abstention boundary onto the frozen rubric thresholds.

        Tuning moves only the abstention boundary: the direct answer tier keeps
        its frozen default floor and coverage gates, so tuning can never relax
        them.
        """

        return thresholds_for(self.selected)

    @property
    def winner(self) -> ThresholdTrial:
        """Winner reproducible from the documented trials alone.

        Maximizes the objective value and breaks ties toward the higher (more
        conservative) threshold, exactly as ``select_abstention_threshold``.
        """

        return max(self.trials, key=lambda trial: (trial.objective_value, trial.threshold))

    @property
    def selected_trial(self) -> ThresholdTrial:
        for trial in self.trials:
            if float(trial.threshold) == self.selected:
                return trial
        raise ValueError("selected must be a documented grid point")

    def as_dict(self) -> dict[str, object]:
        return {
            "tuned_on": self.tuned_on,
            "selection_case_ids": list(self.selection_case_ids),
            "objective": self.objective,
            "grid": list(self.grid),
            "selected": self.selected,
            "trials": [trial.as_dict() for trial in self.trials],
            "thresholds": _thresholds_dict(self.thresholds),
        }


@dataclass(frozen=True)
class HeldOutCalibrationReport:
    """Calibration report over one split, with three independent metric blocks.

    ``baseline``, ``reliability`` and ``abstention`` are optional only so that
    deficient claims can be represented and audited; ``compute_held_out_report``
    always fills all three.
    """

    split: str = EVALUATION_SPLIT
    case_ids: tuple[str, ...] = ()
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS
    baseline: Optional[BaselineMetrics] = None
    reliability: Optional[ReliabilityMetrics] = None
    abstention: Optional[CalibrationMetrics] = None

    def __post_init__(self) -> None:
        _text("split", self.split, MAX_LABEL_LENGTH)
        object.__setattr__(self, "case_ids", _id_tuple("case_ids", self.case_ids))
        if not isinstance(self.thresholds, RubricThresholds):
            raise TypeError("thresholds must be a RubricThresholds instance")
        if self.baseline is not None and not isinstance(self.baseline, BaselineMetrics):
            raise TypeError("baseline must be a BaselineMetrics instance or None")
        if self.reliability is not None and not isinstance(
            self.reliability, ReliabilityMetrics
        ):
            raise TypeError("reliability must be a ReliabilityMetrics instance or None")
        if self.abstention is not None and not isinstance(
            self.abstention, CalibrationMetrics
        ):
            raise TypeError("abstention must be a CalibrationMetrics instance or None")

    @property
    def held_out(self) -> bool:
        return self.split == EVALUATION_SPLIT

    def as_dict(self) -> dict[str, object]:
        return {
            "split": self.split,
            "case_ids": list(self.case_ids),
            "thresholds": _thresholds_dict(self.thresholds),
            "baseline": self.baseline.as_dict() if self.baseline else None,
            "reliability": self.reliability.as_dict() if self.reliability else None,
            "abstention": self.abstention.as_dict() if self.abstention else None,
        }


@dataclass(frozen=True)
class SplitLeakageCheck:
    """Cross-split identifier comparison backing the no-leakage statement."""

    selection_case_ids: tuple[str, ...]
    evaluation_case_ids: tuple[str, ...]
    overlap_ids: tuple[str, ...]
    duplicate_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "selection_case_ids", _id_tuple("selection_case_ids", self.selection_case_ids)
        )
        object.__setattr__(
            self, "evaluation_case_ids", _id_tuple("evaluation_case_ids", self.evaluation_case_ids)
        )
        object.__setattr__(self, "overlap_ids", _id_tuple("overlap_ids", self.overlap_ids))
        object.__setattr__(self, "duplicate_ids", _id_tuple("duplicate_ids", self.duplicate_ids))

    @property
    def leak_free(self) -> bool:
        return not self.overlap_ids

    @property
    def clean(self) -> bool:
        return self.leak_free and not self.duplicate_ids

    def as_dict(self) -> dict[str, object]:
        return {
            "selection_case_ids": list(self.selection_case_ids),
            "evaluation_case_ids": list(self.evaluation_case_ids),
            "overlap_ids": list(self.overlap_ids),
            "duplicate_ids": list(self.duplicate_ids),
            "leak_free": self.leak_free,
            "clean": self.clean,
        }


@dataclass(frozen=True)
class CalibrationClaim:
    """A calibration claim under audit: report, threshold selection, provenance.

    The split identifier lists are declared independently of the evidence
    objects so the audit can cross-check them instead of trusting a boolean.
    """

    claim_id: str
    selection_case_ids: tuple[str, ...] = ()
    evaluation_case_ids: tuple[str, ...] = ()
    threshold_selection: Optional[ThresholdSelection] = None
    report: Optional[HeldOutCalibrationReport] = None

    def __post_init__(self) -> None:
        _text("claim_id", self.claim_id, MAX_ID_LENGTH)
        object.__setattr__(
            self, "selection_case_ids", _id_tuple("selection_case_ids", self.selection_case_ids)
        )
        object.__setattr__(
            self, "evaluation_case_ids", _id_tuple("evaluation_case_ids", self.evaluation_case_ids)
        )
        if self.threshold_selection is not None and not isinstance(
            self.threshold_selection, ThresholdSelection
        ):
            raise TypeError("threshold_selection must be a ThresholdSelection or None")
        if self.report is not None and not isinstance(self.report, HeldOutCalibrationReport):
            raise TypeError("report must be a HeldOutCalibrationReport or None")

    def as_dict(self) -> dict[str, object]:
        return {
            "claim_id": self.claim_id,
            "selection_case_ids": list(self.selection_case_ids),
            "evaluation_case_ids": list(self.evaluation_case_ids),
            "threshold_selection": (
                self.threshold_selection.as_dict() if self.threshold_selection else None
            ),
            "report": self.report.as_dict() if self.report else None,
        }


@dataclass(frozen=True)
class CalibrationDossier:
    """Selection, held-out report and leakage check built in one discipline."""

    threshold_selection: ThresholdSelection
    report: HeldOutCalibrationReport
    leakage: SplitLeakageCheck

    def __post_init__(self) -> None:
        if not isinstance(self.threshold_selection, ThresholdSelection):
            raise TypeError("threshold_selection must be a ThresholdSelection")
        if not isinstance(self.report, HeldOutCalibrationReport):
            raise TypeError("report must be a HeldOutCalibrationReport")
        if not isinstance(self.leakage, SplitLeakageCheck):
            raise TypeError("leakage must be a SplitLeakageCheck")

    @property
    def evaluation_split_leakage(self) -> bool:
        return not self.leakage.clean

    def to_claim(self, claim_id: str) -> CalibrationClaim:
        return CalibrationClaim(
            claim_id=claim_id,
            selection_case_ids=self.threshold_selection.selection_case_ids,
            evaluation_case_ids=self.report.case_ids,
            threshold_selection=self.threshold_selection,
            report=self.report,
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "threshold_selection": self.threshold_selection.as_dict(),
            "report": self.report.as_dict(),
            "leakage": self.leakage.as_dict(),
            "evaluation_split_leakage": self.evaluation_split_leakage,
        }


@dataclass(frozen=True)
class ClaimAudit:
    """Machine-readable audit verdict with stable reason codes."""

    claim_id: str
    verdict: str
    reasons: tuple[str, ...]

    def __post_init__(self) -> None:
        _text("claim_id", self.claim_id, MAX_ID_LENGTH)
        if self.verdict not in (PASS, REJECT, FAIL):
            raise ValueError("verdict must be PASS, REJECT or FAIL")
        object.__setattr__(self, "reasons", tuple(self.reasons))
        if any(reason not in REJECT_REASONS | FAIL_REASONS for reason in self.reasons):
            raise ValueError("reasons must be known audit reason codes")

    @property
    def accepted(self) -> bool:
        return self.verdict == PASS

    @property
    def refused(self) -> bool:
        return self.verdict != PASS

    @property
    def reject_reasons(self) -> tuple[str, ...]:
        return tuple(reason for reason in self.reasons if reason in REJECT_REASONS)

    @property
    def fail_reasons(self) -> tuple[str, ...]:
        return tuple(reason for reason in self.reasons if reason in FAIL_REASONS)

    def as_dict(self) -> dict[str, object]:
        return {
            "claim_id": self.claim_id,
            "verdict": self.verdict,
            "reasons": list(self.reasons),
            "accepted": self.accepted,
            "reject_reasons": list(self.reject_reasons),
            "fail_reasons": list(self.fail_reasons),
        }


def _thresholds_dict(thresholds: RubricThresholds) -> dict[str, float]:
    return {
        "answer_confidence": float(thresholds.answer_confidence),
        "qualified_confidence": float(thresholds.qualified_confidence),
        "answer_coverage": float(thresholds.answer_coverage),
        "qualified_coverage": float(thresholds.qualified_coverage),
    }


def _duplicates(ids: tuple[str, ...]) -> tuple[str, ...]:
    seen: set[str] = set()
    repeated: set[str] = set()
    for item in ids:
        if item in seen:
            repeated.add(item)
        seen.add(item)
    return tuple(sorted(repeated))


def _held_out(records: tuple[CaseRecord, ...]) -> tuple[HeldOutCase, ...]:
    return tuple(HeldOutCase(record.candidate, record.correct) for record in records)


def _abstention_f1(precision: Optional[float], recall: Optional[float]) -> float:
    """Harmonic mean of abstention precision/recall; undefined pairs score 0."""

    if precision is None or recall is None:
        return 0.0
    total = precision + recall
    if total == 0.0:
        return 0.0
    return 2.0 * precision * recall / total


def _policy_metrics(
    correct: tuple[bool, ...], answered: tuple[bool, ...]
) -> PolicyMetrics:
    if len(correct) != len(answered):
        raise ValueError("correct and answered must have the same length")
    count = len(correct)
    answered_count = sum(answered)
    abstained_count = count - answered_count
    correct_answers = sum(1 for label, take in zip(correct, answered) if label and take)
    incorrect_total = sum(1 for label in correct if not label)
    incorrect_answered = sum(
        1 for label, take in zip(correct, answered) if not label and take
    )
    true_abstentions = incorrect_total - incorrect_answered
    return PolicyMetrics(
        case_count=count,
        answered_count=answered_count,
        abstained_count=abstained_count,
        answer_accuracy=(correct_answers / answered_count if answered_count else None),
        abstention_precision=(
            true_abstentions / abstained_count if abstained_count else None
        ),
        abstention_recall=(
            true_abstentions / incorrect_total if incorrect_total else None
        ),
    )


def thresholds_for(threshold: float) -> RubricThresholds:
    """Map one tuned abstention boundary onto the frozen rubric thresholds.

    Only ``qualified_confidence`` moves with the tuned boundary.  The direct
    answer tier keeps its frozen default floor and both coverage gates, so a
    tuned threshold can make answering stricter but never looser.
    """

    _probability("threshold", threshold)
    floor = float(DEFAULT_THRESHOLDS.answer_confidence)
    return RubricThresholds(
        answer_confidence=max(float(threshold), floor),
        qualified_confidence=float(threshold),
        answer_coverage=float(DEFAULT_THRESHOLDS.answer_coverage),
        qualified_coverage=float(DEFAULT_THRESHOLDS.qualified_coverage),
    )


def check_split_leakage(
    selection_case_ids: object, evaluation_case_ids: object
) -> SplitLeakageCheck:
    """Compare split membership and report overlap and duplicate identifiers."""

    selection_ids = _id_tuple("selection_case_ids", selection_case_ids)
    evaluation_ids = _id_tuple("evaluation_case_ids", evaluation_case_ids)
    overlap = tuple(sorted(set(selection_ids) & set(evaluation_ids)))
    duplicates = tuple(sorted(set(_duplicates(selection_ids)) | set(_duplicates(evaluation_ids))))
    return SplitLeakageCheck(selection_ids, evaluation_ids, overlap, duplicates)


def fit_base_rate(selection_cases: object) -> float:
    """Fit the constant-predictor base rate on the selection split only."""

    records = _records("selection_cases", selection_cases)
    return math.fsum(int(record.correct) for record in records) / len(records)


def compute_baseline_metrics(
    evaluation_cases: object, *, selection_base_rate: object
) -> BaselineMetrics:
    """Held-out Brier baselines and naive answer/abstain policy references.

    ``selection_base_rate`` must be fitted on the selection split.  The Brier
    scores use the same binary target as the rubric (1 correct, 0 incorrect) so
    ``model_brier`` equals the rubric's ``brier_score``.
    """

    _probability("selection_base_rate", selection_base_rate)
    records = _records("evaluation_cases", evaluation_cases)
    correct = tuple(record.correct for record in records)
    count = len(records)
    constant_brier = math.fsum(
        (float(selection_base_rate) - int(label)) ** 2 for label in correct
    ) / count
    model_brier = math.fsum(
        (float(record.candidate.confidence) - int(record.correct)) ** 2
        for record in records
    ) / count
    skill = None if constant_brier == 0.0 else 1.0 - model_brier / constant_brier
    return BaselineMetrics(
        selection_base_rate=float(selection_base_rate),
        constant_predictor_brier=constant_brier,
        model_brier=model_brier,
        brier_skill_score=skill,
        always_answer=_policy_metrics(correct, (True,) * count),
        always_abstain=_policy_metrics(correct, (False,) * count),
    )


def compute_reliability_metrics(evaluation_cases: object) -> ReliabilityMetrics:
    """Fixed-bin confidence reliability (ECE, MCE, calibration-in-the-large)."""

    records = _records("evaluation_cases", evaluation_cases)
    count = len(records)
    buckets: list[list[tuple[float, bool]]] = [
        [] for _ in range(RELIABILITY_BINS)
    ]
    for record in records:
        confidence = float(record.candidate.confidence)
        index = min(int(confidence * RELIABILITY_BINS), RELIABILITY_BINS - 1)
        buckets[index].append((confidence, record.correct))

    bins: list[ReliabilityBin] = []
    errors: list[float] = []
    weights: list[float] = []
    for index, bucket in enumerate(buckets):
        if not bucket:
            continue
        mean_confidence = math.fsum(item[0] for item in bucket) / len(bucket)
        accuracy = math.fsum(int(item[1]) for item in bucket) / len(bucket)
        absolute_error = abs(accuracy - mean_confidence)
        errors.append(absolute_error)
        weights.append(len(bucket) / count)
        bins.append(
            ReliabilityBin(
                index=index,
                lower=index / RELIABILITY_BINS,
                upper=(index + 1) / RELIABILITY_BINS,
                count=len(bucket),
                mean_confidence=mean_confidence,
                accuracy=accuracy,
                absolute_error=absolute_error,
            )
        )

    mean_confidence = math.fsum(
        float(record.candidate.confidence) for record in records
    ) / count
    observed_accuracy = math.fsum(int(record.correct) for record in records) / count
    return ReliabilityMetrics(
        case_count=count,
        bin_count=RELIABILITY_BINS,
        mean_confidence=mean_confidence,
        observed_accuracy=observed_accuracy,
        calibration_in_the_large=mean_confidence - observed_accuracy,
        expected_calibration_error=math.fsum(
            weight * error for weight, error in zip(weights, errors)
        ),
        max_calibration_error=max(errors),
        bins=tuple(bins),
    )


def compute_threshold_trials(
    selection_cases: object, *, grid: object = DEFAULT_THRESHOLD_GRID
) -> tuple[ThresholdTrial, ...]:
    """Score every grid point on the selection split with the frozen rubric."""

    records = _records("selection_cases", selection_cases)
    points = _grid("grid", grid)
    held_out = _held_out(records)
    trials: list[ThresholdTrial] = []
    for point in points:
        metrics = compute_calibration_metrics(held_out, thresholds=thresholds_for(point))
        precision = metrics.abstention_precision
        recall = metrics.abstention_recall
        trials.append(
            ThresholdTrial(
                threshold=point,
                objective=OBJECTIVE_ABSTENTION_F1,
                objective_value=_abstention_f1(precision, recall),
                case_count=metrics.case_count,
                answered_count=metrics.answered_count,
                abstained_count=metrics.abstained_count,
                selective_coverage=metrics.selective_coverage,
                answer_accuracy=metrics.answer_accuracy,
                abstention_precision=precision,
                abstention_recall=recall,
            )
        )
    return tuple(trials)


def select_abstention_threshold(
    selection_cases: object,
    *,
    grid: object = DEFAULT_THRESHOLD_GRID,
    objective: str = OBJECTIVE_ABSTENTION_F1,
) -> ThresholdSelection:
    """Tune the abstention threshold on the selection split only.

    The winner maximizes the abstention F1 of the frozen rubric on selection
    cases; ties are broken toward the higher (more conservative) threshold.
    Evaluation cases are never accepted here.
    """

    _text("objective", objective, MAX_LABEL_LENGTH)
    if objective not in SUPPORTED_OBJECTIVES:
        raise ValueError(f"objective must be one of {sorted(SUPPORTED_OBJECTIVES)}")
    records = _records("selection_cases", selection_cases)
    points = _grid("grid", grid)
    trials = compute_threshold_trials(records, grid=points)
    winner = max(trials, key=lambda trial: (trial.objective_value, trial.threshold))
    return ThresholdSelection(
        tuned_on=SELECTION_SPLIT,
        selection_case_ids=tuple(record.case_id for record in records),
        objective=objective,
        grid=points,
        trials=trials,
        selected=winner.threshold,
    )


def compute_held_out_report(
    evaluation_cases: object,
    *,
    selection_base_rate: object,
    thresholds: RubricThresholds,
) -> HeldOutCalibrationReport:
    """Produce the held-out report: baseline, reliability and abstention blocks."""

    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")
    records = _records("evaluation_cases", evaluation_cases)
    return HeldOutCalibrationReport(
        split=EVALUATION_SPLIT,
        case_ids=tuple(record.case_id for record in records),
        thresholds=thresholds,
        baseline=compute_baseline_metrics(
            records, selection_base_rate=selection_base_rate
        ),
        reliability=compute_reliability_metrics(records),
        abstention=compute_calibration_metrics(_held_out(records), thresholds=thresholds),
    )


def build_held_out_calibration(
    selection_cases: object,
    evaluation_cases: object,
    *,
    grid: object = DEFAULT_THRESHOLD_GRID,
    objective: str = OBJECTIVE_ABSTENTION_F1,
) -> CalibrationDossier:
    """Tune on selection cases and report on disjoint held-out evaluation cases.

    Shared or duplicated case identifiers are refused before anything is tuned,
    so no dossier can ever carry evaluation-split leakage.
    """

    selection_records = _records("selection_cases", selection_cases)
    evaluation_records = _records("evaluation_cases", evaluation_cases)
    check = check_split_leakage(
        [record.case_id for record in selection_records],
        [record.case_id for record in evaluation_records],
    )
    if check.duplicate_ids:
        raise ValueError(
            f"duplicate case identifiers: {', '.join(check.duplicate_ids)}"
        )
    if not check.leak_free:
        raise EvaluationSplitLeakageError((EVALUATION_SPLIT_LEAKAGE,))
    selection = select_abstention_threshold(selection_records, grid=grid, objective=objective)
    report = compute_held_out_report(
        evaluation_records,
        selection_base_rate=fit_base_rate(selection_records),
        thresholds=selection.thresholds,
    )
    return CalibrationDossier(threshold_selection=selection, report=report, leakage=check)


def audit_calibration_claim(
    claim: CalibrationClaim,
    *,
    selection_cases: object = None,
    evaluation_cases: object = None,
) -> ClaimAudit:
    """Audit one calibration claim against its declared held-out evidence.

    Without raw cases the audit verifies structure, provenance, documented
    trial reproducibility and split disjointness.  When both raw case sets are
    supplied, the selection and the report are additionally recomputed and
    compared with the claimed objects.

    ``FAIL`` outranks ``REJECT``: a claim that both lacks baseline evidence and
    tuned thresholds on the evaluation split is reported with every reason and
    the more severe verdict.  ``accepted`` is true only for ``PASS``.
    """

    if not isinstance(claim, CalibrationClaim):
        raise TypeError("claim must be a CalibrationClaim")
    if (selection_cases is None) != (evaluation_cases is None):
        raise ValueError(
            "selection_cases and evaluation_cases must be supplied together"
        )

    reasons: list[str] = []

    def note(reason: str) -> None:
        if reason not in reasons:
            reasons.append(reason)

    selection_ids = claim.selection_case_ids
    evaluation_ids = claim.evaluation_case_ids
    selection = claim.threshold_selection
    report = claim.report

    if not evaluation_ids:
        note(EMPTY_EVALUATION_SPLIT)
    if _duplicates(selection_ids) or _duplicates(evaluation_ids):
        note(DUPLICATE_CASE_ID)

    if selection is None:
        note(MISSING_THRESHOLD_SELECTION)
    if report is None:
        note(MISSING_HELD_OUT_REPORT)
        note(MISSING_HELD_OUT_BASELINE)
    else:
        if report.baseline is None:
            note(MISSING_HELD_OUT_BASELINE)
        if report.reliability is None:
            note(MISSING_RELIABILITY_METRICS)
        if report.abstention is None:
            note(MISSING_ABSTENTION_METRICS)
        if report.split != EVALUATION_SPLIT:
            note(BASELINE_NOT_HELD_OUT)
        if set(report.case_ids) != set(evaluation_ids):
            note(HELD_OUT_CASE_MISMATCH)

    tuning_ids: tuple[str, ...] = ()
    if selection is not None:
        tuning_ids = selection.selection_case_ids
        if selection.tuned_on == EVALUATION_SPLIT:
            note(THRESHOLDS_TUNED_ON_EVALUATION_SPLIT)
        elif selection.tuned_on != SELECTION_SPLIT:
            note(THRESHOLD_TUNING_SPLIT_UNDECLARED)
        if set(tuning_ids) != set(selection_ids):
            note(SELECTION_PROVENANCE_MISMATCH)
        if selection.winner.threshold != selection.selected:
            note(THRESHOLD_SELECTION_NOT_REPRODUCIBLE)  # documented trials disagree

    tuned = set(selection_ids) | set(tuning_ids)
    evaluated = set(evaluation_ids) | set(report.case_ids if report else ())
    if tuned & evaluated:
        note(EVALUATION_SPLIT_LEAKAGE)

    if selection_cases is not None:
        selection_records = _records("selection_cases", selection_cases)
        evaluation_records = _records("evaluation_cases", evaluation_cases)
        if {record.case_id for record in selection_records} != set(
            selection_ids
        ) or {record.case_id for record in evaluation_records} != set(evaluation_ids):
            note(EVIDENCE_CASE_MISMATCH)
        else:
            grid = selection.grid if selection is not None else DEFAULT_THRESHOLD_GRID
            objective = (
                selection.objective if selection is not None else OBJECTIVE_ABSTENTION_F1
            )
            try:
                rebuilt = build_held_out_calibration(
                    selection_records, evaluation_records, grid=grid, objective=objective
                )
            except EvaluationSplitLeakageError:
                note(EVALUATION_SPLIT_LEAKAGE)
            else:
                if selection is not None and rebuilt.threshold_selection != selection:
                    note(EVIDENCE_NOT_REPRODUCIBLE)
                if report is not None and rebuilt.report != report:
                    note(EVIDENCE_NOT_REPRODUCIBLE)

    verdict = (
        FAIL
        if any(reason in FAIL_REASONS for reason in reasons)
        else REJECT
        if reasons
        else PASS
    )
    return ClaimAudit(claim_id=claim.claim_id, verdict=verdict, reasons=tuple(reasons))


def verify_calibration_claim(
    claim: CalibrationClaim,
    *,
    selection_cases: object = None,
    evaluation_cases: object = None,
) -> ClaimAudit:
    """Enforce one claim: raise on ``REJECT``/``FAIL``, else return the audit."""

    result = audit_calibration_claim(
        claim, selection_cases=selection_cases, evaluation_cases=evaluation_cases
    )
    if result.verdict == FAIL:
        raise EvaluationSplitLeakageError(result.reasons)
    if result.verdict == REJECT:
        raise CalibrationClaimRejected(result.reasons)
    return result


__all__ = [
    "BASELINE_NOT_HELD_OUT",
    "BaselineMetrics",
    "CalibrationAuditError",
    "CalibrationClaim",
    "CalibrationClaimRejected",
    "CalibrationDossier",
    "CaseRecord",
    "ClaimAudit",
    "DEFAULT_THRESHOLD_GRID",
    "DUPLICATE_CASE_ID",
    "DEFAULT_THRESHOLDS",
    "EVALUATION_SPLIT",
    "EVALUATION_SPLIT_LEAKAGE",
    "EVIDENCE_CASE_MISMATCH",
    "EVIDENCE_NOT_REPRODUCIBLE",
    "EMPTY_EVALUATION_SPLIT",
    "EvaluationSplitLeakageError",
    "FAIL",
    "FAIL_REASONS",
    "HELD_OUT_CASE_MISMATCH",
    "HeldOutCalibrationReport",
    "LIMITS",
    "MISSING_ABSTENTION_METRICS",
    "MISSING_HELD_OUT_BASELINE",
    "MISSING_HELD_OUT_REPORT",
    "MISSING_RELIABILITY_METRICS",
    "MISSING_THRESHOLD_SELECTION",
    "OBJECTIVE_ABSTENTION_F1",
    "PASS",
    "PolicyMetrics",
    "REJECT",
    "REJECT_REASONS",
    "RELIABILITY_BINS",
    "ReliabilityBin",
    "ReliabilityMetrics",
    "SELECTION_PROVENANCE_MISMATCH",
    "SELECTION_SPLIT",
    "SUPPORTED_OBJECTIVES",
    "SplitLeakageCheck",
    "THRESHOLD_SELECTION_NOT_REPRODUCIBLE",
    "THRESHOLD_TUNING_SPLIT_UNDECLARED",
    "THRESHOLDS_TUNED_ON_EVALUATION_SPLIT",
    "ThresholdSelection",
    "ThresholdTrial",
    "audit_calibration_claim",
    "build_held_out_calibration",
    "check_split_leakage",
    "compute_baseline_metrics",
    "compute_held_out_report",
    "compute_reliability_metrics",
    "compute_threshold_trials",
    "fit_base_rate",
    "select_abstention_threshold",
    "thresholds_for",
    "verify_calibration_claim",
]
