import sys
import pathlib
import unittest
import math

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_refusal_calibration_boundary_inclusi_5753d8f import (
    calibration_boundary,
    emit_boundary_handoff,
    evaluate_phase_boundary_receipts,
    HANDOFF_SCHEMA,
)


class TestNominal(unittest.TestCase):
    def test_inclusive_boundary_passes(self):
        b = calibration_boundary(5, inclusive=True)
        h = emit_boundary_handoff(probe_count=10, calibration=5, boundary=b)
        self.assertTrue(h['emitted'])
        self.assertTrue(h['meets'])
        self.assertEqual(h['inclusive'], True)

    def test_exclusive_boundary_above_threshold(self):
        b = calibration_boundary(5, inclusive=False)
        h = emit_boundary_handoff(probe_count=3, calibration=6, boundary=b)
        self.assertTrue(h['emitted'])
        self.assertTrue(h['meets'])

    def test_evaluate_phase_receipts_nominal(self):
        receipts = [
            {'family': 'alpha', 'probe_count': 4, 'calibration': 3.2},
            {'family': 'beta', 'probe_count': 2, 'calibration': 7.0},
        ]
        boundaries = {
            'alpha': calibration_boundary(3, inclusive=True),
            'beta': calibration_boundary(7, inclusive=True),
        }
        result = evaluate_phase_boundary_receipts(receipts, epoch=1, build='b1', boundaries=boundaries)
        self.assertEqual(result['emitted_count'], 2)
        self.assertEqual(result['refused_count'], 0)


class TestBoundaryEquality(unittest.TestCase):
    def test_inclusive_equality_passes(self):
        b = calibration_boundary(10, inclusive=True)
        h = emit_boundary_handoff(probe_count=1, calibration=10, boundary=b)
        self.assertTrue(h['emitted'])

    def test_exclusive_equality_refuses(self):
        b = calibration_boundary(10, inclusive=False)
        h = emit_boundary_handoff(probe_count=1, calibration=10, boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'BOUNDARY_EXCLUSIVE_EQUALITY')

    def test_inclusive_below_refuses(self):
        b = calibration_boundary(10, inclusive=True)
        h = emit_boundary_handoff(probe_count=1, calibration=9, boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'BOUNDARY_EXCLUSIVE_EQUALITY')

    def test_exclusive_below_refuses(self):
        b = calibration_boundary(10, inclusive=False)
        h = emit_boundary_handoff(probe_count=1, calibration=8, boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'BOUNDARY_EXCLUSIVE_EQUALITY')


class TestNegative(unittest.TestCase):
    def test_missing_probe_count(self):
        b = calibration_boundary(5, inclusive=True)
        h = emit_boundary_handoff(probe_count=None, calibration=6, boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'MISSING_PROBE_COUNT')

    def test_non_finite_calibration_nan(self):
        b = calibration_boundary(5, inclusive=True)
        h = emit_boundary_handoff(probe_count=1, calibration=float('nan'), boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'NON_FINITE_CALIBRATION')

    def test_non_finite_calibration_inf(self):
        b = calibration_boundary(5, inclusive=True)
        h = emit_boundary_handoff(probe_count=1, calibration=float('inf'), boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'NON_FINITE_CALIBRATION')

    def test_missing_inclusivity_flag(self):
        b = calibration_boundary(5)
        h = emit_boundary_handoff(probe_count=1, calibration=6, boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'MISSING_INCLUDESIVITY')

    def test_none_calibration(self):
        b = calibration_boundary(5, inclusive=True)
        h = emit_boundary_handoff(probe_count=1, calibration=None, boundary=b)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'NON_FINITE_CALIBRATION')

    def test_none_boundary(self):
        h = emit_boundary_handoff(probe_count=1, calibration=6, boundary=None)
        self.assertFalse(h['emitted'])
        self.assertEqual(h['reason'], 'MISSING_INCLUDESIVITY')

    def test_boundary_missing_family(self):
        receipts = [{'family': 'gamma', 'probe_count': 1, 'calibration': 6}]
        boundaries = {}
        result = evaluate_phase_boundary_receipts(receipts, epoch=1, build='b1', boundaries=boundaries)
        self.assertEqual(result['refused_count'], 1)
        self.assertEqual(result['handoffs'][0]['reason'], 'MISSING_INCLUDESIVITY')


if __name__ == '__main__':
    unittest.main()
