"""Deterministic selective answering and held-out uncertainty calibration.

This is a pure decision adapter for synthetic or already verified inputs.  It
neither retrieves evidence nor establishes that an answer is true.  Coverage is
supplied by an upstream evidence aggregator, while freshness uses the same
status vocabulary as ``source_freshness``.  An explicit contradiction flag is
an unresolved upstream finding, not something inferred from answer text.

The rubric is deliberately fail-closed: malformed probabilities are rejected;
missing, expired, conflicting, or ungrounded support yields ``ABSTAIN``.  A
confidence greater than evidence coverage is never silently clipped.  The
calibration routine uses independent held-out correctness labels and includes
*all* cases in its Brier-like score, including abstentions.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
import math
from typing import Optional

from candidate_next.m02.source_freshness import (
    CONFLICTING,
    CURRENT,
    INACCESSIBLE,
    STALE,
)

ANSWER = "ANSWER"
QUALIFIED_ANSWER = "QUALIFIED_ANSWER"
ABSTAIN = "ABSTAIN"

EXPIRED = "EXPIRED"
MISSING = "MISSING"

MAX_EVIDENCE_ITEMS = 128
MAX_HELD_OUT_CASES = 10000
MAX_ANSWER_LENGTH = 8192
MAX_SOURCE_ID_LENGTH = 128

_MISSING_STATUSES = frozenset((MISSING, INACCESSIBLE))
_EXPIRED_STATUSES = frozenset((EXPIRED, STALE))
_ALLOWED_STATUSES = frozenset(
    (CURRENT, STALE, CONFLICTING, INACCESSIBLE, EXPIRED, MISSING)
)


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


@dataclass(frozen=True)
class EvidenceItem:
    """Minimal upstream evidence features consumed by the rubric.

    ``contradicts`` means that this source participates in an unresolved
    contradiction.  It is decisive only for a critical source; a non-critical
    contradiction caps an otherwise strong result at ``QUALIFIED_ANSWER``.
    ``supports_answer=False`` records that the source does not ground the claim.
    """

    source_id: str
    status: str = CURRENT
    critical: bool = False
    contradicts: bool = False
    supports_answer: bool = True

    def __post_init__(self) -> None:
        _text("source_id", self.source_id, MAX_SOURCE_ID_LENGTH)
        if type(self.status) is not str or self.status not in _ALLOWED_STATUSES:
            raise ValueError("status is not a recognized evidence state")
        for name in ("critical", "contradicts", "supports_answer"):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be a bool")


@dataclass(frozen=True)
class CandidateAnswer:
    """A candidate claim and its independently assessed support features."""

    text: str
    confidence: float
    evidence_coverage: float
    evidence: tuple[EvidenceItem, ...] = ()

    def __post_init__(self) -> None:
        _text("text", self.text, MAX_ANSWER_LENGTH)
        _probability("confidence", self.confidence)
        _probability("evidence_coverage", self.evidence_coverage)
        if isinstance(self.evidence, (str, bytes, dict)):
            raise TypeError("evidence must be an iterable of EvidenceItem instances")
        try:
            items = tuple(islice(iter(self.evidence), MAX_EVIDENCE_ITEMS + 1))
        except TypeError as exc:
            raise TypeError(
                "evidence must be an iterable of EvidenceItem instances"
            ) from exc
        if len(items) > MAX_EVIDENCE_ITEMS:
            raise ValueError(f"at most {MAX_EVIDENCE_ITEMS} evidence items are accepted")
        if any(not isinstance(item, EvidenceItem) for item in items):
            raise TypeError("evidence must contain only EvidenceItem instances")
        identities = [item.source_id for item in items]
        if len(set(identities)) != len(identities):
            raise ValueError("evidence source_id values must be unique")
        object.__setattr__(self, "evidence", items)


@dataclass(frozen=True)
class RubricThresholds:
    """Inclusive thresholds for direct and qualified answers."""

    answer_confidence: float = 0.80
    qualified_confidence: float = 0.50
    answer_coverage: float = 0.90
    qualified_coverage: float = 0.60

    def __post_init__(self) -> None:
        for name in (
            "answer_confidence",
            "qualified_confidence",
            "answer_coverage",
            "qualified_coverage",
        ):
            _probability(name, getattr(self, name))
        if self.qualified_confidence > self.answer_confidence:
            raise ValueError("qualified_confidence cannot exceed answer_confidence")
        if self.qualified_coverage > self.answer_coverage:
            raise ValueError("qualified_coverage cannot exceed answer_coverage")


DEFAULT_THRESHOLDS = RubricThresholds()


@dataclass(frozen=True)
class AbstentionDecision:
    """A verdict with stable reason codes and no unnecessary answer-content copy."""

    verdict: str
    confidence: float
    evidence_coverage: float
    reasons: tuple[str, ...] = ()

    @property
    def abstained(self) -> bool:
        return self.verdict == ABSTAIN

    @property
    def answered(self) -> bool:
        return self.verdict in (ANSWER, QUALIFIED_ANSWER)

    def as_dict(self) -> dict[str, object]:
        return {
            "verdict": self.verdict,
            "confidence": self.confidence,
            "evidence_coverage": self.evidence_coverage,
            "reasons": list(self.reasons),
            "abstained": self.abstained,
        }


@dataclass(frozen=True)
class HeldOutCase:
    """A candidate paired with an independent, exact held-out correctness label."""

    candidate: CandidateAnswer
    correct: bool

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, CandidateAnswer):
            raise TypeError("candidate must be a CandidateAnswer")
        if type(self.correct) is not bool:
            raise TypeError("correct must be a bool")


@dataclass(frozen=True)
class CalibrationMetrics:
    """Aggregate metrics; undefined precision/recall/accuracy are ``None``."""

    case_count: int
    brier_score: float
    answered_count: int
    abstained_count: int
    selective_coverage: float
    answer_accuracy: Optional[float]
    abstention_precision: Optional[float]
    abstention_recall: Optional[float]

    @property
    def brier_like_score(self) -> float:
        return self.brier_score

    @property
    def abstention_rate(self) -> float:
        return self.abstained_count / self.case_count

    def as_dict(self) -> dict[str, object]:
        return {
            "case_count": self.case_count,
            "brier_score": self.brier_score,
            "answered_count": self.answered_count,
            "abstained_count": self.abstained_count,
            "selective_coverage": self.selective_coverage,
            "answer_accuracy": self.answer_accuracy,
            "abstention_precision": self.abstention_precision,
            "abstention_recall": self.abstention_recall,
            "abstention_rate": self.abstention_rate,
        }


def evaluate_candidate_answer(
    candidate: CandidateAnswer,
    *,
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS,
) -> AbstentionDecision:
    """Emit ``ANSWER``, ``QUALIFIED_ANSWER``, or fail-closed ``ABSTAIN``.

    Confidence cannot exceed the supplied evidence coverage.  This deliberately
    simple support bound avoids treating a high self-reported probability as
    independent evidence.  Threshold comparisons are inclusive and no rounding
    is applied to decision inputs.
    """

    if not isinstance(candidate, CandidateAnswer):
        raise TypeError("candidate must be a CandidateAnswer")
    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")

    items = candidate.evidence
    reasons: list[str] = []

    if not items or any(item.status in _MISSING_STATUSES for item in items):
        reasons.append("MISSING_EVIDENCE")
    if any(item.status in _EXPIRED_STATUSES for item in items):
        reasons.append("EXPIRED_EVIDENCE")
    if any(item.status == CONFLICTING for item in items):
        reasons.append("CONFLICTING_EVIDENCE")
    if any(item.critical and item.contradicts for item in items):
        reasons.append("CRITICAL_SOURCE_CONTRADICTION")
    if not any(
        item.status == CURRENT and item.supports_answer for item in items
    ):
        reasons.append("UNGROUNDED_ANSWER")
    if candidate.confidence > candidate.evidence_coverage:
        reasons.append("CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT")

    if reasons:
        return AbstentionDecision(
            ABSTAIN,
            float(candidate.confidence),
            float(candidate.evidence_coverage),
            tuple(reasons),
        )

    qualifications: list[str] = []
    if any(not item.critical and item.contradicts for item in items):
        qualifications.append("NON_CRITICAL_SOURCE_CONTRADICTION")

    if (
        candidate.confidence >= thresholds.answer_confidence
        and candidate.evidence_coverage >= thresholds.answer_coverage
        and not qualifications
    ):
        return AbstentionDecision(
            ANSWER,
            float(candidate.confidence),
            float(candidate.evidence_coverage),
        )

    if (
        candidate.confidence >= thresholds.qualified_confidence
        and candidate.evidence_coverage >= thresholds.qualified_coverage
    ):
        if candidate.confidence < thresholds.answer_confidence:
            qualifications.append("MODERATE_CONFIDENCE")
        if candidate.evidence_coverage < thresholds.answer_coverage:
            qualifications.append("MODERATE_EVIDENCE_COVERAGE")
        return AbstentionDecision(
            QUALIFIED_ANSWER,
            float(candidate.confidence),
            float(candidate.evidence_coverage),
            tuple(qualifications),
        )

    if candidate.confidence < thresholds.qualified_confidence:
        qualifications.append("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD")
    if candidate.evidence_coverage < thresholds.qualified_coverage:
        qualifications.append("COVERAGE_BELOW_QUALIFIED_THRESHOLD")
    return AbstentionDecision(
        ABSTAIN,
        float(candidate.confidence),
        float(candidate.evidence_coverage),
        tuple(qualifications),
    )


def compute_calibration_metrics(
    cases: Iterable[HeldOutCase],
    *,
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS,
) -> CalibrationMetrics:
    """Compute deterministic calibration and selective-abstention metrics.

    The binary Brier-like target is held-out correctness (1 for correct, 0 for
    incorrect), and every candidate confidence contributes to the score.  For
    abstention metrics, an abstention on an incorrect candidate is a true
    positive.  Consequently, precision is ``TP / all abstentions`` and recall
    is ``TP / all incorrect candidates``.  Empty denominators return ``None``
    rather than inventing a perfect or zero score.
    """

    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")
    if isinstance(cases, (str, bytes, dict)):
        raise TypeError("cases must be an iterable of HeldOutCase instances")
    try:
        held_out = tuple(islice(iter(cases), MAX_HELD_OUT_CASES + 1))
    except TypeError as exc:
        raise TypeError("cases must be an iterable of HeldOutCase instances") from exc
    if len(held_out) > MAX_HELD_OUT_CASES:
        raise ValueError(f"at most {MAX_HELD_OUT_CASES} held-out cases are accepted")
    if not held_out:
        raise ValueError("at least one held-out case is required")
    if any(not isinstance(case, HeldOutCase) for case in held_out):
        raise TypeError("cases must contain only HeldOutCase instances")

    decisions = [
        evaluate_candidate_answer(case.candidate, thresholds=thresholds)
        for case in held_out
    ]
    count = len(held_out)
    brier = math.fsum(
        (float(case.candidate.confidence) - int(case.correct)) ** 2
        for case in held_out
    ) / count

    answered = [
        case for case, decision in zip(held_out, decisions) if decision.answered
    ]
    abstained = [
        case for case, decision in zip(held_out, decisions) if decision.abstained
    ]
    incorrect_count = sum(not case.correct for case in held_out)
    true_abstentions = sum(not case.correct for case in abstained)
    correct_answers = sum(case.correct for case in answered)

    return CalibrationMetrics(
        case_count=count,
        brier_score=brier,
        answered_count=len(answered),
        abstained_count=len(abstained),
        selective_coverage=len(answered) / count,
        answer_accuracy=(correct_answers / len(answered) if answered else None),
        abstention_precision=(
            true_abstentions / len(abstained) if abstained else None
        ),
        abstention_recall=(
            true_abstentions / incorrect_count if incorrect_count else None
        ),
    )


# A concise alias for consumers whose boundary is named simply "answer".
evaluate_answer = evaluate_candidate_answer
CalibrationCase = HeldOutCase


__all__ = [
    "ABSTAIN",
    "ANSWER",
    "AbstentionDecision",
    "CONFLICTING",
    "CURRENT",
    "CalibrationCase",
    "CalibrationMetrics",
    "CandidateAnswer",
    "DEFAULT_THRESHOLDS",
    "EXPIRED",
    "EvidenceItem",
    "HeldOutCase",
    "INACCESSIBLE",
    "MAX_EVIDENCE_ITEMS",
    "MAX_HELD_OUT_CASES",
    "MISSING",
    "QUALIFIED_ANSWER",
    "RubricThresholds",
    "STALE",
    "compute_calibration_metrics",
    "evaluate_answer",
    "evaluate_candidate_answer",
]
