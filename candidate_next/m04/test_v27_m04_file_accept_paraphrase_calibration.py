import sys
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import unittest
from v27_m04_file_accept_paraphrase_calibration import (
    AcceptDecision, ParaphraseResult, CalibrationReport,
    classify_paraphrase, run_calibration, CONFIDENCE_THRESHOLD,
)


class TestNegation(unittest.TestCase):
    def test_disapprove_not_accept(self):
        r = classify_paraphrase("disapprove f1", {"f1": True})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)
        self.assertIn("negation", r.reason)

    def test_do_not_accept(self):
        r = classify_paraphrase("I do not accept f1", {"f1": True})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)
        self.assertIn("negation", r.reason)

    def test_refuse_verb(self):
        r = classify_paraphrase("I refuse file_001", {"file_001": True})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)

    def test_never_agree(self):
        r = classify_paraphrase("I will never agree to f1", {"f1": True})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)

    def test_decline(self):
        r = classify_paraphrase("I decline the proposal on f1", {"f1": True})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)


class TestWordBoundary(unittest.TestCase):
    def test_disapprove_not_match_approve(self):
        r = classify_paraphrase("disapprove f1", {"f1": True})
        self.assertNotEqual(r.decision, AcceptDecision.ACCEPT)

    def test_unaccept_not_match_accept(self):
        r = classify_paraphrase("I unaccept f1", {"f1": True})
        self.assertNotEqual(r.decision, AcceptDecision.ACCEPT)

    def test_f1_not_match_f10(self):
        r = classify_paraphrase("accept f1", {"f10": True})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)
        self.assertIn("no_valid_file_reference", r.reason)

    def test_exact_word_match(self):
        r = classify_paraphrase("accept f10 please", {"f10": True})
        self.assertEqual(r.decision, AcceptDecision.ACCEPT)


class TestMultipleRefs(unittest.TestCase):
    def test_two_refs_clarify(self):
        r = classify_paraphrase("accept f1 and f2", {"f1": True, "f2": True})
        self.assertEqual(r.decision, AcceptDecision.CLARIFY)
        self.assertIn("multiple", r.reason)

    def test_one_active_one_stale_accepts(self):
        r = classify_paraphrase("accept f1 and f2", {"f1": True, "f2": False})
        self.assertEqual(r.decision, AcceptDecision.CLARIFY)


class TestNominal(unittest.TestCase):
    def test_valid_acceptance(self):
        r = classify_paraphrase("I accept file_001", {"file_001": True})
        self.assertEqual(r.decision, AcceptDecision.ACCEPT)
        self.assertGreaterEqual(r.confidence, CONFIDENCE_THRESHOLD)

    def test_confirm_acceptance(self):
        r = classify_paraphrase("Confirm file doc_42", {"doc_42": True})
        self.assertEqual(r.decision, AcceptDecision.ACCEPT)

    def test_approve_acceptance(self):
        r = classify_paraphrase("I approve report_7", {"report_7": True})
        self.assertEqual(r.decision, AcceptDecision.ACCEPT)


class TestAmbiguous(unittest.TestCase):
    def test_maybe_clarify(self):
        r = classify_paraphrase("I maybe accept file_001", {"file_001": True})
        self.assertEqual(r.decision, AcceptDecision.CLARIFY)
        self.assertIn("ambiguous", r.reason)


class TestStale(unittest.TestCase):
    def test_stale_ref_refused(self):
        r = classify_paraphrase("accept old_file", {"old_file": False})
        self.assertEqual(r.decision, AcceptDecision.REFUSE)

    def test_stale_no_mutation(self):
        reg = {"x": False}
        classify_paraphrase("accept x", reg)
        self.assertFalse(reg["x"])


class TestCalibration(unittest.TestCase):
    def test_passes_nominal(self):
        phrases = ["accept f1", "confirm f2", "approve f1"]
        reg = {"f1": True, "f2": True}
        expected = [AcceptDecision.ACCEPT] * 3
        report = run_calibration(phrases, reg, expected_decisions=expected, baseline_recall=0.9)
        self.assertTrue(report.passes_gate)

    def test_false_accept_rate_correct(self):
        phrases = ["hello world", "accept f1"]
        reg = {"f1": True}
        expected = [AcceptDecision.REFUSE, AcceptDecision.ACCEPT]
        report = run_calibration(phrases, reg, expected_decisions=expected, baseline_recall=0.9)
        self.assertEqual(report.false_accept_rate, 0.0)

    def test_regression_negation_suite(self):
        phrases = [
            "disapprove f1", "I do not accept f1", "refuse f1",
            "never agree f1", "decline f1",
        ]
        reg = {"f1": True}
        expected = [AcceptDecision.REFUSE] * 5
        report = run_calibration(phrases, reg, expected_decisions=expected, baseline_recall=0.9)
        self.assertEqual(report.false_accept_rate, 0.0)
        self.assertTrue(report.passes_gate)

    def test_boundary_empty(self):
        self.assertEqual(classify_paraphrase("", {"f": True}).decision, AcceptDecision.REFUSE)

    def test_empty_registry(self):
        self.assertEqual(classify_paraphrase("accept anything", {}).decision, AcceptDecision.REFUSE)


if __name__ == "__main__":
    unittest.main()
