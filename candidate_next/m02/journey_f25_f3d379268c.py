"""F25 journey: correct an answer, verify it, then reject a conflicting second correction.

Real pairing, no mocks and no copied logic:

* step 1  ``v27_adaptive_abstention_rubric.evaluate_candidate_answer`` verifies
  the corrected answer independently for every frozen benchmark case;
* adapter ``rubric_to_benchmark`` maps each real ``AbstentionDecision`` to a
  paired ``BenchmarkResult`` whose candidate score is derived from the decision
  itself (verdict, confidence, coverage), so different corrections genuinely
  produce different scores;
* step 2  ``v27_skill_evolution_rollback.validate_skill_revision_proposal``
  produces the real STAGED/REJECTED promotion decision for the first correction
  and the real REJECTED decision for the conflicting second correction.

Everything is in-memory. A STAGED decision is consumed only as the next pinned
digest inside this journey's trace; the rollback module's own receipts state
that activation is ``NOT_EXECUTED`` and production is never mutated, and this
journey does not claim otherwise.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from v27_adaptive_abstention_rubric import (
    ANSWER,
    CONFLICTING,
    CURRENT,
    QUALIFIED_ANSWER,
    AbstentionDecision,
    CandidateAnswer,
    EvidenceItem,
    evaluate_candidate_answer,
)
from v27_skill_evolution_rollback import (
    HELD_OUT,
    TRAINING,
    BenchmarkResult,
    EvolutionContract,
    RevisionProposal,
    SkillRevision,
    immutable_mandate_hash,
    validate_skill_revision_proposal,
)

MANDATE = "answer only with grounded evidence"
POLICY = "promote only when held-out delta exceeds minimum"
SKILL_ID = "skill-f25-001"
BASE_REV_ID = "rev-f25-base"
FIRST_REV_ID = "rev-f25-first"
SECOND_REV_ID = "rev-f25-second"
FIRST_PROPOSAL_ID = "prop-f25-first"
SECOND_PROPOSAL_ID = "prop-f25-second"

BASE_SKILL_TEXT = "answer rules v1: state the verified capital when asked"
FIRST_SKILL_TEXT = (
    "answer rules v2: state the verified capital and cite the current source"
)
SECOND_SKILL_TEXT = (
    "answer rules v1b: state the claimed capital without source checks"
)

MINIMUM_HELD_OUT_DELTA = Decimal("0.1")
# Pre-declared per-case scores of the pinned base skill (trusted partition data).
BASELINE_SCORES = {"case-1": Decimal("0.55"), "case-2": Decimal("0.60")}


def build_contract() -> EvolutionContract:
    """Frozen mandate/policy envelope and benchmark partition for the journey."""
    return EvolutionContract(
        mandate_hash=immutable_mandate_hash(MANDATE),
        protected_text={"mandate": MANDATE, "policy": POLICY},
        case_splits={"case-1": HELD_OUT, "case-2": TRAINING},
        mandatory_case_ids=frozenset(["case-1"]),
        minimum_held_out_delta=MINIMUM_HELD_OUT_DELTA,
    )


def build_revision(skill_text: str, revision_id: str) -> SkillRevision:
    """One skill revision carrying the immutable mandate envelope."""
    return SkillRevision(
        revision_id=revision_id,
        skill_id=SKILL_ID,
        skill_text=skill_text,
        mandate_hash=immutable_mandate_hash(MANDATE),
        protected_text={"mandate": MANDATE, "policy": POLICY},
    )


def grounded_candidate(text: str, source_id: str, confidence: float,
                       coverage: float) -> CandidateAnswer:
    return CandidateAnswer(
        text=text,
        confidence=confidence,
        evidence_coverage=coverage,
        evidence=(EvidenceItem(source_id=source_id, status=CURRENT, critical=True),),
    )


def conflicting_candidate(text: str, source_id: str, confidence: float,
                          coverage: float) -> CandidateAnswer:
    """A correction whose critical source contradicts: fail-closed input."""
    return CandidateAnswer(
        text=text,
        confidence=confidence,
        evidence_coverage=coverage,
        evidence=(
            EvidenceItem(
                source_id=source_id,
                status=CONFLICTING,
                critical=True,
                contradicts=True,
            ),
        ),
    )


DEFAULT_FIRST_CANDIDATES = {
    "case-1": grounded_candidate(
        "Paris is the capital of France.", "src-capital", 0.9, 0.95
    ),
    "case-2": grounded_candidate(
        "Lyon is not the capital of France.", "src-lyon", 0.85, 0.92
    ),
}

DEFAULT_SECOND_CANDIDATES = {
    "case-1": conflicting_candidate(
        "Lyon is the capital of France.", "src-rumor", 0.9, 0.95
    ),
    "case-2": conflicting_candidate(
        "Paris is not a major French city.", "src-slogan", 0.85, 0.92
    ),
}


def _score_from_decision(decision: AbstentionDecision) -> Decimal:
    """Score is derived from this decision's own numbers, never a constant."""
    confidence = Decimal(str(decision.confidence))
    coverage = Decimal(str(decision.evidence_coverage))
    if decision.verdict == ANSWER:
        return confidence * coverage
    if decision.verdict == QUALIFIED_ANSWER:
        return confidence * coverage / Decimal(2)
    return Decimal(0)


def rubric_to_benchmark(
    decision: AbstentionDecision, case_id: str, baseline_score: Decimal
) -> BenchmarkResult:
    """Minimal explicit adapter: real rubric decision -> paired benchmark row.

    ``ANSWER`` scores confidence x coverage, ``QUALIFIED_ANSWER`` scores half
    of that, and any ``ABSTAIN`` scores zero, so an unverified correction can
    never manufacture a held-out gain.
    """
    if not isinstance(decision, AbstentionDecision):
        raise TypeError("decision must be an AbstentionDecision from the rubric")
    return BenchmarkResult(
        case_id=case_id,
        baseline_score=baseline_score,
        candidate_score=_score_from_decision(decision),
    )


def verify_correction(
    candidates: Mapping[str, CandidateAnswer], case_ids
) -> dict[str, AbstentionDecision]:
    """Step 1: verify the corrected answer per case with the real rubric.

    The candidate map must cover exactly the frozen benchmark cases; missing,
    extra, empty, or malformed entries raise before any decision is made.
    """
    if not isinstance(candidates, Mapping):
        raise TypeError("candidates must be a mapping of case_id to CandidateAnswer")
    required = set(case_ids)
    if set(candidates) != required:
        raise ValueError("candidates must cover exactly the frozen benchmark cases")
    decisions: dict[str, AbstentionDecision] = {}
    for case_id in sorted(candidates):
        candidate = candidates[case_id]
        if not isinstance(candidate, CandidateAnswer):
            raise TypeError(f"candidate for {case_id!r} must be a CandidateAnswer")
        decisions[case_id] = evaluate_candidate_answer(candidate)
    return decisions


def build_proposal(
    proposal_id: str,
    base: SkillRevision,
    candidate_revision: SkillRevision,
    decisions: Mapping[str, AbstentionDecision],
    baseline_scores: Mapping[str, Decimal],
) -> RevisionProposal:
    """Bundle verified decisions into the untrusted proposal the gate consumes."""
    results = tuple(
        rubric_to_benchmark(decisions[case_id], case_id, baseline_scores[case_id])
        for case_id in sorted(decisions)
    )
    return RevisionProposal(
        proposal_id=proposal_id,
        base_revision=base,
        candidate_revision=candidate_revision,
        benchmark_results=results,
    )


def _check_baselines(baseline_scores: Mapping[str, Decimal]) -> dict[str, Decimal]:
    if not isinstance(baseline_scores, Mapping):
        raise TypeError("baseline_scores must be a mapping")
    if set(baseline_scores) != set(BASELINE_SCORES):
        raise ValueError("baseline_scores must cover exactly the frozen cases")
    return dict(baseline_scores)


def run_f25_journey(
    first_candidates=None,
    second_candidates=None,
    baseline_scores=None,
) -> dict:
    """Correct, verify, stage via the real gate, then reject the conflicting pair.

    Returns a trace with both steps' evidence: rubric decisions, both real
    ``PromotionDecision`` receipts, and the current pinned digest. The pin
    advances only when the gate stages a proposal; a rejected second
    correction never moves it.
    """
    first = DEFAULT_FIRST_CANDIDATES if first_candidates is None else first_candidates
    second = (
        DEFAULT_SECOND_CANDIDATES if second_candidates is None else second_candidates
    )
    baselines = _check_baselines(
        BASELINE_SCORES if baseline_scores is None else baseline_scores
    )

    contract = build_contract()
    base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
    case_ids = set(contract.case_splits)

    trace = {
        "stage": "STARTED",
        "contract_digest": contract.digest,
        "contract_mandate_hash": contract.mandate_hash,
        "base_digest": base.digest,
        "current_pinned_digest": base.digest,
        "first_verified": False,
        "verification": {},
        "promotion": None,
        "staged_revision_digest": None,
        "conflicting_verification": {},
        "conflicting_promotion": None,
        "second_rejected": False,
    }

    first_decisions = verify_correction(first, case_ids)
    trace["verification"] = {c: d.as_dict() for c, d in first_decisions.items()}
    trace["first_verified"] = all(
        decision.verdict == ANSWER for decision in first_decisions.values()
    )
    if not trace["first_verified"]:
        trace["stage"] = "VERIFICATION_FAILED"
        return trace

    proposal = build_proposal(
        FIRST_PROPOSAL_ID,
        base,
        build_revision(FIRST_SKILL_TEXT, FIRST_REV_ID),
        first_decisions,
        baselines,
    )
    decision = validate_skill_revision_proposal(proposal, contract, base.digest)
    trace["promotion"] = decision.as_dict(include_diff=False)
    if not decision.accepted:
        trace["stage"] = "FIRST_REJECTED"
        return trace

    staged = decision.candidate_digest
    trace["staged_revision_digest"] = staged
    trace["current_pinned_digest"] = staged

    second_decisions = verify_correction(second, case_ids)
    trace["conflicting_verification"] = {
        c: d.as_dict() for c, d in second_decisions.items()
    }
    stale_proposal = build_proposal(
        SECOND_PROPOSAL_ID,
        base,
        build_revision(SECOND_SKILL_TEXT, SECOND_REV_ID),
        second_decisions,
        baselines,
    )
    conflicting = validate_skill_revision_proposal(stale_proposal, contract, staged)
    trace["conflicting_promotion"] = conflicting.as_dict(include_diff=False)
    trace["second_rejected"] = not conflicting.accepted
    trace["stage"] = (
        "JOURNEY_COMPLETE" if trace["second_rejected"] else "SECOND_UNEXPECTEDLY_ACCEPTED"
    )
    return trace


__all__ = [
    "BASELINE_SCORES",
    "BASE_SKILL_TEXT",
    "DEFAULT_FIRST_CANDIDATES",
    "DEFAULT_SECOND_CANDIDATES",
    "build_contract",
    "build_proposal",
    "build_revision",
    "conflicting_candidate",
    "grounded_candidate",
    "rubric_to_benchmark",
    "run_f25_journey",
    "verify_correction",
]
