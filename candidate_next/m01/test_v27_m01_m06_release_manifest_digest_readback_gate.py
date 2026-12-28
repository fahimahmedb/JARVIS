"""Tests for M01 numeric type to M06 digest readback gate."""
import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
from candidate_next.m01.v27_m01_m06_release_manifest_digest_readback_gate import (
    validate_manifest_numeric_type, gate_readback, _digest)
from candidate_next.m06.owner_1227d_review_receipt_digest_readback import build_local_receipt


def _good_manifest():
    return [{'type': 0}, {'type': 1}, {'type': 644}]


class TestValidateNumericType(unittest.TestCase):
    def test_valid_int_types(self):
        r = validate_manifest_numeric_type(_good_manifest())
        self.assertEqual(r['status'], 'NUMERIC_TYPE_ACCEPTED')
        self.assertEqual(r['count'], 3)

    def test_zero_is_valid(self):
        r = validate_manifest_numeric_type([{'type': 0}])
        self.assertEqual(r['status'], 'NUMERIC_TYPE_ACCEPTED')

    def test_missing_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_manifest_numeric_type([{'bytes': 100}])

    def test_none_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_manifest_numeric_type([{'type': None}])

    def test_bool_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_manifest_numeric_type([{'type': True}])

    def test_string_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_manifest_numeric_type([{'type': 'int'}])

    def test_float_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_manifest_numeric_type([{'type': 1.5}])

    def test_empty_manifest_valid(self):
        r = validate_manifest_numeric_type([])
        self.assertEqual(r['count'], 0)


class TestGateReadback(unittest.TestCase):
    def setUp(self):
        self.fix = build_local_receipt()

    def test_passing_gate(self):
        r = gate_readback(_good_manifest(), self.fix['receipt'], self.fix['handoff'], self.fix['expected_sha256'])
        self.assertEqual(r['status'], 'GATE_PASSED')
        self.assertTrue(r['readback_positive'])
        self.assertEqual(r['retained_digest'], self.fix['expected_sha256'])

    def test_non_numeric_blocks_before_readback(self):
        with self.assertRaises(ValueError):
            gate_readback([{'type': 'bad'}], self.fix['receipt'], self.fix['handoff'], self.fix['expected_sha256'])

    def test_digest_mismatch_blocks(self):
        bad_ref = 'a' * 64
        r = gate_readback(_good_manifest(), self.fix['receipt'], self.fix['handoff'], bad_ref)
        self.assertEqual(r['status'], 'GATE_BLOCKED')
        self.assertIn(r['reason'], ('EXPECTED_REFERENCE_DIFFERENT', 'CHECK_REFUSED'))

    def test_missing_ref_blocks(self):
        r = gate_readback(_good_manifest(), self.fix['receipt'], self.fix['handoff'], '')
        self.assertEqual(r['status'], 'GATE_BLOCKED')

    def test_manifest_digest_deterministic(self):
        m = _good_manifest()
        self.assertEqual(_digest(m), _digest(m))


if __name__ == '__main__':
    unittest.main()
