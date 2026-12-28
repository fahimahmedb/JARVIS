import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_refusal_calib_exact_count_bound_gate import (
    CalibrationGateError, evaluate, evaluate_from_receipts)


class TestNominal(unittest.TestCase):
    def test_all_within_boundary(self):
        counts = {"a": {"refused": 1, "total": 10}, "b": {"refused": 2, "total": 10}}
        res = evaluate(counts, 0.3)
        self.assertTrue(res["overall_pass"])
        self.assertEqual(res["verdicts"]["a"]["rate"], 0.1)

    def test_exact_boundary_accepted(self):
        res = evaluate({"x": {"refused": 3, "total": 10}}, 0.3)
        self.assertTrue(res["verdicts"]["x"]["accepted"])
        self.assertEqual(res["verdicts"]["x"]["reason"], "within_boundary")


class TestBoundary(unittest.TestCase):
    def test_boundary_crossed_rejects(self):
        res = evaluate({"a": {"refused": 4, "total": 10}}, 0.3)
        self.assertFalse(res["overall_pass"])
        self.assertEqual(res["verdicts"]["a"]["reason"], "boundary_crossed")

    def test_zero_denominator_rejected(self):
        res = evaluate({"e": {"refused": 0, "total": 0}}, 0.5)
        self.assertFalse(res["overall_pass"])
        self.assertEqual(res["verdicts"]["e"]["reason"], "zero_denominator")


class TestNegative(unittest.TestCase):
    def test_missing_counts_raises(self):
        with self.assertRaises(CalibrationGateError):
            evaluate({"a": {"refused": 1}}, 0.5)

    def test_count_mismatch_rejected(self):
        res = evaluate({"a": {"refused": 11, "total": 10}}, 0.5)
        self.assertEqual(res["verdicts"]["a"]["reason"], "count_mismatch")

    def test_non_dict_raises(self):
        with self.assertRaises(CalibrationGateError):
            evaluate([], 0.5)

    def test_boundary_out_of_range_raises(self):
        with self.assertRaises(CalibrationGateError):
            evaluate({}, 0.0)


class TestFromReceipts(unittest.TestCase):
    def test_derivation_within_boundary(self):
        receipts = [
            {"paraphrase_bucket": "b1", "refused": True, "family": "paraphrase"},
            {"paraphrase_bucket": "b1", "refused": False, "family": "paraphrase"},
        ]
        res = evaluate_from_receipts(receipts, 0.6, family="paraphrase")
        self.assertTrue(res["overall_pass"])

    def test_boundary_cross_preserves_counts(self):
        receipts = [
            {"paraphrase_bucket": "b1", "refused": True, "family": "p"},
            {"paraphrase_bucket": "b1", "refused": True, "family": "p"},
        ]
        res = evaluate_from_receipts(receipts, 0.5, family="p")
        self.assertFalse(res["overall_pass"])
        self.assertEqual(res["verdicts"]["b1"]["reason"], "boundary_crossed")
        self.assertEqual(res["verdicts"]["b1"]["rate"], 1.0)

    def test_empty_passes(self):
        res = evaluate_from_receipts([], 0.5, family="f")
        self.assertTrue(res["overall_pass"])

    def test_missing_refused_key_fails_closed(self):
        with self.assertRaises(CalibrationGateError) as ctx:
            evaluate_from_receipts(
                [{"paraphrase_bucket": "b", "family": "f"}], 0.5, family="f")
        self.assertIn("fail closed", str(ctx.exception))

    def test_family_mismatch_fails_closed(self):
        with self.assertRaises(CalibrationGateError):
            evaluate_from_receipts(
                [{"paraphrase_bucket": "b", "refused": True, "family": "other"}],
                0.5, family="f")

    def test_family_none_raises(self):
        with self.assertRaises(CalibrationGateError):
            evaluate_from_receipts([], 0.5, family="")

    def test_refused_not_bool_raises(self):
        with self.assertRaises(CalibrationGateError):
            evaluate_from_receipts(
                [{"paraphrase_bucket": "b", "refused": 1, "family": "f"}],
                0.5, family="f")


if __name__ == "__main__":
    unittest.main()
