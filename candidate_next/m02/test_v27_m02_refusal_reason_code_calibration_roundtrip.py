import sys
import pathlib
import unittest
import math

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_refusal_reason_code_calibration_roundtrip import (
    VALID_REFUSAL_CODES, CalibrationThresholdError, RefusalReasonCodeError,
    RoundtripValidationError,
    make_refusal_receipt, readback_refusal_fields, verify_roundtrip,
)


def _receipt(**kw):
    defaults = dict(reason_code='CALIBRATION_EXCEEDS_TOLERANCE',
                    calibration_threshold=0.95, epoch=1, build='b1',
                    lesson_tid='l1', program='p1')
    defaults.update(kw)
    return make_refusal_receipt('alpha', **defaults)


class TestNominal(unittest.TestCase):
    def test_creation_via_train_receipt(self):
        r = _receipt()
        self.assertEqual(r['phase'], 'train')
        self.assertEqual(r['control']['outcome'], 'refused')
        self.assertEqual(r['control']['reason_code'], 'CALIBRATION_EXCEEDS_TOLERANCE')
        self.assertEqual(r['model_calls'], 0)

    def test_readback_preserves_values(self):
        r = _receipt(reason_code='CALIBRATION_UNSTABLE_DRIFT', calibration_threshold=42)
        rc, thr = readback_refusal_fields(r)
        self.assertEqual(rc, 'CALIBRATION_UNSTABLE_DRIFT')
        self.assertEqual(thr, 42)

    def test_roundtrip_intact(self):
        r = _receipt(reason_code='CALIBRATION_UNDERFLOW', calibration_threshold=0.001)
        result = verify_roundtrip(r)
        self.assertTrue(result['roundtrip_intact'])
        self.assertEqual(result['reason_code'], 'CALIBRATION_UNDERFLOW')
        self.assertAlmostEqual(result['calibration_threshold'], 0.001)

    def test_all_valid_codes(self):
        for code in VALID_REFUSAL_CODES:
            r = _receipt(reason_code=code, calibration_threshold=1)
            rc, _ = readback_refusal_fields(r)
            self.assertEqual(rc, code)

    def test_phase_stdout_compatible(self):
        from v30_owner_probe_phase_receipt_exact_counts import (
            evaluate_phase_receipts, phase_stdout)
        r = _receipt()
        out = phase_stdout('train', [r], epoch=1, build='b1')
        outputs = [{'phase': 'train', 'rc': 0, 'stdout': out}]
        result = evaluate_phase_receipts(outputs, epoch=1, build='b1')
        self.assertNotIn('PHASE_INCOMPLETE', result.get('errors', set()))


class TestBoundary(unittest.TestCase):
    def test_threshold_zero(self):
        r = _receipt(calibration_threshold=0)
        _, thr = readback_refusal_fields(r)
        self.assertEqual(thr, 0)

    def test_threshold_negative(self):
        r = _receipt(calibration_threshold=-1.5)
        _, thr = readback_refusal_fields(r)
        self.assertAlmostEqual(thr, -1.5)

    def test_threshold_large(self):
        r = _receipt(calibration_threshold=1e308)
        _, thr = readback_refusal_fields(r)
        self.assertEqual(thr, 1e308)


class TestNegative(unittest.TestCase):
    def test_unknown_code_creation(self):
        with self.assertRaises(RefusalReasonCodeError):
            _receipt(reason_code='UNKNOWN')

    def test_unknown_code_readback(self):
        with self.assertRaises(RefusalReasonCodeError):
            readback_refusal_fields({'control': {'reason_code': 'X', 'calibration_threshold': 1}})

    def test_missing_threshold_creation(self):
        with self.assertRaises(CalibrationThresholdError):
            _receipt(calibration_threshold=None)

    def test_missing_threshold_readback(self):
        with self.assertRaises(CalibrationThresholdError):
            readback_refusal_fields({'control': {'reason_code': 'CALIBRATION_UNDERFLOW'}})

    def test_missing_reason_code_readback_raises_refusal_error(self):
        with self.assertRaises(RefusalReasonCodeError):
            readback_refusal_fields({'control': {'calibration_threshold': 1}})

    def test_no_control_readback_raises_refusal_error(self):
        with self.assertRaises(RefusalReasonCodeError):
            readback_refusal_fields({'receipt_id': 'x'})

    def test_string_threshold_creation(self):
        with self.assertRaises(CalibrationThresholdError):
            _receipt(calibration_threshold='high')

    def test_bool_threshold_creation(self):
        with self.assertRaises(CalibrationThresholdError):
            _receipt(calibration_threshold=True)

    def test_nan_threshold(self):
        with self.assertRaises(CalibrationThresholdError):
            _receipt(calibration_threshold=float('nan'))

    def test_inf_threshold(self):
        with self.assertRaises(CalibrationThresholdError):
            _receipt(calibration_threshold=float('inf'))

    def test_roundtrip_missing_epoch(self):
        r = _receipt()
        del r['epoch']
        with self.assertRaises(RoundtripValidationError):
            verify_roundtrip(r)

    def test_roundtrip_missing_build(self):
        r = _receipt()
        del r['build']
        with self.assertRaises(RoundtripValidationError):
            verify_roundtrip(r)

    def test_roundtrip_missing_control(self):
        r = _receipt()
        r['control'] = None
        with self.assertRaises(RoundtripValidationError):
            verify_roundtrip(r)


if __name__ == '__main__':
    unittest.main()
