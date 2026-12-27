"""Freshness-gated adjudication of externally corrected answers (V27-M02).

This module is the M02 integration seam between three existing local DEV
components, referenced by PRODUCT:F04 (selective answering) and PRODUCT:F06
(external corrections):

  * ``v27_external_correction_verifier``: claim/citation/attestation checks
    with anti self-grading;
  * ``source_freshness``: fail-closed provenance freshness judgments;
  * ``v27_adaptive_abstention_rubric``: selective answering under evidence
    statuses.

Pipeline for one :class:`CorrectionProposal` against an incumbent
``CandidateAnswer``:

  1. The external correction verifier must return ``RECORD_VERIFIED``.  A
     rejected or structurally invalid record is unverified and can never
     override an answer.
  2. Every source cited by the correction is re-adjudicated through
     ``judge_source_freshness`` with the current version registry, the
     current ACL and the explicit reference time.  A cited source without
     attested current evidence is ``unknown``.  Only ``current`` counts as
     fresh.
  3. The corrected candidate is re-assessed by the adaptive abstention
     rubric with evidence statuses derived from those freshness judgments,
     so a stale or unknown freshness triggers ``ABSTAIN`` no matter what
     status the caller's own evidence items claimed.

An outcome of ``CORRECTION_ACCEPTED`` requires all three gates together: a
verified record, ``current`` evidence for every cited source and a
non-abstained rubric verdict on the corrected candidate.  Otherwise the
incumbent answer is kept (``ORIGINAL_ANSWER_KEPT``) or the adjudication
abstains (``ABSTAINED``).  Consequently stale or missing freshness evidence
can never produce an accepted correction and an unverified correction can
never override a qualified answer.

Machine-readable reason codes (``adjudication.reasons``):

  CORRECTION_MALFORMED             the verifier refused the record envelope,
                                   claims, citations or registry structurally;
                                   ``structural_reason`` names the reason
  CORRECTION_NOT_VERIFIED          the verifier returned ``RECORD_REJECTED``;
                                   ``defect_codes`` lists the defect families
  CORRECTION_FRESHNESS_STALE       some cited source is stale at the reference time
  CORRECTION_FRESHNESS_UNKNOWN     some cited source has no judged freshness evidence
  CORRECTION_FRESHNESS_INACCESSIBLE some cited source is not ACL-granted
  CORRECTION_FRESHNESS_CONFLICTING some cited source has conflicting provenance
  CORRECTION_RUBRIC_ABSTAINED      the rubric withheld the corrected candidate
                                   (see ``corrected_reasons``)
  CORRECTION_EVIDENCE_REJECTED     the correction's cited sources cannot form
                                   valid rubric evidence (identity bounds)
  INCUMBENT_ABSTAINED              no original answer was available to keep

Freshness aggregate precedence for ``correction_freshness`` is
``unknown`` > ``conflicting`` > ``inaccessible`` > ``stale`` > ``current``.

Pure standard library: no I/O, no network, no retrieval, no model call.
``authority_granted`` is always False; scope is a local DEV candidate
component for M02, not a product or model qualification.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from collections.abc import Mapping
from itertools import islice
from typing import Optional

try:  # package-style import used by the candidate_next suites
    from candidate_next.m02 import source_freshness
    from candidate_next.m02 import v27_external_correction_verifier as correction_verifier
    from candidate_next.m02 import v27_adaptive_abstention_rubric as abstention_rubric
except ModuleNotFoundError:  # sibling-module discovery
    import source_freshness  # type: ignore[no-redef]
    import v27_external_correction_verifier as correction_verifier  # type: ignore[no-redef]
    import v27_adaptive_abstention_rubric as abstention_rubric  # type: ignore[no-redef]

CURRENT = source_freshness.CURRENT
STALE = source_freshness.STALE
CONFLICTING = source_freshness.CONFLICTING
INACCESSIBLE = source_freshness.INACCESSIBLE
MAX_SOURCE_REFS = source_freshness.MAX_SOURCE_REFS
SourceRef = source_freshness.SourceRef

ANSWER = abstention_rubric.ANSWER
QUALIFIED_ANSWER = abstention_rubric.QUALIFIED_ANSWER
ABSTAIN = abstention_rubric.ABSTAIN
MISSING = abstention_rubric.MISSING
EXPIRED = abstention_rubric.EXPIRED
AbstentionDecision = abstention_rubric.AbstentionDecision
CandidateAnswer = abstention_rubric.CandidateAnswer
EvidenceItem = abstention_rubric.EvidenceItem
RubricThresholds = abstention_rubric.RubricThresholds
DEFAULT_THRESHOLDS = abstention_rubric.DEFAULT_THRESHOLDS

VERIFIED = correction_verifier.VERIFIED
REJECTED = correction_verifier.REJECTED
InvalidRecord = correction_verifier.InvalidRecord

RECORD_MALFORMED = "RECORD_MALFORMED"

CORRECTION_ACCEPTED = "CORRECTION_ACCEPTED"
ORIGINAL_ANSWER_KEPT = "ORIGINAL_ANSWER_KEPT"
ABSTAINED = "ABSTAINED"

FRESH_UNKNOWN = "unknown"

CORRECTION_MALFORMED = "CORRECTION_MALFORMED"
CORRECTION_NOT_VERIFIED = "CORRECTION_NOT_VERIFIED"
CORRECTION_FRESHNESS_STALE = "CORRECTION_FRESHNESS_STALE"
CORRECTION_FRESHNESS_UNKNOWN = "CORRECTION_FRESHNESS_UNKNOWN"
CORRECTION_FRESHNESS_INACCESSIBLE = "CORRECTION_FRESHNESS_INACCESSIBLE"
CORRECTION_FRESHNESS_CONFLICTING = "CORRECTION_FRESHNESS_CONFLICTING"
CORRECTION_RUBRIC_ABSTAINED = "CORRECTION_RUBRIC_ABSTAINED"
CORRECTION_EVIDENCE_REJECTED = "CORRECTION_EVIDENCE_REJECTED"
INCUMBENT_ABSTAINED = "INCUMBENT_ABSTAINED"

# Deterministic reason emission order for observed freshness violations.
_FRESHNESS_REASONS = (
    (CONFLICTING, CORRECTION_FRESHNESS_CONFLICTING),
    (INACCESSIBLE, CORRECTION_FRESHNESS_INACCESSIBLE),
    (STALE, CORRECTION_FRESHNESS_STALE),
    (FRESH_UNKNOWN, CORRECTION_FRESHNESS_UNKNOWN),
)
# Worst-status-first precedence for the aggregate freshness label.
_FRESHNESS_SEVERITY = (FRESH_UNKNOWN, CONFLICTING, INACCESSIBLE, STALE)
# Freshness status -> rubric evidence status (unknown becomes MISSING).
_RUBRIC_STATUS = {
    CURRENT: CURRENT,
    STALE: STALE,
    CONFLICTING: CONFLICTING,
    INACCESSIBLE: INACCESSIBLE,
    FRESH_UNKNOWN: MISSING,
}


@dataclass(frozen=True)
class CorrectionProposal:
    """One external correction: verifier inputs, corrected answer and provenance.

    ``record`` and ``registry`` are passed through to the external correction
    verifier untouched, so a structurally invalid envelope is adjudicated as
    an unverified correction instead of crashing the pipeline.  ``source_refs``
    carries the provenance metadata judged by ``source_freshness``; it must
    cover the sources the record cites, because a cited source without a
    judged reference is treated as unknown freshness.
    """

    record: object
    registry: object
    corrected: CandidateAnswer
    source_refs: tuple = ()

    def __post_init__(self) -> None:
        if not isinstance(self.corrected, CandidateAnswer):
            raise TypeError("corrected must be a CandidateAnswer")
        if isinstance(self.source_refs, (str, bytes, dict)):
            raise TypeError("source_refs must be an iterable of SourceRef instances")
        try:
            refs = tuple(islice(iter(self.source_refs), MAX_SOURCE_REFS + 1))
        except TypeError as exc:
            raise TypeError("source_refs must be an iterable of SourceRef instances") from exc
        if len(refs) > MAX_SOURCE_REFS:
            raise ValueError(f"at most {MAX_SOURCE_REFS} source references are accepted")
        if any(not isinstance(ref, SourceRef) for ref in refs):
            raise TypeError("source_refs must contain only SourceRef instances")
        object.__setattr__(self, "source_refs", refs)


@dataclass(frozen=True)
class CorrectionAdjudication:
    """Verdict of one freshness-gated correction adjudication."""

    outcome: str
    reasons: tuple
    incumbent_verdict: str
    incumbent_reasons: tuple
    corrected_verdict: str
    corrected_reasons: tuple
    verification_status: str
    structural_reason: Optional[str]
    defect_codes: tuple
    source_freshness: tuple
    correction_freshness: str
    authority_granted: bool

    @property
    def correction_accepted(self) -> bool:
        return self.outcome == CORRECTION_ACCEPTED

    @property
    def original_kept(self) -> bool:
        return self.outcome == ORIGINAL_ANSWER_KEPT

    @property
    def abstained(self) -> bool:
        return self.outcome == ABSTAINED

    def as_dict(self) -> dict:
        return {
            "outcome": self.outcome,
            "reasons": list(self.reasons),
            "incumbent_verdict": self.incumbent_verdict,
            "incumbent_reasons": list(self.incumbent_reasons),
            "corrected_verdict": self.corrected_verdict,
            "corrected_reasons": list(self.corrected_reasons),
            "verification_status": self.verification_status,
            "structural_reason": self.structural_reason,
            "defect_codes": list(self.defect_codes),
            "source_freshness": dict(self.source_freshness),
            "correction_freshness": self.correction_freshness,
            "authority_granted": self.authority_granted,
        }


def _cited_source_ids(record: object) -> frozenset:
    """Best-effort cited source identities of a record, before validation.

    Used only to decide which identities need freshness evidence; a malformed
    record is still rejected by the verifier, so leniency here is harmless.
    """
    identities = set()
    if type(record) is dict:
        citations = record.get("citations")
        if type(citations) is list:
            for citation in citations:
                if type(citation) is dict:
                    source = citation.get("source")
                    if type(source) is str and source:
                        identities.add(source)
    return frozenset(identities)


def _identity_freshness(identity, refs, current_versions, current_acl, reference_time) -> str:
    """Freshness status of one identity: current, stale, inaccessible,
    conflicting, or unknown when no reference was supplied for it."""
    group = tuple(ref for ref in refs if ref.identity == identity)
    if not group:
        return FRESH_UNKNOWN
    judgment = source_freshness.judge_source_freshness(
        group,
        current_versions={identity: current_versions.get(identity)},
        current_acl={identity: current_acl.get(identity) is True},
        reference_time=reference_time,
    )
    if judgment.references:
        return CURRENT
    rejected = {rejection.status for rejection in judgment.rejections}
    for status in _FRESHNESS_SEVERITY:
        if status in rejected:
            return status
    return FRESH_UNKNOWN  # fail-closed: unexplained rejection is unknown freshness


def _aggregate_freshness(statuses) -> str:
    """Worst observed freshness status, or unknown when nothing was judged."""
    distinct = set(statuses)
    if not distinct:
        return FRESH_UNKNOWN
    for status in _FRESHNESS_SEVERITY:
        if status in distinct:
            return status
    return CURRENT


def _assess_corrected(corrected, statuses, thresholds) -> AbstentionDecision:
    """Re-run the abstention rubric on the corrected candidate with
    authoritative freshness-derived evidence, never caller-claimed statuses."""
    try:
        items = tuple(
            EvidenceItem(source_id=identity, status=_RUBRIC_STATUS[status], critical=True)
            for identity, status in statuses
        )
        rebuilt = replace(corrected, evidence=items)
    except (TypeError, ValueError):
        return AbstentionDecision(
            ABSTAIN,
            float(corrected.confidence),
            float(corrected.evidence_coverage),
            (CORRECTION_EVIDENCE_REJECTED,),
        )
    return abstention_rubric.evaluate_candidate_answer(rebuilt, thresholds=thresholds)


def adjudicate_correction(
    incumbent: CandidateAnswer,
    correction: CorrectionProposal,
    *,
    current_versions: Mapping,
    current_acl: Mapping,
    reference_time: source_freshness.TimeInput,
    thresholds: RubricThresholds = DEFAULT_THRESHOLDS,
) -> CorrectionAdjudication:
    """Decide whether a corrected candidate may replace the incumbent answer.

    Gates, all required for ``CORRECTION_ACCEPTED``:
    (1) the external correction verifier returns ``RECORD_VERIFIED``;
    (2) every source cited by the correction is judged ``current`` against
    the supplied version registry, ACL and reference time;
    (3) the adaptive abstention rubric answers the corrected candidate on
    evidence whose statuses come from gate (2).

    Returns a deterministic adjudication; raises TypeError/ValueError only
    for malformed adjudicator inputs, never for a bad correction, which is
    adjudicated instead of crashing.  Pure function: no I/O, no model.
    """

    if not isinstance(incumbent, CandidateAnswer):
        raise TypeError("incumbent must be a CandidateAnswer")
    if not isinstance(correction, CorrectionProposal):
        raise TypeError("correction must be a CorrectionProposal")
    if not isinstance(thresholds, RubricThresholds):
        raise TypeError("thresholds must be a RubricThresholds instance")
    if not isinstance(current_versions, Mapping) or not isinstance(current_acl, Mapping):
        raise TypeError("current_versions and current_acl must be mappings")

    incumbent_decision = abstention_rubric.evaluate_candidate_answer(
        incumbent, thresholds=thresholds
    )

    structural_reason = None
    defect_codes: tuple = ()
    try:
        report = correction_verifier.verify(correction.record, correction.registry)
        verification_status = report["status"]
        verified = verification_status == VERIFIED
        defect_codes = tuple(sorted({defect["code"] for defect in report["defects"]}))
    except InvalidRecord as exc:
        verification_status = RECORD_MALFORMED
        verified = False
        structural_reason = exc.reason

    cited = _cited_source_ids(correction.record)
    ref_ids = {ref.identity for ref in correction.source_refs}
    universe = cited if cited else ref_ids
    statuses = tuple(
        (
            identity,
            _identity_freshness(
                identity, correction.source_refs, current_versions, current_acl, reference_time
            ),
        )
        for identity in sorted(universe)
    )
    correction_freshness = _aggregate_freshness(status for _, status in statuses)
    violations = {status for _, status in statuses if status != CURRENT}
    if not statuses:
        violations = {FRESH_UNKNOWN}

    corrected_decision = _assess_corrected(correction.corrected, statuses, thresholds)

    accepted = (
        verified
        and correction_freshness == CURRENT
        and corrected_decision.answered
    )
    reasons: list = []
    if not verified:
        reasons.append(
            CORRECTION_MALFORMED if verification_status == RECORD_MALFORMED
            else CORRECTION_NOT_VERIFIED
        )
    for status, code in _FRESHNESS_REASONS:
        if status in violations:
            reasons.append(code)
    if corrected_decision.abstained:
        reasons.append(CORRECTION_RUBRIC_ABSTAINED)

    if accepted:
        outcome = CORRECTION_ACCEPTED
    elif incumbent_decision.answered:
        outcome = ORIGINAL_ANSWER_KEPT
    else:
        outcome = ABSTAINED
        reasons.append(INCUMBENT_ABSTAINED)

    return CorrectionAdjudication(
        outcome=outcome,
        reasons=tuple(reasons),
        incumbent_verdict=incumbent_decision.verdict,
        incumbent_reasons=incumbent_decision.reasons,
        corrected_verdict=corrected_decision.verdict,
        corrected_reasons=corrected_decision.reasons,
        verification_status=verification_status,
        structural_reason=structural_reason,
        defect_codes=defect_codes,
        source_freshness=statuses,
        correction_freshness=correction_freshness,
        authority_granted=False,
    )


__all__ = [
    "ABSTAIN",
    "ABSTAINED",
    "ANSWER",
    "CORRECTION_ACCEPTED",
    "CORRECTION_EVIDENCE_REJECTED",
    "CORRECTION_FRESHNESS_CONFLICTING",
    "CORRECTION_FRESHNESS_INACCESSIBLE",
    "CORRECTION_FRESHNESS_STALE",
    "CORRECTION_FRESHNESS_UNKNOWN",
    "CORRECTION_MALFORMED",
    "CORRECTION_NOT_VERIFIED",
    "CORRECTION_RUBRIC_ABSTAINED",
    "CONFLICTING",
    "CURRENT",
    "CandidateAnswer",
    "CorrectionAdjudication",
    "CorrectionProposal",
    "DEFAULT_THRESHOLDS",
    "EvidenceItem",
    "EXPIRED",
    "FRESH_UNKNOWN",
    "INCUMBENT_ABSTAINED",
    "INACCESSIBLE",
    "MISSING",
    "ORIGINAL_ANSWER_KEPT",
    "QUALIFIED_ANSWER",
    "RECORD_MALFORMED",
    "REJECTED",
    "RubricThresholds",
    "STALE",
    "SourceRef",
    "VERIFIED",
    "MAX_SOURCE_REFS",
    "adjudicate_correction",
]
