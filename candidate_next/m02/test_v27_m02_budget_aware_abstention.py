"""Synthetic V27 tests for budget-aware abstention and correction integration."""

from __future__ import annotations

import copy
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
_REPO_ROOT = _HERE.parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m01.v27_context_budget_frontier import (  # noqa: E402
    STATUS_ADMISSIBLE,
    STATUS_NO_ADMISSIBLE_POINT,
    evaluate_frontier,
)
from candidate_next.m02.v27_adaptive_abstention_rubric import (  # noqa: E402
    ABSTAIN,
    ANSWER,
    CURRENT,
    QUALIFIED_ANSWER,
    CandidateAnswer,
    EvidenceItem,
    RubricThresholds,
)
from candidate_next.m02.v27_m02_budget_aware_abstention import (  # noqa: E402
    BudgetFrontierError,
    ERROR_FRONTIER_DIGEST_MISMATCH,
    ERROR_INVALID_FRONTIER,
    GATE_ORDER,
    OUTCOME_ABSTAINED,
    OUTCOME_ACCEPTED,
    OUTCOME_BUDGET_LIMITED,
    OUTCOME_CORRECTED,
    OUTCOME_VERIFIER_BLOCKED,
    REASON_BUDGET_CONTEXT_INSUFFICIENT,
    REASON_BUDGET_FRONTIER_EXHAUSTED,
    REASON_RUBRIC_ABSTAINED,
    REASON_RUBRIC_ANSWERED,
    REASON_RUBRIC_QUALIFIED_ANSWER,
    REASON_VERIFIER_DISAGREEMENT,
    REASON_VERIFIER_NOT_SUPPLIED,
    REASON_VERIFIER_VERIFIED,
    SCHEMA,
    canonical_json,
    decision_digest,
    evaluate_budget_aware_decision,
    finalize_budget_aware_decision,
    inspect_frontier_state,
)

DIGEST_1 = "a" * 64
DIGEST_2 = "b" * 64


def good_candidate(**changes):
    params = {
        "text": "The measured answer is 42.",
        "confidence": 0.92,
        "evidence_coverage": 0.95,
        "evidence": (
            EvidenceItem("doc-1", status=CURRENT, critical=True, supports_answer=True),
        ),
    }
    params.update(changes)
    return CandidateAnswer(**params)


def qualified_candidate():
    return good_candidate(confidence=0.65, evidence_coverage=0.75)


def low_confidence_candidate():
    return good_candidate(confidence=0.20, evidence_coverage=0.95)


def admissible_frontier():
    return evaluate_frontier(
        [
            {
                "config_id": "ctx-4k",
                "context_tokens": 4096,
                "quality_score": 0.80,
                "peak_ram_mib": 1200.0,
                "latency_ms": 50.0,
            },
            {
                "config_id": "ctx-8k",
                "context_tokens": 8192,
                "quality_score": 0.95,
                "peak_ram_mib": 2400.0,
                "latency_ms": 80.0,
            },
        ]
    )


def exhausted_frontier():
    return evaluate_frontier(
        [
            {
                "config_id": "ctx-bad",
                "context_tokens": 4096,
                "quality_score": 0.9,
                "peak_ram_mib": 999999.0,
                "latency_ms": 50.0,
            }
        ]
    )


def verified_record_and_registry():
    record = {
        "record": "rec-1",
        "writer_family": "writer-a",
        "claims": [{"id": "claim-1", "factual": True}],
        "citations": [
            {
                "id": "cit-1",
                "claim": "claim-1",
                "source": "source-1",
                "revision": "rev-1",
                "kind": "QUOTE",
                "reviewer_family": "reviewer-b",
                "digest": DIGEST_1,
            }
        ],
    }
    registry = {
        "sources": [
            {
                "source": "source-1",
                "current_revision": "rev-1",
                "revisions": {"rev-1": DIGEST_1},
            }
        ]
    }
    return record, registry


def rejected_record_and_registry():
    record, registry = verified_record_and_registry()
    record["citations"][0]["digest"] = DIGEST_2
    return record, registry


class InspectFrontierStateTests(unittest.TestCase):
    def test_admissible_frontier_selects_ranked_point(self):
        frontier = admissible_frontier()
        state = inspect_frontier_state(frontier)
        self.assertEqual(state["schema"], frontier["schema"])
        self.assertEqual(state["status"], STATUS_ADMISSIBLE)
        self.assertFalse(state["exhausted"])
        self.assertIsNone(state["reason"])
        self.assertEqual(state["frontier_sha256"], frontier["frontier_sha256"])
        self.assertEqual(state["frontier_count"], 2)
        self.assertEqual(state["admissible_count"], 2)
        self.assertEqual(state["disqualified_count"], 0)
        self.assertEqual(state["selected"]["rank"], 1)
        self.assertEqual(state["selected"]["config_id"], "ctx-8k")
        self.assertEqual(state["selected"]["context_tokens"], 8192)

    def test_required_context_tokens_filters_eligible_points(self):
        frontier = admissible_frontier()
        state = inspect_frontier_state(frontier, required_context_tokens=7000)
        self.assertFalse(state["exhausted"])
        self.assertEqual(state["selected"]["config_id"], "ctx-8k")
        self.assertEqual(state["required_context_tokens"], 7000)

        all_ok = inspect_frontier_state(frontier, required_context_tokens=4096)
        self.assertFalse(all_ok["exhausted"])
        self.assertEqual(all_ok["selected"]["config_id"], "ctx-8k")

        none_big_enough = inspect_frontier_state(
            frontier, required_context_tokens=16384
        )
        self.assertTrue(none_big_enough["exhausted"])
        self.assertEqual(
            none_big_enough["reason"], REASON_BUDGET_CONTEXT_INSUFFICIENT
        )
        self.assertIsNone(none_big_enough["selected"])

    def test_no_admissible_point_marks_frontier_exhausted(self):
        frontier = exhausted_frontier()
        self.assertEqual(frontier["status"], STATUS_NO_ADMISSIBLE_POINT)
        state = inspect_frontier_state(frontier)
        self.assertTrue(state["exhausted"])
        self.assertEqual(state["reason"], REASON_BUDGET_FRONTIER_EXHAUSTED)
        self.assertIsNone(state["selected"])
        self.assertEqual(state["frontier_count"], 0)
        self.assertEqual(state["admissible_count"], 0)

    def test_required_context_tokens_validation(self):
        frontier = admissible_frontier()
        for bad in (0, -1, True, 1.5, "4096"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    inspect_frontier_state(frontier, required_context_tokens=bad)

    def test_missing_keys_and_bad_shape_refused(self):
        frontier = admissible_frontier()
        for key in ("schema", "status", "ceilings", "counts", "evaluated", "frontier", "frontier_sha256"):
            broken = copy.deepcopy(frontier)
            del broken[key]
            with self.subTest(key=key):
                with self.assertRaises(BudgetFrontierError) as ctx:
                    inspect_frontier_state(broken)
                self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

        for bad in (None, [], "frontier", 3):
            with self.subTest(bad=bad):
                with self.assertRaises(BudgetFrontierError) as ctx:
                    inspect_frontier_state(bad)
                self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

    def test_schema_status_and_counts_refused(self):
        frontier = admissible_frontier()

        wrong_schema = copy.deepcopy(frontier)
        wrong_schema["schema"] = "jarvis.m01.other/1"
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(wrong_schema)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

        unknown_status = copy.deepcopy(frontier)
        unknown_status["status"] = "UNKNOWN"
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(unknown_status)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

        bad_counts = copy.deepcopy(frontier)
        bad_counts["counts"]["evaluated"] = 99
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(bad_counts)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

        missing_counts_key = copy.deepcopy(frontier)
        del missing_counts_key["counts"]["frontier"]
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(missing_counts_key)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

    def test_tampered_frontier_digest_refused(self):
        frontier = admissible_frontier()
        tampered = copy.deepcopy(frontier)
        tampered["frontier"][0]["quality_score"] = 0.99
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(tampered)
        self.assertEqual(ctx.exception.reason, ERROR_FRONTIER_DIGEST_MISMATCH)

        bad_hex = copy.deepcopy(frontier)
        bad_hex["frontier_sha256"] = "not-a-digest"
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(bad_hex)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

    def test_malformed_frontier_entry_refused(self):
        frontier = admissible_frontier()
        bad_entry = copy.deepcopy(frontier)
        bad_entry["frontier"][0]["rank"] = 0
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(bad_entry)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)

        extra_key = copy.deepcopy(frontier)
        extra_key["frontier"][0]["unexpected"] = 1
        with self.assertRaises(BudgetFrontierError) as ctx:
            inspect_frontier_state(extra_key)
        self.assertEqual(ctx.exception.reason, ERROR_INVALID_FRONTIER)


class FinalizeDecisionNominalTests(unittest.TestCase):
    def test_accepted_outcome(self):
        decision = finalize_budget_aware_decision(
            good_candidate(), admissible_frontier()
        )
        self.assertEqual(decision["schema"], SCHEMA)
        self.assertEqual(decision["outcome"], OUTCOME_ACCEPTED)
        self.assertEqual(decision["verdict"], ANSWER)
        self.assertTrue(decision["accepted"])
        self.assertFalse(decision["blocked"])
        self.assertFalse(decision["correction_applied"])
        self.assertFalse(decision["authority_granted"])
        self.assertEqual(decision["gate_order"], list(GATE_ORDER))
        self.assertIn(REASON_RUBRIC_ANSWERED, decision["reasons"])
        self.assertIn(REASON_VERIFIER_NOT_SUPPLIED, decision["reasons"])
        self.assertIsNone(decision["verification"]["verified"])
        self.assertEqual(decision["verification"]["status"], "NOT_SUPPLIED")
        self.assertFalse(decision["budget_frontier"]["exhausted"])
        self.assertEqual(
            decision["budget_frontier"]["frontier_sha256"],
            admissible_frontier()["frontier_sha256"],
        )
        self.assertEqual(decision["rubric"]["verdict"], ANSWER)

    def test_qualified_answer_accepted(self):
        decision = finalize_budget_aware_decision(
            qualified_candidate(), admissible_frontier()
        )
        self.assertEqual(decision["outcome"], OUTCOME_ACCEPTED)
        self.assertEqual(decision["verdict"], QUALIFIED_ANSWER)
        self.assertTrue(decision["accepted"])
        self.assertIn(REASON_RUBRIC_QUALIFIED_ANSWER, decision["reasons"])

    def test_corrected_outcome_with_verified_verifier(self):
        record, registry = verified_record_and_registry()
        decision = finalize_budget_aware_decision(
            good_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_CORRECTED)
        self.assertTrue(decision["accepted"])
        self.assertTrue(decision["correction_applied"])
        self.assertIn(REASON_VERIFIER_VERIFIED, decision["reasons"])
        self.assertEqual(decision["verification"]["status"], "RECORD_VERIFIED")
        self.assertTrue(decision["verification"]["verified"])
        self.assertEqual(decision["verification"]["defect_codes"], [])

    def test_abstained_outcome_low_confidence(self):
        decision = finalize_budget_aware_decision(
            low_confidence_candidate(), admissible_frontier()
        )
        self.assertEqual(decision["outcome"], OUTCOME_ABSTAINED)
        self.assertEqual(decision["verdict"], ABSTAIN)
        self.assertFalse(decision["accepted"])
        self.assertTrue(decision["blocked"])
        self.assertFalse(decision["correction_applied"])
        self.assertIn(REASON_RUBRIC_ABSTAINED, decision["reasons"])
        self.assertIn("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD", decision["reasons"])

    def test_abstained_not_bypassed_by_verified_correction(self):
        record, registry = verified_record_and_registry()
        decision = finalize_budget_aware_decision(
            low_confidence_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_ABSTAINED)
        self.assertEqual(decision["verdict"], ABSTAIN)
        self.assertFalse(decision["accepted"])
        self.assertFalse(decision["correction_applied"])
        self.assertIn(REASON_RUBRIC_ABSTAINED, decision["reasons"])
        self.assertIn(REASON_VERIFIER_VERIFIED, decision["reasons"])

    def test_abstained_when_confidence_exceeds_coverage(self):
        candidate = good_candidate(confidence=0.95, evidence_coverage=0.60)
        decision = finalize_budget_aware_decision(
            candidate, admissible_frontier()
        )
        self.assertEqual(decision["outcome"], OUTCOME_ABSTAINED)
        self.assertFalse(decision["accepted"])
        self.assertIn(
            "CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT", decision["reasons"]
        )

    def test_budget_limited_when_frontier_exhausted(self):
        decision = finalize_budget_aware_decision(
            good_candidate(), exhausted_frontier()
        )
        self.assertEqual(decision["outcome"], OUTCOME_BUDGET_LIMITED)
        self.assertEqual(decision["verdict"], ABSTAIN)
        self.assertFalse(decision["accepted"])
        self.assertTrue(decision["blocked"])
        self.assertFalse(decision["correction_applied"])
        self.assertIn(REASON_BUDGET_FRONTIER_EXHAUSTED, decision["reasons"])
        self.assertIn(REASON_RUBRIC_ANSWERED, decision["reasons"])
        self.assertTrue(decision["budget_frontier"]["exhausted"])

    def test_budget_limited_not_bypassed_by_verified_correction(self):
        record, registry = verified_record_and_registry()
        decision = finalize_budget_aware_decision(
            good_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
            required_context_tokens=32768,
        )
        self.assertEqual(decision["outcome"], OUTCOME_BUDGET_LIMITED)
        self.assertFalse(decision["accepted"])
        self.assertFalse(decision["correction_applied"])
        self.assertIn(REASON_BUDGET_CONTEXT_INSUFFICIENT, decision["reasons"])
        self.assertIn(REASON_VERIFIER_VERIFIED, decision["reasons"])
        self.assertIsNone(decision["budget_frontier"]["selected"])

    def test_budget_limited_precedes_rubric_abstention_with_trace(self):
        decision = finalize_budget_aware_decision(
            low_confidence_candidate(),
            exhausted_frontier(),
        )
        self.assertEqual(decision["outcome"], OUTCOME_BUDGET_LIMITED)
        self.assertFalse(decision["accepted"])
        self.assertIn(REASON_BUDGET_FRONTIER_EXHAUSTED, decision["reasons"])
        self.assertIn(REASON_RUBRIC_ABSTAINED, decision["reasons"])

    def test_required_context_tokens_selects_point_and_accepts(self):
        decision = finalize_budget_aware_decision(
            good_candidate(),
            admissible_frontier(),
            required_context_tokens=6000,
        )
        self.assertEqual(decision["outcome"], OUTCOME_ACCEPTED)
        self.assertEqual(
            decision["budget_frontier"]["selected"]["config_id"], "ctx-8k"
        )

    def test_alias_matches_finalize(self):
        self.assertIs(evaluate_budget_aware_decision, finalize_budget_aware_decision)

    def test_decision_is_deterministic_and_digest_bound(self):
        first = finalize_budget_aware_decision(
            good_candidate(), admissible_frontier()
        )
        second = finalize_budget_aware_decision(
            good_candidate(), admissible_frontier()
        )
        self.assertEqual(first, second)
        body = dict(first)
        digest = body.pop("decision_sha256")
        second_body = dict(second)
        second_body.pop("decision_sha256")
        self.assertEqual(digest, decision_digest(body))
        self.assertEqual(canonical_json(body), canonical_json(second_body))
        tampered = copy.deepcopy(body)
        tampered["outcome"] = OUTCOME_CORRECTED
        self.assertNotEqual(digest, decision_digest(tampered))


class FinalizeDecisionVerifierBlockingTests(unittest.TestCase):
    def test_verifier_disagreement_blocks_acceptance(self):
        record, registry = rejected_record_and_registry()
        decision = finalize_budget_aware_decision(
            good_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_VERIFIER_BLOCKED)
        self.assertEqual(decision["verdict"], ABSTAIN)
        self.assertFalse(decision["accepted"])
        self.assertTrue(decision["blocked"])
        self.assertFalse(decision["correction_applied"])
        self.assertIn(REASON_VERIFIER_DISAGREEMENT, decision["reasons"])
        self.assertIn("DIGEST_MISMATCH", decision["verification"]["defect_codes"])
        self.assertEqual(decision["verification"]["status"], "RECORD_REJECTED")
        self.assertFalse(decision["verification"]["verified"])

    def test_verifier_circular_self_review_blocks(self):
        record, registry = verified_record_and_registry()
        record["citations"][0]["reviewer_family"] = record["writer_family"]
        decision = finalize_budget_aware_decision(
            good_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_VERIFIER_BLOCKED)
        self.assertFalse(decision["accepted"])
        self.assertIn(
            "CIRCULAR_SELF_REVIEW", decision["verification"]["defect_codes"]
        )

    def test_verifier_invalid_record_blocks_with_reason(self):
        record = {"record": "rec-1"}
        registry = {"sources": []}
        decision = finalize_budget_aware_decision(
            good_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_VERIFIER_BLOCKED)
        self.assertFalse(decision["accepted"])
        self.assertEqual(decision["verification"]["status"], "RECORD_REJECTED")
        self.assertEqual(decision["verification"]["defect_codes"], ["INVALID_RECORD"])
        self.assertEqual(
            decision["verification"]["invalid_reason"], "MALFORMED_ENVELOPE"
        )
        self.assertIn("MALFORMED_ENVELOPE", decision["reasons"])

    def test_verifier_blocked_does_not_silently_pass_when_rubric_answers(self):
        record, registry = rejected_record_and_registry()
        decision = finalize_budget_aware_decision(
            qualified_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_VERIFIER_BLOCKED)
        self.assertFalse(decision["accepted"])
        self.assertNotIn(OUTCOME_CORRECTED, decision["outcome"])
        self.assertNotIn(OUTCOME_ACCEPTED, decision["outcome"])

    def test_record_and_registry_must_be_supplied_together(self):
        record, registry = verified_record_and_registry()
        with self.assertRaises(ValueError):
            finalize_budget_aware_decision(
                good_candidate(),
                admissible_frontier(),
                correction_record=record,
            )
        with self.assertRaises(ValueError):
            finalize_budget_aware_decision(
                good_candidate(),
                admissible_frontier(),
                correction_registry=registry,
            )

    def test_rubric_abstention_precedes_verifier_block_with_both_traced(self):
        record, registry = rejected_record_and_registry()
        decision = finalize_budget_aware_decision(
            low_confidence_candidate(),
            admissible_frontier(),
            correction_record=record,
            correction_registry=registry,
        )
        self.assertEqual(decision["outcome"], OUTCOME_ABSTAINED)
        self.assertFalse(decision["accepted"])
        self.assertIn(REASON_RUBRIC_ABSTAINED, decision["reasons"])
        self.assertIn(REASON_VERIFIER_DISAGREEMENT, decision["reasons"])


class FinalizeDecisionAdmissionTests(unittest.TestCase):
    def test_candidate_and_thresholds_types_enforced(self):
        with self.assertRaises(TypeError):
            finalize_budget_aware_decision(object(), admissible_frontier())
        with self.assertRaises(TypeError):
            finalize_budget_aware_decision(
                good_candidate(), admissible_frontier(), thresholds=object()
            )

    def test_custom_thresholds_are_applied(self):
        strict = RubricThresholds(
            answer_confidence=0.99,
            qualified_confidence=0.95,
            answer_coverage=0.99,
            qualified_coverage=0.95,
        )
        decision = finalize_budget_aware_decision(
            good_candidate(), admissible_frontier(), thresholds=strict
        )
        self.assertEqual(decision["outcome"], OUTCOME_ABSTAINED)
        self.assertFalse(decision["accepted"])

    def test_invalid_frontier_refused_before_decision(self):
        with self.assertRaises(BudgetFrontierError):
            finalize_budget_aware_decision(good_candidate(), {"schema": "bad"})


if __name__ == "__main__":
    unittest.main()
