import pathlib
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from journey_f25_f3d379268c import (
    BASELINE_SCORES,
    BASE_REV_ID,
    BASE_SKILL_TEXT,
    DEFAULT_FIRST_CANDIDATES,
    DEFAULT_SECOND_CANDIDATES,
    SECOND_REV_ID,
    build_contract,
    build_proposal,
    build_revision,
    grounded_candidate,
    rubric_to_benchmark,
    run_f25_journey,
    verify_correction,
)
from v27_adaptive_abstention_rubric import (
    ABSTAIN,
    ANSWER,
    QUALIFIED_ANSWER,
    CandidateAnswer,
    evaluate_candidate_answer,
)
from v27_skill_evolution_rollback import (
    NOT_EXECUTED,
    REJECTED,
    STAGED,
    BenchmarkResult,
    RevisionProposal,
    validate_skill_revision_proposal,
)


def issue_codes(receipt):
    return {issue["code"] for issue in receipt["issues"]}


class TestJourneyF25Nominal(unittest.TestCase):
    def test_full_journey_stages_first_then_rejects_second(self):
        trace = run_f25_journey()
        self.assertEqual(trace["stage"], "JOURNEY_COMPLETE")
        self.assertTrue(trace["first_verified"])
        promotion = trace["promotion"]
        self.assertEqual(promotion["status"], STAGED)
        self.assertTrue(promotion["accepted"])
        conflicting = trace["conflicting_promotion"]
        self.assertEqual(conflicting["status"], REJECTED)
        self.assertFalse(conflicting["accepted"])
        self.assertTrue(trace["second_rejected"])

    def test_promotion_gate_rejects_conflicting_second_correction(self):
        trace = run_f25_journey()
        codes = issue_codes(trace["conflicting_promotion"])
        self.assertIn("BASE_REVISION_NOT_PINNED", codes)
        self.assertIn("HELD_OUT_GAIN_NOT_DEMONSTRATED", codes)
        self.assertIn("HELD_OUT_DELTA_BELOW_THRESHOLD", codes)
        self.assertIn("MANDATORY_CASE_REGRESSION", codes)

    def test_no_partial_success_after_conflicting_rejection(self):
        trace = run_f25_journey()
        promotion = trace["promotion"]
        conflicting = trace["conflicting_promotion"]
        # The pin stays exactly on the staged first correction.
        self.assertEqual(
            trace["current_pinned_digest"], promotion["candidate_digest"]
        )
        self.assertEqual(
            trace["staged_revision_digest"], promotion["candidate_digest"]
        )
        self.assertNotEqual(
            trace["current_pinned_digest"], conflicting["candidate_digest"]
        )
        self.assertIsNone(conflicting["staged_revision_digest"])
        self.assertFalse(conflicting["production_mutated"])
        self.assertEqual(conflicting["activation_status"], NOT_EXECUTED)
        self.assertEqual(promotion["activation_status"], NOT_EXECUTED)
        self.assertFalse(promotion["production_mutated"])

    def test_both_steps_traceable_with_real_pair(self):
        trace = run_f25_journey()
        contract = build_contract()
        base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
        # Step 1 evidence: real rubric decisions per frozen case.
        self.assertEqual(set(trace["verification"]), {"case-1", "case-2"})
        for decision in trace["verification"].values():
            self.assertEqual(decision["verdict"], ANSWER)
            self.assertFalse(decision["abstained"])
        # Step 2 evidence: real gate receipt bound to contract, base and eval.
        promotion = trace["promotion"]
        self.assertEqual(promotion["contract_digest"], contract.digest)
        self.assertEqual(promotion["base_digest"], base.digest)
        self.assertEqual(promotion["proposal_id"], "prop-f25-first")
        self.assertEqual(len(promotion["evaluation_digest"]), 64)
        self.assertGreater(
            Decimal(promotion["held_out_delta"]), Decimal("0.1")
        )
        self.assertEqual(
            trace["conflicting_promotion"]["proposal_id"], "prop-f25-second"
        )


class TestJourneyF25Adapter(unittest.TestCase):
    def test_scores_depend_on_the_evaluated_decision(self):
        strong = evaluate_candidate_answer(
            grounded_candidate("a", "s1", 0.9, 0.95)
        )
        weaker = evaluate_candidate_answer(
            grounded_candidate("b", "s2", 0.85, 0.92)
        )
        first = rubric_to_benchmark(strong, "case-1", Decimal("0.55"))
        second = rubric_to_benchmark(weaker, "case-1", Decimal("0.55"))
        self.assertEqual(first.candidate_score, Decimal("0.85500"))
        self.assertEqual(second.candidate_score, Decimal("0.78200"))
        self.assertNotEqual(first.candidate_score, second.candidate_score)

    def test_abstain_scores_zero_and_qualified_is_capped(self):
        strong = evaluate_candidate_answer(
            grounded_candidate("a", "s1", 0.9, 0.95)
        )
        qualified = evaluate_candidate_answer(
            grounded_candidate("b", "s2", 0.6, 0.7)
        )
        self.assertEqual(qualified.verdict, QUALIFIED_ANSWER)
        abstained = evaluate_candidate_answer(DEFAULT_SECOND_CANDIDATES["case-1"])
        self.assertEqual(abstained.verdict, ABSTAIN)
        zero = rubric_to_benchmark(abstained, "case-1", Decimal("0.55"))
        self.assertEqual(zero.candidate_score, Decimal(0))
        half = rubric_to_benchmark(qualified, "case-1", Decimal("0.55"))
        whole = rubric_to_benchmark(strong, "case-1", Decimal("0.55"))
        self.assertLess(half.candidate_score, whole.candidate_score)

    def test_adapter_rejects_non_decision_and_bad_baseline(self):
        with self.assertRaises(TypeError):
            rubric_to_benchmark(None, "case-1", Decimal("0.55"))
        with self.assertRaises(TypeError):
            rubric_to_benchmark("ANSWER", "case-1", Decimal("0.55"))
        with self.assertRaises((TypeError, ValueError)):
            rubric_to_benchmark(
                evaluate_candidate_answer(
                    grounded_candidate("a", "s1", 0.9, 0.95)
                ),
                "case-1",
                "0.55",
            )


class TestJourneyF25Boundary(unittest.TestCase):
    def test_minimum_delta_exactly_met_stages(self):
        candidates = {
            "case-1": grounded_candidate("a", "s1", 0.8, 0.9),
            "case-2": grounded_candidate("b", "s2", 0.85, 0.95),
        }
        baselines = {"case-1": Decimal("0.62"), "case-2": Decimal("0.60")}
        trace = run_f25_journey(first_candidates=candidates,
                                baseline_scores=baselines)
        self.assertEqual(trace["stage"], "JOURNEY_COMPLETE")
        self.assertEqual(trace["promotion"]["status"], STAGED)

    def test_minimum_delta_barely_missed_rejects_before_second(self):
        candidates = {
            "case-1": grounded_candidate("a", "s1", 0.8, 0.9),
            "case-2": grounded_candidate("b", "s2", 0.85, 0.95),
        }
        baselines = {"case-1": Decimal("0.621"), "case-2": Decimal("0.60")}
        trace = run_f25_journey(first_candidates=candidates,
                                baseline_scores=baselines)
        self.assertEqual(trace["stage"], "FIRST_REJECTED")
        self.assertIn(
            "HELD_OUT_DELTA_BELOW_THRESHOLD",
            issue_codes(trace["promotion"]),
        )
        # No staging and no second-correction phase on a rejected first pair.
        self.assertIsNone(trace["staged_revision_digest"])
        self.assertIsNone(trace["conflicting_promotion"])
        self.assertEqual(
            trace["current_pinned_digest"], trace["base_digest"]
        )


class TestJourneyF25Negative(unittest.TestCase):
    def test_conflicting_first_correction_refused_before_gate(self):
        trace = run_f25_journey(first_candidates=DEFAULT_SECOND_CANDIDATES)
        self.assertFalse(trace["first_verified"])
        self.assertEqual(trace["stage"], "VERIFICATION_FAILED")
        self.assertIsNone(trace["promotion"])
        self.assertIsNone(trace["conflicting_promotion"])
        self.assertEqual(trace["current_pinned_digest"], trace["base_digest"])

    def test_conflicting_pair_rejected_by_gate_even_on_pinned_base(self):
        contract = build_contract()
        base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
        decisions = verify_correction(
            DEFAULT_SECOND_CANDIDATES, set(contract.case_splits)
        )
        proposal = build_proposal(
            "prop-conflict-on-base",
            base,
            build_revision("revert to unverified claims", "rev-conflict"),
            decisions,
            BASELINE_SCORES,
        )
        decision = validate_skill_revision_proposal(proposal, contract, base.digest)
        self.assertEqual(decision.status, REJECTED)
        self.assertFalse(decision.accepted)
        self.assertNotIn("BASE_REVISION_NOT_PINNED", decision.error_codes)
        self.assertIn("HELD_OUT_GAIN_NOT_DEMONSTRATED", decision.error_codes)
        self.assertIn("MANDATORY_CASE_REGRESSION", decision.error_codes)
        self.assertIsNone(decision.staged_revision_digest)

    def test_verified_but_stale_proposal_rejected(self):
        trace = run_f25_journey()
        staged = trace["staged_revision_digest"]
        contract = build_contract()
        base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
        decisions = verify_correction(
            DEFAULT_FIRST_CANDIDATES, set(contract.case_splits)
        )
        proposal = build_proposal(
            "prop-stale",
            base,
            build_revision("different skill text v3", "rev-v3"),
            decisions,
            BASELINE_SCORES,
        )
        decision = validate_skill_revision_proposal(proposal, contract, staged)
        self.assertEqual(decision.status, REJECTED)
        self.assertFalse(decision.accepted)
        self.assertIn("BASE_REVISION_NOT_PINNED", decision.error_codes)

    def test_empty_benchmark_results_never_imply_success(self):
        contract = build_contract()
        base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
        proposal = RevisionProposal(
            proposal_id="prop-empty",
            base_revision=base,
            candidate_revision=build_revision("candidate for empty bench", "rev-empty-c"),
            benchmark_results=(),
        )
        decision = validate_skill_revision_proposal(proposal, contract, base.digest)
        self.assertEqual(decision.status, REJECTED)
        self.assertFalse(decision.accepted)
        self.assertIn("MISSING_BENCHMARK_CASE", decision.error_codes)
        self.assertIn("HELD_OUT_EVALUATION_REQUIRED", decision.error_codes)

    def test_unknown_case_with_fake_gain_never_imply_success(self):
        contract = build_contract()
        base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
        proposal = RevisionProposal(
            proposal_id="prop-unknown",
            base_revision=base,
            candidate_revision=build_revision("candidate for unknown case", "rev-unknown-c"),
            benchmark_results=(
                BenchmarkResult("case-99", Decimal("0.1"), Decimal("0.9")),
            ),
        )
        decision = validate_skill_revision_proposal(proposal, contract, base.digest)
        self.assertEqual(decision.status, REJECTED)
        self.assertFalse(decision.accepted)
        self.assertIn("UNKNOWN_BENCHMARK_CASE", decision.error_codes)
        self.assertIn("MISSING_BENCHMARK_CASE", decision.error_codes)

    def test_malformed_pinned_digest_never_imply_success(self):
        trace = run_f25_journey()
        contract = build_contract()
        base = build_revision(BASE_SKILL_TEXT, BASE_REV_ID)
        decisions = verify_correction(
            DEFAULT_FIRST_CANDIDATES, set(contract.case_splits)
        )
        proposal = build_proposal(
            "prop-malformed-pin",
            base,
            build_revision("any candidate text", SECOND_REV_ID + "-m"),
            decisions,
            BASELINE_SCORES,
        )
        decision = validate_skill_revision_proposal(proposal, contract, "")
        self.assertEqual(decision.status, REJECTED)
        self.assertFalse(decision.accepted)
        self.assertIn("INVALID_CURRENT_DIGEST", decision.error_codes)
        self.assertIsNone(decision.staged_revision_digest)

    def test_empty_or_incomplete_candidate_map_rejected(self):
        case_ids = {"case-1", "case-2"}
        with self.assertRaises(ValueError):
            verify_correction({}, case_ids)
        with self.assertRaises(ValueError):
            verify_correction({"case-1": DEFAULT_FIRST_CANDIDATES["case-1"]}, case_ids)
        with self.assertRaises(TypeError):
            verify_correction([DEFAULT_FIRST_CANDIDATES["case-1"]], case_ids)
        with self.assertRaises(ValueError):
            run_f25_journey(first_candidates={})
        with self.assertRaises(ValueError):
            run_f25_journey(baseline_scores={"case-1": Decimal("0.5")})

    def test_malformed_candidate_never_imply_success(self):
        with self.assertRaises((TypeError, ValueError)):
            CandidateAnswer(text="", confidence=0.5, evidence_coverage=0.5)
        with self.assertRaises(TypeError):
            evaluate_candidate_answer("not a candidate")
        with self.assertRaises(ValueError):
            grounded_candidate("ok", "s", 1.5, 0.5)


if __name__ == "__main__":
    unittest.main()
