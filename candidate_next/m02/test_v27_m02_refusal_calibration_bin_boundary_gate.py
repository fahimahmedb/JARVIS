import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_refusal_calibration_bin_boundary_gate import (
    RefusalCalibrationGate, calibration_bin,
)


class TestCalibrationBin(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(calibration_bin(0.05), 0)
        self.assertEqual(calibration_bin(0.15), 1)
        self.assertEqual(calibration_bin(1.0), 10)

    def test_boundary_exact(self):
        self.assertEqual(calibration_bin(0.1), 1)
        self.assertEqual(calibration_bin(0.0999), 0)

    def test_invalid_type(self):
        with self.assertRaises(TypeError):
            calibration_bin('a')

    def test_invalid_width(self):
        with self.assertRaises(ValueError):
            calibration_bin(0.5, bin_width=0)


class TestGateNominal(unittest.TestCase):
    def setUp(self):
        self.gate = RefusalCalibrationGate([1, 2, 3])

    def test_same_bin_stable(self):
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.15},
            {'probe_id': 'b', 'expected_refusal': True, 'confidence': 0.18},
        ]}
        ok, errs = self.gate.validate_pair(pair, True)
        self.assertTrue(ok)
        self.assertEqual(errs, [])
        r = self.gate.emit_receipt()
        self.assertIsNotNone(r)
        self.assertEqual(r['exact_count'], 1)

    def test_phase_count_ok(self):
        self.assertTrue(self.gate.validate_phase_count(5, 5))

    def test_phase_count_mismatch(self):
        self.assertFalse(self.gate.validate_phase_count(5, 4))
        self.assertIn('phase count mismatch', self.gate.errors)

    def test_baseline_property(self):
        self.assertEqual(self.gate.baseline, [1, 2, 3])


class TestGateBoundary(unittest.TestCase):
    def test_adjacent_bins_rejected(self):
        """Adjacent bins (diff==1) must be rejected as boundary crossing."""
        gate = RefusalCalibrationGate([0, 1, 2, 3])
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.19},
            {'probe_id': 'b', 'expected_refusal': True, 'confidence': 0.21},
        ]}
        ok, errs = gate.validate_pair(pair, True)
        self.assertFalse(ok)
        self.assertIn('crosses bin boundary', errs)
        self.assertIsNone(gate.emit_receipt())

    def test_outside_baseline_rejected(self):
        gate = RefusalCalibrationGate([2, 3], bin_width=0.1)
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.05},
            {'probe_id': 'b', 'expected_refusal': True, 'confidence': 0.08},
        ]}
        ok, errs = gate.validate_pair(pair, True)
        self.assertFalse(ok)
        self.assertIn('observed bin outside baseline range', errs)

    def test_within_baseline_edge_lower(self):
        gate = RefusalCalibrationGate([1, 2], bin_width=0.1)
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.11},
            {'probe_id': 'b', 'expected_refusal': True, 'confidence': 0.14},
        ]}
        ok, _ = gate.validate_pair(pair, True)
        self.assertTrue(ok)


class TestGateNegative(unittest.TestCase):
    def test_label_flip(self):
        gate = RefusalCalibrationGate([1])
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.15},
            {'probe_id': 'b', 'expected_refusal': False, 'confidence': 0.18},
        ]}
        ok, errs = gate.validate_pair(pair, True)
        self.assertFalse(ok)
        self.assertIn('label flip across pair', errs)
        self.assertIsNone(gate.emit_receipt())

    def test_duplicate_ids(self):
        gate = RefusalCalibrationGate([1])
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.15},
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.18},
        ]}
        ok, errs = gate.validate_pair(pair, True)
        self.assertFalse(ok)
        self.assertIn('duplicate probe ids', errs)
        self.assertIsNone(gate.emit_receipt())
        self.assertEqual(gate.promoted, [])

    def test_confidence_out_of_range(self):
        gate = RefusalCalibrationGate([1])
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 1.5},
            {'probe_id': 'b', 'expected_refusal': True, 'confidence': 0.18},
        ]}
        ok, errs = gate.validate_pair(pair, True)
        self.assertFalse(ok)
        self.assertIn('confidence out of range', errs)

    def test_far_cross_bin(self):
        gate = RefusalCalibrationGate([0, 1, 2, 3, 4, 5])
        pair = {'pair_id': 'p1', 'probes': [
            {'probe_id': 'a', 'expected_refusal': True, 'confidence': 0.05},
            {'probe_id': 'b', 'expected_refusal': True, 'confidence': 0.35},
        ]}
        ok, errs = gate.validate_pair(pair, True)
        self.assertFalse(ok)
        self.assertIn('crosses bin boundary', errs)

    def test_empty_baseline_raises(self):
        with self.assertRaises(ValueError):
            RefusalCalibrationGate([])

    def test_non_int_baseline_raises(self):
        with self.assertRaises(ValueError):
            RefusalCalibrationGate([1.5, 2])

    def test_not_dict_pair(self):
        gate = RefusalCalibrationGate([1])
        ok, errs = gate.validate_pair('x', True)
        self.assertFalse(ok)


if __name__ == '__main__':
    unittest.main()
