"""V27-M02 integration of the abstention rubric with the correction verifier.

This module connects three already-qualified local components without changing
any of them:

* ``v27_adaptive_abstention_rubric.evaluate_candidate_answer`` decides ANSWER /
  QUALIFIED_ANSWER / ABSTAIN from confidence, coverage and evidence status;
* ``v27_external_correction_verifier.verify`` grades a writer correction record
  against the attestation registry;
* ``source_freshness.judge_source_freshness`` selects current, ACL-authorized
  source references.

The combined decision is fail-closed: a correction record that is missing,
structurally invalid or rejected by the verifier, and any candidate evidence
source that is not confirmed current by the freshness judge, each force
``ABSTAIN`` even when the rubric alone would have answered.  Missing
correction evidence is recorded as ``CORRECTION_MISSING``, never treated as a
verified acceptance.  The verifier report and the freshness judgment are
preserved inside the returned decision so the abstention remains auditable.

Pure standard library: no I/O, no network, no model, no wall clock, no
authority granted.  Scope is a local DEV candidate component for M02; this is
local input readiness, not a product or model qualification.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass

from candidate_next.m02.source_freshness import (
    FreshnessJudgment,
    judge_source_freshness,
)
from candidate_next.m02.v27_adaptive_abstention_rubric import (
    ABSTAIN,
    ANSWER,
    DEFAULT_THRESHOLDS,
    QUALIFIED_ANSWER,
    AbstentionDecision,
    CandidateAnswer,
    RubricThresholds,
    evaluate_candidate_answer,
)
from candidate_next.m02.v27_external_correction_verifier import (
    VERIFIED as RECORD_VERIFIED,
    InvalidRecord,
    verify,
)

# Correction-evidence states preserved in every decision.
CORRECTION_VERIFIED = "CORRECTION_VERIFIED"
CORRECTION_REJECTED = "CORRECTION_REJECTED"
CORRECTION_MISSING = "CORRECTION_MISSING"
CORRECTION_INVALID = "CORRECTION_INVALID"
_CORRECTION_STATES = frozenset(
    (CORRECTION_VERIFIED, CORRECTION_REJECTED, CORRECTION_MISSING, CORRECTION_INVALID)
)
_REPORT_STATES = frozenset((CORRECTION_VERIFIED, CORRECTION_REJECTED))

# Forced-abstention reason codes owned by this integration layer.
MISSING_CORRECTION_EVIDENCE = "MISSING_CORRECTION_EVIDENCE"
INVALID_CORRECTION_RECORD = "INVALID_CORRECTION_RECORD"
UNRESOLVED_CORRECTION = "UNRESOLVED_CORRECTION"
SOURCE_NOT_CONFIRMED_CURRENT = "SOURCE_NOT_CONFIRMED_CURRENT"

_VERDICTS = frozenset((ANSWER, QUALIFIED_ANSWER, ABSTAIN))


@dataclass(frozen=True)
class CorrectionEvidence:
    """The correction verifier's outcome, preserved without reinterpretation.

    ``report`` is the full ``verify()`` report when the record was admitted
    (verified or rejected) and is a deep copy so later caller mutation cannot
    rewrite the evidence behind a decision.  ``invalid_reason`` carries the
    verifier's structural refusal reason; a missing record keeps both empty and
    is flagged by ``state == CORRECTION_MISSING``, never by a silent pass.
    """

    state: str
    invalid_reason: str | None = None
    report: dict | None = None
    defect_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.state) is not str or self.state not in _CORRECTION_STATES:
            raise ValueError("state is not a recognized correction-evidence state")
        if self.state in _REPORT_STATES:
            if type(self.report) is not dict:
                raise ValueError(f"{self.state} requires the verifier report")
        elif self.report is not None:
            raise ValueError(f"{self.state} must not carry a verifier report")
        if self.invalid_reason is not None and type(self.invalid_reason) is not str:
            raise TypeError("invalid_reason must be a string or None")
        if (
            any(type(code) is not str for code in self.defect_codes)
            or len(set(self.defect_codes)) != len(self.defect_codes)
        ):
            raise ValueError("defect_codes must be unique strings")

    def as_dict(self) -> dict[str, object]:
        return {
            "state": self.state,
            "invalid_reason": self.invalid_reason,
            "defect_codes": list(self.defect_codes),
            "report": deepcopy(self.report),
        }


@dataclass(frozen=True)
class IntegratedAbstentionDecision:
    """Rubric verdict additionally gated by correction and freshness evidence.

    ``verdict`` is ``ABSTAIN`` whenever any gate forces it or the rubric itself
    abstained; otherwise it is the rubric's ANSWER or QUALIFIED_ANSWER.  The
    rubric decision, the correction evidence and the freshness judgment stay
    attached so each outcome remains independently auditable.
    """

    verdict: str
    reasons: tuple[str, ...]
    rubric: AbstentionDecision
    correction: CorrectionEvidence
    freshness: FreshnessJudgment
    unconfirmed_sources: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.verdict) is not str or self.verdict not in _VERDICTS:
            raise ValueError("verdict is not a recognized decision verdict")
        if not isinstance(self.rubric, AbstentionDecision):
            raise TypeError("rubric must be an AbstentionDecision")
        if not isinstance(self.correction, CorrectionEvidence):
            raise TypeError("correction must be a CorrectionEvidence instance")
        if not isinstance(self.freshness, FreshnessJudgment):
            raise TypeError("freshness must be a FreshnessJudgment instance")
        if (
            any(type(reason) is not str for reason in self.reasons)
            or len(set(self.reasons)) != len(self.reasons)
        ):
            raise ValueError("reasons must be unique strings")
        if (
            any(type(source_id) is not str for source_id in self.unconfirmed_sources)
            or len(set(self.unconfirmed_sources)) != len(self.unconfirmed_sources)
        ):
            raise ValueError("unconfirmed_sources must be unique strings")
        if self.verdict == ABSTAIN and not self.reasons:
            raise ValueError("an abstention requires at least one reason code")

    @property
    def abstained(self) -> bool:
        return self.verdict == ABSTAIN

    @property
    def answered(self) -> bool:
        return self.verdict in (ANSWER, QUALIFIED_ANSWER)

    def as_dict(self) -> dict[str, object]:
        return {
            "verdict": self.verdict,
            "reasons": list(self.reasons),
            "abstained": self.abstained,
            "rubric": self.rubric.as_dict(),
            "correction": self.correction.as_dict(),
            "freshness": {
                "reference_time": self.freshness.reference_time,
                "accepted_source_ids": sorted(
                    ref.identity for ref in self.freshness.references
                ),
                "rejections": [
                    {"status": item.status, "reason": item.reason, "count": item.count}
                    for item in self.freshness.rejections
                ],
            },
            "unconfirmed_sources": list(self.unconfirmed_sources),
        }


def _evaluate_correction(
    correction_record: object,
    attestation_registry: object,
) -> CorrectionEvidence:
    """Grade the correction record without ever inventing acceptance."""

    if correction_record is None:
        return CorrectionEvidence(CORRECTION_MISSING)
    try:
        report = verify(correction_record, attestation_registry)
    except InvalidRecord as exc:
        return CorrectionEvidence(CORRECTION_INVALID, invalid_reason=exc.reason)
    codes = tuple(sorted({defect["code"] for defect in report["defects"]}))
    state = (
        CORRECTION_VERIFIED if report["status"] == RECORD_VERIFIED else CORRECTION_REJECTED
    )
    return CorrectionEvidence(state, report=deepcopy(report), defect_codes=codes)


def _confirm_sources(
    candidate: CandidateAnswer,
    freshness: FreshnessJudgment,
) -> tuple[str, ...]:
    """Sorted candidate evidence sources absent from the accepted references.

    Freshness rejections are aggregate and non-identifying by design, so the
    only safe per-source statement is membership: a candidate source is
    confirmed current exactly when the judge accepted its identity.
    """

    accepted = frozenset(ref.identity for ref in freshness.references)
    return tuple(
        sorted(
            item.source_id
            for item in candidate.evidence
            if item.source_id not in accepted
        )
    )


def decide_with_correction(
    candidate: CandidateAnswer,
    *,
    correction_record: dict | None = None,
    attestation_registry: dict | None = None,
    sources: Iterable = (),
    current_versions: Mapping | None = None,
    current_acl: Mapping | None = None,
    reference_time=None,
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS,
) -> IntegratedAbstentionDecision:
    """Answer only when rubric, correction verifier and freshness all agree.

    Structural misuse of the boundary itself (bad candidate or thresholds type)
    raises; every evidence-level problem (missing, invalid or rejected
    correction; stale, conflicting, inaccessible or unjudged source) becomes a
    deterministic ``ABSTAIN`` with reason codes and preserved evidence.
    """

    if not isinstance(candidate, CandidateAnswer):
        raise TypeError("candidate must be a CandidateAnswer")
    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")

    rubric_decision = evaluate_candidate_answer(candidate, thresholds=thresholds)
    correction = _evaluate_correction(correction_record, attestation_registry)
    freshness = judge_source_freshness(
        () if sources is None else sources,
        current_versions={} if current_versions is None else current_versions,
        current_acl={} if current_acl is None else current_acl,
        reference_time=reference_time,
    )
    unconfirmed = _confirm_sources(candidate, freshness)

    reasons: list[str] = []
    forced = False
    if correction.state == CORRECTION_MISSING:
        reasons.append(MISSING_CORRECTION_EVIDENCE)
        forced = True
    elif correction.state == CORRECTION_INVALID:
        reasons.append(INVALID_CORRECTION_RECORD)
        forced = True
    elif correction.state == CORRECTION_REJECTED:
        reasons.append(UNRESOLVED_CORRECTION)
        forced = True
    if unconfirmed:
        reasons.append(SOURCE_NOT_CONFIRMED_CURRENT)
        forced = True
    reasons.extend(rubric_decision.reasons)
    reasons = list(dict.fromkeys(reasons))

    verdict = ABSTAIN if forced or rubric_decision.abstained else rubric_decision.verdict
    if verdict == ABSTAIN and not reasons:
        reasons = [SOURCE_NOT_CONFIRMED_CURRENT]
    return IntegratedAbstentionDecision(
        verdict=verdict,
        reasons=tuple(reasons),
        rubric=rubric_decision,
        correction=correction,
        freshness=freshness,
        unconfirmed_sources=unconfirmed,
    )


__all__ = [
    "ABSTAIN",
    "ANSWER",
    "CORRECTION_INVALID",
    "CORRECTION_MISSING",
    "CORRECTION_REJECTED",
    "CORRECTION_VERIFIED",
    "CorrectionEvidence",
    "INVALID_CORRECTION_RECORD",
    "IntegratedAbstentionDecision",
    "MISSING_CORRECTION_EVIDENCE",
    "QUALIFIED_ANSWER",
    "SOURCE_NOT_CONFIRMED_CURRENT",
    "UNRESOLVED_CORRECTION",
    "decide_with_correction",
]
