import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m06_probe_phase_receipt_digest_handoff import (
    probe_phase_receipt, probe_phase_digest, probe_phase_readback, probe_phase_handoff,
)

_FIX = dict(family='alpha', epoch=1, build='b0', exact_counts={'unseen': 9, 'negative': 6})


class TestNominal(unittest.TestCase):
    def test_receipt_has_sha256(self):
        r = probe_phase_receipt(**_FIX)
        self.assertEqual(len(r['receipt_sha256']), 64)

    def test_digest_extraction(self):
        r = probe_phase_receipt(**_FIX)
        self.assertEqual(probe_phase_digest(r), r['receipt_sha256'])

    def test_readback_positive(self):
        r = probe_phase_receipt(**_FIX)
        d = probe_phase_digest(r)
        res = probe_phase_readback(r, d)
        self.assertTrue(res['positive'])
        self.assertIsNone(res['reason'])
        self.assertTrue(res['identity_match'])

    def test_handoff_convenience(self):
        h = probe_phase_handoff(**_FIX)
        self.assertTrue(h['readback']['positive'])
        self.assertEqual(h['readback']['exact_counts'], {'unseen': 9, 'negative': 6})


class TestBoundary(unittest.TestCase):
    def test_zero_counts(self):
        r = probe_phase_receipt('z', epoch=0, build='b', exact_counts={'k': 0})
        d = probe_phase_digest(r)
        res = probe_phase_readback(r, d)
        self.assertTrue(res['positive'])

    def test_single_key(self):
        r = probe_phase_receipt('s', epoch=2, build='b', exact_counts={'only': 42})
        self.assertTrue(probe_phase_readback(r, probe_phase_digest(r))['positive'])

    def test_large_seq(self):
        r = probe_phase_receipt('x', epoch=0, build='b', exact_counts={'a': 1}, seq=10**9)
        self.assertTrue(probe_phase_readback(r, probe_phase_digest(r))['positive'])


class TestNegative(unittest.TestCase):
    def test_mismatched_digest_blocks(self):
        r = probe_phase_receipt(**_FIX)
        res = probe_phase_readback(r, 'a' * 64)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'EXPECTED_REFERENCE_DIFFERENT')

    def test_missing_expected_blocks(self):
        r = probe_phase_receipt(**_FIX)
        res = probe_phase_readback(r, None)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'EXPECTED_REFERENCE_MISSING')

    def test_empty_expected_blocks(self):
        r = probe_phase_receipt(**_FIX)
        res = probe_phase_readback(r, '')
        self.assertFalse(res['positive'])

    def test_invalid_format_blocks(self):
        r = probe_phase_receipt(**_FIX)
        res = probe_phase_readback(r, 'not_hex')
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'EXPECTED_REFERENCE_INVALID')

    def test_altered_receipt_blocks(self):
        r = probe_phase_receipt(**_FIX)
        d = probe_phase_digest(r)
        r['exact_counts']['unseen'] = 99
        res = probe_phase_readback(r, d)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'RECEIPT_INTEGRITY_DRIFT')

    def test_empty_counts_raises(self):
        with self.assertRaises(ValueError):
            probe_phase_receipt('a', epoch=1, build='b', exact_counts={})

    def test_negative_count_raises(self):
        with self.assertRaises(ValueError):
            probe_phase_receipt('a', epoch=1, build='b', exact_counts={'x': -1})


if __name__ == '__main__':
    unittest.main()
