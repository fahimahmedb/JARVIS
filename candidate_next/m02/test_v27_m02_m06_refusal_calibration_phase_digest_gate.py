"""Tests for M02 refusal calibration phase digest gate."""
import unittest
import sys
import pathlib
import json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m06_refusal_calibration_phase_digest_gate import (
    build_probe_calibration_receipt, calibration_digest_readback,
    duplicate_label_check, parse_m02_probe_stdout, SCHEMA,
)


def _receipts():
    return [{'family': 'alpha', 'phase': 'train'}, {'family': 'beta', 'phase': 'use'}]


class TestNominal(unittest.TestCase):
    def test_build_and_readback_positive(self):
        r = build_probe_calibration_receipt(_receipts(), epoch=1, build='b1')
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'alpha': 1, 'beta': 1})
        self.assertTrue(d['positive'])
        self.assertEqual(d['phase_label'], 'refusal_calibration')
        self.assertEqual(d['exact_counts'], {'alpha': 1, 'beta': 1})
        self.assertEqual(len(d['digest']), 64)

    def test_digest_deterministic(self):
        r = build_probe_calibration_receipt(_receipts(), epoch=1, build='b1')
        d1 = calibration_digest_readback(r, expected_label='refusal_calibration',
                                         expected_counts={'alpha': 1, 'beta': 1})
        d2 = calibration_digest_readback(r, expected_label='refusal_calibration',
                                         expected_counts={'alpha': 1, 'beta': 1})
        self.assertEqual(d1['digest'], d2['digest'])

    def test_parse_probe_stdout_end_to_end(self):
        payload = json.dumps({'schema': 'm02', 'phase': 'probe', 'epoch': 5,
                              'build': 'v3', 'receipts': _receipts()}, sort_keys=True)
        r = parse_m02_probe_stdout(payload, epoch=5, build='v3')
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'alpha': 1, 'beta': 1})
        self.assertTrue(d['positive'])

    def test_multiple_same_family(self):
        recs = [{'family': 'a'}, {'family': 'a'}, {'family': 'b'}]
        r = build_probe_calibration_receipt(recs, epoch=0, build='z')
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'a': 2, 'b': 1})
        self.assertTrue(d['positive'])
        self.assertEqual(r['receipt_count'], 3)


class TestBoundary(unittest.TestCase):
    def test_single_receipt(self):
        r = build_probe_calibration_receipt([{'family': 'solo'}], epoch=0, build='')
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'solo': 1})
        self.assertTrue(d['positive'])

    def test_expected_digest_match(self):
        r = build_probe_calibration_receipt([{'family': 'x'}], epoch=2, build='z')
        d1 = calibration_digest_readback(r, expected_label='refusal_calibration',
                                         expected_counts={'x': 1})
        d2 = calibration_digest_readback(r, expected_label='refusal_calibration',
                                         expected_counts={'x': 1}, expected_digest=d1['digest'])
        self.assertTrue(d2['positive'])

    def test_custom_phase_label(self):
        r = build_probe_calibration_receipt([{'family': 'k'}], epoch=1, build='b',
                                            phase_label='my_cal')
        d = calibration_digest_readback(r, expected_label='my_cal',
                                        expected_counts={'k': 1})
        self.assertTrue(d['positive'])


class TestNegative(unittest.TestCase):
    def test_missing_phase_label(self):
        r = build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b')
        del r['phase_label']
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'a': 1})
        self.assertFalse(d['positive'])
        self.assertEqual(d['reason'], 'PHASE_LABEL_MISSING')

    def test_mismatched_phase_label(self):
        r = build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b')
        d = calibration_digest_readback(r, expected_label='wrong',
                                        expected_counts={'a': 1})
        self.assertFalse(d['positive'])
        self.assertEqual(d['reason'], 'PHASE_LABEL_MISMATCH')

    def test_count_mismatch(self):
        r = build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b')
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'a': 2})
        self.assertFalse(d['positive'])
        self.assertEqual(d['reason'], 'EXACT_COUNT_MISMATCH')

    def test_digest_mismatch(self):
        r = build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b')
        d = calibration_digest_readback(r, expected_label='refusal_calibration',
                                        expected_counts={'a': 1},
                                        expected_digest='0' * 64)
        self.assertFalse(d['positive'])
        self.assertEqual(d['reason'], 'DIGEST_MISMATCH')

    def test_duplicate_label_detected(self):
        r1 = build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b')
        r2 = build_probe_calibration_receipt([{'family': 'c'}], epoch=1, build='b')
        self.assertTrue(duplicate_label_check([r1, r2]))

    def test_unique_labels_pass(self):
        r1 = build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b', phase_label='p1')
        r2 = build_probe_calibration_receipt([{'family': 'b'}], epoch=1, build='b', phase_label='p2')
        self.assertFalse(duplicate_label_check([r1, r2]))

    def test_empty_receipts_raises(self):
        with self.assertRaises(ValueError):
            build_probe_calibration_receipt([], epoch=1, build='b')

    def test_bad_phase_label_raises(self):
        with self.assertRaises(ValueError):
            build_probe_calibration_receipt([{'family': 'a'}], epoch=1, build='b', phase_label='')

    def test_receipt_not_dict(self):
        d = calibration_digest_readback('nope', expected_label='x', expected_counts={})
        self.assertFalse(d['positive'])
        self.assertEqual(d['reason'], 'RECEIPT_NOT_DICT')

    def test_parse_empty_stdout_raises(self):
        with self.assertRaises(ValueError):
            parse_m02_probe_stdout('', epoch=1, build='b')

    def test_parse_malformed_stdout_raises(self):
        with self.assertRaises(ValueError):
            parse_m02_probe_stdout('{bad', epoch=1, build='b')

    def test_parse_epoch_mismatch_raises(self):
        payload = json.dumps({'schema': 'm02', 'phase': 'probe', 'epoch': 99,
                              'build': 'v1', 'receipts': _receipts()})
        with self.assertRaises(ValueError):
            parse_m02_probe_stdout(payload, epoch=1, build='v1')


if __name__ == '__main__':
    unittest.main()
