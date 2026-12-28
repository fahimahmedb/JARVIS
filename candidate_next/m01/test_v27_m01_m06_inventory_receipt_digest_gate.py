import sys
import pathlib
import unittest
import hashlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m06"))

import v27_m01_m06_inventory_receipt_digest_gate as gate
import owner_1227d_review_receipt_digest_readback as real_m06


class TestExtractInventoryDigest(unittest.TestCase):
    def test_valid_lowercase_hex(self):
        self.assertEqual(gate.extract_inventory_digest({"evidence": {"fixture_sha256": "a1" * 32}}), "a1" * 32)

    def test_valid_uppercase_hex(self):
        self.assertEqual(gate.extract_inventory_digest({"evidence": {"fixture_sha256": "AF" * 32}}), "AF" * 32)

    def test_non_hex_chars_rejected(self):
        self.assertIsNone(gate.extract_inventory_digest({"evidence": {"fixture_sha256": "z" * 64}}))

    def test_wrong_length_rejected(self):
        self.assertIsNone(gate.extract_inventory_digest({"evidence": {"fixture_sha256": "ab" * 33}}))

    def test_missing_evidence(self):
        self.assertIsNone(gate.extract_inventory_digest({}))

    def test_non_dict_inputs(self):
        for val in (None, 42, "", [], "x" * 64):
            self.assertIsNone(gate.extract_inventory_digest(val))


class TestGateReadbackNegative(unittest.TestCase):
    def test_missing_digest_rejects(self):
        result = gate.gate_readback({}, real_m06)
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INVENTORY_DIGEST_MISSING")
        self.assertIsNone(result["acceptance_state"])

    def test_m06_not_available(self):
        inv = {"evidence": {"fixture_sha256": "b" * 64}}
        result = gate.gate_readback(inv, None)
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "M06_OWNER_NOT_AVAILABLE")

    def test_non_hex_digest_rejects(self):
        inv = {"status": "CONSUMED_LOCAL", "evidence": {"fixture_sha256": "g" * 64}}
        result = gate.run_journey(inv, real_m06)
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INVENTORY_DIGEST_MISSING")


class TestRunJourney(unittest.TestCase):
    def test_invalid_status_rejects(self):
        result = gate.run_journey({"status": "BAD", "evidence": {"fixture_sha256": "a" * 64}}, real_m06)
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INVALID_INVENTORY_STATUS")

    def test_non_dict_rejects(self):
        result = gate.run_journey("not a dict", real_m06)
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INVALID_INVENTORY_STATUS")

    def test_empty_digest_rejects(self):
        inv = {"status": "CONSUMED_LOCAL", "evidence": {"fixture_sha256": ""}}
        result = gate.run_journey(inv, real_m06)
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INVENTORY_DIGEST_MISSING")


class TestRealM06Integration(unittest.TestCase):
    """Prove real M06 import, contract, and positive/mismatch journey."""

    def setUp(self):
        self.assertIsNotNone(real_m06)
        self.assertTrue(callable(getattr(real_m06, "build_local_receipt", None)))
        self.assertTrue(callable(getattr(real_m06, "read_review_identity", None)))

    def test_real_positive_journey(self):
        bundle = real_m06.build_local_receipt()
        self.assertIn("receipt", bundle)
        self.assertIn("handoff", bundle)
        self.assertIn("expected_sha256", bundle)
        expected = bundle["expected_sha256"]
        self.assertRegex(expected, r"\A[0-9a-fA-F]{64}\Z")
        inv = {"status": "CONSUMED_LOCAL", "evidence": {"fixture_sha256": expected}}
        result = gate.run_journey(inv, real_m06)
        self.assertTrue(result["positive"])
        self.assertEqual(result["acceptance_state"], "ACCEPTED")
        self.assertEqual(result["review_sha256"], expected)

    def test_real_mismatch_fails_closed(self):
        wrong = hashlib.sha256(b"wrong_digest_value").hexdigest()
        inv = {"status": "CONSUMED_LOCAL", "evidence": {"fixture_sha256": wrong}}
        result = gate.run_journey(inv, real_m06)
        self.assertFalse(result["positive"])
        self.assertIsNone(result["acceptance_state"])
        self.assertIsNotNone(result["reason"])

    def test_real_missing_expected_rejects(self):
        bundle = real_m06.build_local_receipt()
        result = real_m06.read_review_identity(bundle["receipt"], bundle["handoff"], "")
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "EXPECTED_REFERENCE_MISSING")


if __name__ == "__main__":
    unittest.main()
