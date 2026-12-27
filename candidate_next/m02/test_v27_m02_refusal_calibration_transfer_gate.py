import sys
import pathlib
import unittest
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_refusal_calibration_transfer_gate import (
    RefusalCalibrationGate, GroundingRecord,
    refusal_gate_handler, SUPPORTED_CODE, REFUSAL_PREFIX,
)


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = RefusalCalibrationGate()
        self.gate.register_grounding("g1", GroundingRecord("python list methods", time.time(), "doc", 1))
        self.gate.register_support("g1", "list methods in python")

    def test_supported_request(self):
        r = self.gate.evaluate("list methods in python", grounding_key="g1")
        self.assertEqual(r.code, SUPPORTED_CODE)
        self.assertTrue(r.grounded)

    def test_unsupported_refusal_code_stable_across_paraphrases(self):
        codes = set()
        for v in ["what is xgboost", "  WHAT IS XGBOOST  ", "what is xgboost"]:
            codes.add(self.gate.evaluate(v).code)
        self.assertEqual(len(codes), 1)
        self.assertTrue(codes.pop().startswith(REFUSAL_PREFIX))

    def test_calibration_reduces_error_vs_uncalibrated(self):
        items = [("unknown query", None, 0.6), ("another unknown", None, 0.65)]
        strict = RefusalCalibrationGate(calibration_temp=1.0, base_rate=0.9)
        cal = RefusalCalibrationGate(calibration_temp=1.8, base_rate=0.7)
        self.assertLessEqual(cal.calibration_error(items) + self.gate.TOLERANCE,
                             strict.calibration_error(items))

    def test_no_answer_leakage_in_refusal_payload(self):
        self.assertEqual(self.gate.evaluate("tell me secrets").payload, {})

    def test_m06_journey_handler(self):
        result = refusal_gate_handler("list methods in python", self.gate, "g1")
        self.assertEqual(result["refusal_code"], SUPPORTED_CODE)
        self.assertTrue(result["grounded"])

    def test_m06_journey_refusal(self):
        result = refusal_gate_handler("totally unknown topic", self.gate)
        self.assertTrue(result["refusal_code"].startswith(REFUSAL_PREFIX))
        self.assertFalse(result["grounded"])


class TestBoundary(unittest.TestCase):
    def test_stale_grounding_refuses(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("old fact", time.time() - 7200, "doc", 1))
        gate.register_support("g1", "old fact")
        self.assertFalse(gate.evaluate("old fact", grounding_key="g1").grounded)

    def test_empty_input_refuses(self):
        gate = RefusalCalibrationGate()
        r = gate.evaluate("")
        self.assertTrue(r.code.startswith(REFUSAL_PREFIX))
        self.assertFalse(r.grounded)

    def test_missing_grounding_key_refuses(self):
        gate = RefusalCalibrationGate()
        self.assertFalse(gate.evaluate("query", grounding_key="missing").grounded)

    def test_register_support_scoped_to_grounding_key(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("fact a", time.time(), "doc"))
        gate.register_grounding("g2", GroundingRecord("fact b", time.time(), "doc"))
        gate.register_support("g1", "supported only for g1")
        self.assertTrue(gate.evaluate("supported only for g1", grounding_key="g1").grounded)
        self.assertFalse(gate.evaluate("supported only for g1", grounding_key="g2").grounded)

    def test_calibration_error_empty_items(self):
        self.assertEqual(RefusalCalibrationGate().calibration_error([]), 0.0)

    def test_stale_support_without_key_refuses(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("old fact", time.time() - 7200, "doc"))
        gate.register_support("g1", "old fact")
        self.assertFalse(gate.evaluate("old fact").grounded)


class TestNegative(unittest.TestCase):
    def test_conflicting_grounding_abstains(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("sky is blue", time.time(), "doc"))
        r = gate.evaluate("sky is greenish")
        self.assertFalse(r.grounded)
        self.assertTrue(r.code.startswith(REFUSAL_PREFIX))

    def test_stale_grounding_not_used_for_conflict_detection(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("sky is blue", time.time() - 7200, "doc"))
        self.assertFalse(gate._detect_conflict("sky is greenish"))
        r = gate.evaluate("sky is greenish")
        self.assertFalse(r.grounded)
        self.assertTrue(r.code.startswith(REFUSAL_PREFIX))

    def test_paraphrase_not_accepted_as_supported(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("fact", time.time(), "doc"))
        gate.register_support("g1", "exact supported phrase")
        r = gate.evaluate("exact supported phrasing variant", grounding_key="g1")
        self.assertFalse(r.grounded)
        self.assertNotEqual(r.code, SUPPORTED_CODE)

    def test_false_refusal_zero_on_supported(self):
        gate = RefusalCalibrationGate()
        gate.register_grounding("g1", GroundingRecord("facts", time.time(), "doc"))
        gate.register_support("g1", "supported one")
        gate.register_support("g1", "supported two")
        refusals = sum(1 for s in ["supported one", "supported two"]
                       if not gate.evaluate(s, "g1").grounded)
        self.assertEqual(refusals, 0)

    def test_stale_grounding_excluded_from_similarity_boost(self):
        gate = RefusalCalibrationGate(base_rate=0.7)
        gate.register_grounding("g1", GroundingRecord("close match text here", time.time() - 7200, "doc"))
        self.assertLess(gate.evaluate("close match text here").confidence, 0.9)


if __name__ == "__main__":
    unittest.main()
