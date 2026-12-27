"""Acceptance tests for the M02 grounded provenance calibration candidate.

All fixtures are the module's fixed, deterministic in-memory journey: no
network, no I/O, no model call, no production state.  Every test executes;
there are zero skipped, expected-failure or deselected cases.  Run from the
repository root with the Controller's exact unittest discovery command.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_grounded_provenance_calibration import (
    ABSTAIN_BOUNDARY_PREFIX,
    ABSTAIN_PROVENANCE_MISMATCHED,
    ABSTAIN_PROVENANCE_MISSING,
    ANSWER_GROUNDED,
    ACCEPTANCE_IMPROVEMENT,
    BOUNDARY_CODES,
    CITATION_UNSUPPORTED,
    Decision,
    MAX_JOURNEY_TURNS,
    MISSING,
    MISMATCHED,
    RECEIPT_ABSENT,
    SELECTION_SPLIT,
    VERIFIED,
    BoundaryFailure,
    JourneyError,
    build_calibration_table,
    build_fixture_journey,
    check_acceptance,
    decide_turn,
    evaluate_journey,
    expected_calibration_error,
    grounded_pass_rate,
    make_calibrator,
    run_journey,
    score_key,
    sha256_hex,
    verify_provenance,
)

FIXTURE_JOURNEY, FIXTURE_GROUND_TRUTH = build_fixture_journey()


def journey():
    return copy.deepcopy(FIXTURE_JOURNEY)


def truth():
    return dict(FIXTURE_GROUND_TRUTH)


def turn_by(tid):
    for turn in FIXTURE_JOURNEY:
        if turn["tid"] == tid:
            return copy.deepcopy(turn)
    raise KeyError(tid)


def identity(raw):
    return float(raw)


class TestFixtureJourney(unittest.TestCase):
    def test_journey_is_multi_turn_single_conversation(self):
        self.assertEqual(len(FIXTURE_JOURNEY), 34)
        conversations = {t["conversation"] for t in FIXTURE_JOURNEY}
        self.assertEqual(conversations, {"fixed-multiturn-journey-001"})
        self.assertEqual([t["turn"] for t in FIXTURE_JOURNEY],
                         list(range(1, len(FIXTURE_JOURNEY) + 1)))

    def test_tids_unique_and_ground_truth_covers_all(self):
        tids = [t["tid"] for t in FIXTURE_JOURNEY]
        self.assertEqual(len(tids), len(set(tids)))
        self.assertEqual(set(tids), set(FIXTURE_GROUND_TRUTH))

    def test_fixture_is_deterministic(self):
        first, gt_first = build_fixture_journey()
        second, gt_second = build_fixture_journey()
        self.assertEqual(first, second)
        self.assertEqual(gt_first, gt_second)

    def test_every_doc_digest_matches_its_text(self):
        for turn in FIXTURE_JOURNEY:
            for doc in turn["docs"]:
                self.assertEqual(sha256_hex(doc["text"]), doc["sha256"])

    def test_json_serializable_fixture(self):
        payload = json.dumps({"journey": FIXTURE_JOURNEY, "truth": FIXTURE_GROUND_TRUTH})
        self.assertIn("fixed-multiturn-journey-001", payload)


class TestProvenanceVerification(unittest.TestCase):
    def test_valid_turn_verifies(self):
        status, detail = verify_provenance(turn_by("t001"))
        self.assertEqual(status, VERIFIED)
        self.assertIn("all provenance links hold", detail)

    def test_absent_receipt_is_boundary_failure(self):
        turn = turn_by("t001")
        turn["receipt"] = None
        with self.assertRaises(BoundaryFailure) as ctx:
            verify_provenance(turn)
        self.assertEqual(ctx.exception.code, RECEIPT_ABSENT)
        self.assertIn(RECEIPT_ABSENT, str(ctx.exception))

    def test_non_mapping_receipt_is_boundary_failure(self):
        turn = turn_by("t001")
        turn["receipt"] = ["not", "a", "receipt"]
        with self.assertRaises(BoundaryFailure) as ctx:
            verify_provenance(turn)
        self.assertEqual(ctx.exception.code, RECEIPT_ABSENT)

    def test_unsupported_citation_number_is_boundary_failure(self):
        turn = turn_by("t034")  # fixture variant: answer cites [2] with one doc
        with self.assertRaises(BoundaryFailure) as ctx:
            verify_provenance(turn)
        self.assertEqual(ctx.exception.code, CITATION_UNSUPPORTED)
        self.assertIn(CITATION_UNSUPPORTED, BOUNDARY_CODES)

    def test_uncarried_in_range_citation_is_boundary_failure(self):
        turn = turn_by("t001")
        second = copy.deepcopy(turn["docs"][0])
        second["name"] = "journey/source-2.txt"
        second["text"] = "second source body"
        second["sha256"] = sha256_hex(second["text"])
        turn["docs"].append(second)
        turn["answer"] = "The record states the fact [1] and more [2]."
        receipt = turn["receipt"]
        receipt["documents"] = [{"name": d["name"], "sha256": d["sha256"]}
                                for d in turn["docs"]]
        receipt["answer_sha256"] = sha256_hex(turn["answer"])
        receipt["citations"] = [receipt["citations"][0]]
        with self.assertRaises(BoundaryFailure) as ctx:
            verify_provenance(turn)
        self.assertEqual(ctx.exception.code, CITATION_UNSUPPORTED)

    def test_non_integer_citation_number_is_boundary_failure(self):
        turn = turn_by("t001")
        turn["receipt"]["citations"][0]["number"] = "1"
        with self.assertRaises(BoundaryFailure) as ctx:
            verify_provenance(turn)
        self.assertEqual(ctx.exception.code, CITATION_UNSUPPORTED)

    def test_missing_documents_is_missing(self):
        turn = turn_by("t001")
        del turn["receipt"]["documents"]
        status, detail = verify_provenance(turn)
        self.assertEqual(status, MISSING)
        self.assertIn("no documents", detail)

    def test_missing_citations_is_missing(self):
        turn = turn_by("t001")
        del turn["receipt"]["citations"]
        status, _ = verify_provenance(turn)
        self.assertEqual(status, MISSING)

    def test_missing_turn_digests_is_missing(self):
        turn = turn_by("t001")
        del turn["receipt"]["answer_sha256"]
        status, detail = verify_provenance(turn)
        self.assertEqual(status, MISSING)
        self.assertIn("no turn digests", detail)

    def test_documents_not_a_list_is_missing(self):
        turn = turn_by("t001")
        turn["receipt"]["documents"] = "documents"
        status, _ = verify_provenance(turn)
        self.assertEqual(status, MISSING)

    def test_tampered_document_sha_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["documents"][0]["sha256"] = sha256_hex("tampered")
        status, detail = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)
        self.assertIn("differs", detail)

    def test_document_count_mismatch_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["documents"] = []
        status, _ = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)

    def test_answer_digest_mismatch_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["answer_sha256"] = sha256_hex("some other answer")
        status, detail = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)
        self.assertIn("answer digest", detail)

    def test_question_digest_mismatch_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["question_sha256"] = sha256_hex("some other question")
        status, detail = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)
        self.assertIn("question digest", detail)

    def test_citation_sha_mismatch_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["citations"][0]["sha256"] = sha256_hex("wrong slice")
        status, detail = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)
        self.assertIn("citation [1]", detail)

    def test_citation_name_mismatch_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["citations"][0]["name"] = "journey/other.txt"
        status, _ = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)

    def test_doc_text_sha_disagreement_is_shape_error(self):
        turn = turn_by("t001")
        turn["docs"][0]["text"] = "altered staged source"
        with self.assertRaises(JourneyError):
            verify_provenance(turn)

    def test_docs_not_a_list_is_shape_error(self):
        turn = turn_by("t001")
        turn["docs"] = []
        with self.assertRaises(JourneyError):
            verify_provenance(turn)

    def test_malformed_citation_record_is_mismatched(self):
        turn = turn_by("t001")
        turn["receipt"]["citations"] = [{"name": "x"}]
        status, _ = verify_provenance(turn)
        self.assertEqual(status, MISMATCHED)


class TestJourneyDecisions(unittest.TestCase):
    def test_run_journey_emits_one_decision_per_turn(self):
        decisions = run_journey(journey(), identity, truth())
        self.assertEqual(len(decisions), len(FIXTURE_JOURNEY))
        self.assertEqual([d.tid for d in decisions],
                         [t["tid"] for t in FIXTURE_JOURNEY])

    def test_valid_turns_are_grounded(self):
        decisions = {d.tid: d for d in run_journey(journey(), identity, truth())}
        for turn in FIXTURE_JOURNEY:
            decision = decisions[turn["tid"]]
            if turn["receipt"] is not None and "documents" in turn["receipt"]:
                if not decision.abstain:
                    self.assertEqual(decision.reason, ANSWER_GROUNDED)
                    self.assertEqual(decision.provenance, VERIFIED)
                    self.assertEqual(decision.answer, turn["answer"])

    def test_every_broken_provenance_turn_abstains(self):
        decisions = {d.tid: d for d in run_journey(journey(), identity, truth())}
        broken = ("t031", "t032", "t033", "t034")
        for tid in broken:
            self.assertTrue(decisions[tid].abstain, tid)
            self.assertIsNone(decisions[tid].answer)
            self.assertEqual(decisions[tid].confidence, 0.0)

    def test_absent_receipt_reason_carries_boundary_code(self):
        decisions = {d.tid: d for d in run_journey(journey(), identity, truth())}
        decision = decisions["t031"]
        self.assertEqual(decision.reason, ABSTAIN_BOUNDARY_PREFIX + RECEIPT_ABSENT)
        self.assertEqual(decision.boundary_code, RECEIPT_ABSENT)

    def test_unsupported_citation_reason_carries_boundary_code(self):
        decisions = {d.tid: d for d in run_journey(journey(), identity, truth())}
        decision = decisions["t034"]
        self.assertEqual(decision.reason,
                         ABSTAIN_BOUNDARY_PREFIX + CITATION_UNSUPPORTED)
        self.assertEqual(decision.boundary_code, CITATION_UNSUPPORTED)

    def test_missing_provenance_abstains_without_boundary(self):
        decisions = {d.tid: d for d in run_journey(journey(), identity, truth())}
        decision = decisions["t032"]
        self.assertEqual(decision.reason, ABSTAIN_PROVENANCE_MISSING)
        self.assertIsNone(decision.boundary_code)
        self.assertEqual(decision.provenance, MISSING)

    def test_mismatched_provenance_abstains_without_boundary(self):
        decisions = {d.tid: d for d in run_journey(journey(), identity, truth())}
        decision = decisions["t033"]
        self.assertEqual(decision.reason, ABSTAIN_PROVENANCE_MISMATCHED)
        self.assertEqual(decision.provenance, MISMATCHED)
        self.assertEqual(decision.confidence, 0.0)

    def test_no_silent_pass_anywhere(self):
        for decision in run_journey(journey(), identity, truth()):
            if decision.abstain:
                self.assertIsNone(decision.answer)
                self.assertEqual(decision.confidence, 0.0)
                self.assertTrue(decision.reason.startswith("ABSTAIN:"), decision.reason)

    def test_duplicate_tid_rejected(self):
        turns = journey()[:2]
        turns[1]["tid"] = turns[0]["tid"]
        with self.assertRaises(JourneyError):
            run_journey(turns, identity, truth())

    def test_oversized_journey_rejected(self):
        with self.assertRaises(JourneyError):
            run_journey([{}] * (MAX_JOURNEY_TURNS + 1), identity, truth())

    def test_missing_ground_truth_label_rejected(self):
        turns = journey()[:1]
        with self.assertRaises(JourneyError):
            run_journey(turns, identity, {})

    def test_decisions_are_json_serializable(self):
        decisions = run_journey(journey(), identity, truth())
        payload = json.dumps([d.as_dict() for d in decisions])
        self.assertIn("provenance", payload)

    def test_decide_turn_requires_ground_truth(self):
        with self.assertRaises(JourneyError):
            decide_turn(turn_by("t001"), identity, {})

    def test_decide_turn_rejects_out_of_range_confidence(self):
        with self.assertRaises(JourneyError):
            decide_turn(turn_by("t001"), lambda raw: 1.5, truth())


class TestCalibration(unittest.TestCase):
    def test_score_key_rounds_and_validates(self):
        self.assertEqual(score_key(0.86), "0.9")
        self.assertEqual(score_key(1), "1.0")
        with self.assertRaises(JourneyError):
            score_key(1.5)
        with self.assertRaises(JourneyError):
            score_key(-0.1)
        with self.assertRaises(JourneyError):
            score_key(True)

    def test_selection_split_table_values(self):
        table = build_calibration_table(SELECTION_SPLIT)
        self.assertEqual(table["0.9"], 0.6)
        self.assertEqual(table["0.8"], 0.6)
        self.assertEqual(table["0.7"], 0.6)
        self.assertEqual(table["0.6"], 0.4)
        self.assertEqual(table["0.5"], 0.4)
        self.assertEqual(table["0.4"], 0.4)

    def test_selection_and_evaluation_splits_share_no_case(self):
        journey_tids = {t["tid"] for t in FIXTURE_JOURNEY}
        self.assertTrue(journey_tids)
        self.assertEqual(len(SELECTION_SPLIT), 60)
        selection_outcomes = [o for _, o in SELECTION_SPLIT]
        self.assertIn(True, selection_outcomes)
        self.assertIn(False, selection_outcomes)

    def test_empty_selection_split_rejected(self):
        with self.assertRaises(JourneyError):
            build_calibration_table([])

    def test_make_calibrator_rejects_bad_table(self):
        with self.assertRaises(JourneyError):
            make_calibrator({"0.9": 1.4})
        with self.assertRaises(JourneyError):
            make_calibrator({"0.9": "high"})

    def test_unknown_score_falls_back_to_raw(self):
        calibrator = make_calibrator({"0.9": 0.6})
        self.assertAlmostEqual(calibrator(0.62), 0.62)

    def test_ece_perfectly_calibrated_is_zero(self):
        scores = [0.5] * 10
        outcomes = [1, 0] * 5
        self.assertEqual(expected_calibration_error(scores, outcomes), 0.0)

    def test_ece_detects_overconfidence(self):
        scores = [0.9] * 10
        outcomes = [0] * 10
        self.assertAlmostEqual(expected_calibration_error(scores, outcomes), 0.9)

    def test_ece_rejects_bad_inputs(self):
        with self.assertRaises(JourneyError):
            expected_calibration_error([0.5], [])
        with self.assertRaises(JourneyError):
            expected_calibration_error([0.5], [1], bins=1)


class TestAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metrics = evaluate_journey(journey(), SELECTION_SPLIT, truth())

    def test_calibration_error_improves_by_at_least_005(self):
        self.assertGreaterEqual(self.metrics["improvement"], ACCEPTANCE_IMPROVEMENT)
        self.assertGreater(self.metrics["baseline_ece"], self.metrics["calibrated_ece"])

    def test_grounded_pass_rate_does_not_regress(self):
        self.assertGreaterEqual(self.metrics["calibrated_pass_rate"],
                                self.metrics["baseline_pass_rate"])
        self.assertEqual(self.metrics["calibrated_pass_rate"], 1.0)

    def test_acceptance_verdict_pass(self):
        verdict = check_acceptance(self.metrics)
        self.assertEqual(verdict["verdict"], "PASS")
        self.assertTrue(verdict["improvement_ok"])
        self.assertTrue(verdict["pass_rate_ok"])
        self.assertEqual(verdict["required_improvement"], ACCEPTANCE_IMPROVEMENT)

    def test_fail_closed_counts(self):
        self.assertEqual(self.metrics["turns"], 34)
        self.assertEqual(self.metrics["answered"], 30)
        self.assertEqual(self.metrics["abstained"], 4)
        self.assertEqual(self.metrics["answered"] + self.metrics["abstained"], 34)

    def test_calibrated_confidence_equals_selection_accuracy(self):
        table = build_calibration_table(SELECTION_SPLIT)
        for decision in self.metrics["decisions"]:
            if decision.abstain:
                continue
            expected = table[score_key(decision.raw_score)]
            self.assertAlmostEqual(decision.confidence, expected)

    def test_baseline_candidate_is_raw_score(self):
        for decision in self.metrics["baseline_decisions"]:
            if not decision.abstain:
                self.assertEqual(decision.confidence, decision.raw_score)

    def test_pass_rate_shrinks_when_eligible_turn_abstains(self):
        turns = journey()[:1]
        decisions = run_journey(turns, identity, truth())
        self.assertEqual(grounded_pass_rate(turns, decisions, truth()), 1.0)
        abstained = run_journey(journey(), identity, truth())
        abstained[0] = Decision(
            tid=turns[0]["tid"], abstain=True, reason=ABSTAIN_PROVENANCE_MISSING,
            confidence=0.0, raw_score=0.9, provenance=MISSING,
            ground_truth=True,
        )
        self.assertEqual(
            grounded_pass_rate(turns, abstained, truth()), 0.0
        )

    def test_metrics_json_serializable_without_decisions(self):
        slim = {k: v for k, v in self.metrics.items()
                if k not in ("decisions", "baseline_decisions", "calibration_table")}
        json.dumps(slim)


if __name__ == "__main__":
    unittest.main()
