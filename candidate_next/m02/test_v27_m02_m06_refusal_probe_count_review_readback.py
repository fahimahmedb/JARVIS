"""Tests for M02 refusal probe count receipt to M06 readback handoff."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m06_refusal_probe_count_review_readback import (
    build_probe_count_receipt, readback_count_digest, handoff_to_review, _digest,
)


def _make_probes(n):
    return [{'tid': 't{}'.format(i), 'outcome': 'refused'} for i in range(n)]


class TestNominal(unittest.TestCase):
    def test_build_and_readback_positive(self):
        probes = _make_probes(5)
        receipt = build_probe_count_receipt(probes, phase='probe', epoch=1, build='b1')
        rb = readback_count_digest(receipt, receipt['count_sha256'])
        self.assertTrue(rb['positive'])
        self.assertEqual(rb['check_code'], 'PASSED')

    def test_handoff_valid(self):
        probes = _make_probes(3)
        receipt = build_probe_count_receipt(probes, phase='probe', epoch=1, build='b1')
        rb = readback_count_digest(receipt, receipt['count_sha256'])
        m06 = dict(positive=True, phase='probe', count=3)
        result = handoff_to_review(receipt, m06)
        self.assertTrue(result['valid'])
        self.assertEqual(result['errors'], [])

    def test_phase_labels_match(self):
        receipt = build_probe_count_receipt(_make_probes(2), phase='train', epoch=1, build='b1')
        m06 = dict(positive=True, phase='train', count=2)
        result = handoff_to_review(receipt, m06)
        self.assertTrue(result['valid'])
        self.assertEqual(result['phase'], 'train')


class TestBoundary(unittest.TestCase):
    def test_single_probe(self):
        receipt = build_probe_count_receipt(_make_probes(1), phase='probe', epoch=1, build='b1')
        self.assertEqual(receipt['count'], 1)

    def test_zero_probes(self):
        receipt = build_probe_count_receipt([], phase='use', epoch=1, build='b1')
        self.assertEqual(receipt['count'], 0)
        rb = readback_count_digest(receipt, receipt['count_sha256'])
        self.assertTrue(rb['positive'])


class TestNegative(unittest.TestCase):
    def test_count_mismatch_fails_closed(self):
        receipt = build_probe_count_receipt(_make_probes(5), phase='probe', epoch=1, build='b1')
        m06 = dict(positive=True, phase='probe', count=3)
        result = handoff_to_review(receipt, m06)
        self.assertFalse(result['valid'])
        self.assertIn('COUNT_MISMATCH', result['errors'])

    def test_missing_phase_rejected(self):
        receipt = build_probe_count_receipt(_make_probes(2), phase='probe', epoch=1, build='b1')
        receipt_copy = dict(receipt)
        del receipt_copy['phase']
        m06 = dict(positive=True, phase=None, count=2)
        result = handoff_to_review(receipt_copy, m06)
        self.assertFalse(result['valid'])
        self.assertIn('M02_PHASE_MISSING', result['errors'])

    def test_duplicate_phase_label_rejected(self):
        receipt = build_probe_count_receipt(_make_probes(2), phase='probe', epoch=1, build='b1')
        m06 = dict(positive=True, phase='train', count=2)
        result = handoff_to_review(receipt, m06)
        self.assertFalse(result['valid'])
        self.assertIn('PHASE_LABEL_MISMATCH', result['errors'])

    def test_digest_mismatch_fails(self):
        receipt = build_probe_count_receipt(_make_probes(2), phase='probe', epoch=1, build='b1')
        rb = readback_count_digest(receipt, 'a' * 64)
        self.assertFalse(rb['positive'])
        self.assertEqual(rb['reason'], 'DIGEST_MISMATCH')

    def test_missing_reference_rejected(self):
        receipt = build_probe_count_receipt(_make_probes(2), phase='probe', epoch=1, build='b1')
        rb = readback_count_digest(receipt, None)
        self.assertFalse(rb['positive'])
        self.assertEqual(rb['reason'], 'EXPECTED_REFERENCE_MISSING')

    def test_invalid_reference_rejected(self):
        receipt = build_probe_count_receipt(_make_probes(2), phase='probe', epoch=1, build='b1')
        rb = readback_count_digest(receipt, 'not_hex')
        self.assertFalse(rb['positive'])
        self.assertEqual(rb['reason'], 'EXPECTED_REFERENCE_INVALID')

    def test_unknown_phase_raises(self):
        with self.assertRaises(ValueError):
            build_probe_count_receipt([], phase='bogus', epoch=1, build='b1')

    def test_non_refused_probe_raises(self):
        with self.assertRaises(ValueError):
            build_probe_count_receipt([{'outcome': 'passed'}], phase='probe', epoch=1, build='b1')

    def test_zero_fill_detected(self):
        receipt = build_probe_count_receipt([], phase='probe', epoch=1, build='b1')
        m06 = dict(positive=True, phase='probe', count=4)
        result = handoff_to_review(receipt, m06)
        self.assertFalse(result['valid'])
        self.assertIn('ZERO_FILL_DETECTED', result['errors'])
        self.assertIn('COUNT_MISMATCH', result['errors'])


if __name__ == '__main__':
    unittest.main()
