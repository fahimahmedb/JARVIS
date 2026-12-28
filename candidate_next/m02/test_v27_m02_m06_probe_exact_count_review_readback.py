import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m06_probe_exact_count_review_readback import (
    build_exact_count_receipt, build_review_readback_context, readback_with_count_guard,
)


def _m02_train():
    return {'receipt_id': 'train:alpha:L1', 'phase': 'train', 'family': 'alpha',
            'epoch': 1, 'build': 'b1', 'seq': 0, 'lesson_tid': 'L1', 'program': 'P',
            'model_calls': 0, 'control': None, 'points': [], 'retirement': None}


def _m02_use():
    return {'receipt_id': 'use:alpha:L1', 'phase': 'use', 'family': 'alpha',
            'epoch': 1, 'build': 'b1', 'seq': 1, 'lesson_tid': 'L1', 'program': 'P',
            'model_calls': 0, 'control': None,
            'points': [{'x': 1, 'y': 2, 'tid': 'p1'}, {'x': 3, 'y': 4, 'tid': 'p2'}],
            'retirement': {'tid': 'R1', 'retired': True}}


def _review(digest='a' * 64):
    return {'review_sha256': digest, 'status': 'OK', 'project': 'J', 'task_id': 'T',
            'attempt_id': 'A', 'generation': 1, 'envelope_sha256': 'e' * 64,
            'compatibility_sha256': 'c' * 64, 'profiled_fence_sha256': 'f' * 64,
            'profiled_handoff_sha256': 'h' * 64, 'subject_commit': 'c' * 40,
            'all_cited': True, 'claim': 'none', 'task_finish': 'NOT_EXECUTED', 'paths': []}


class TestBuildExactCount(unittest.TestCase):
    def test_train(self):
        r = build_exact_count_receipt(_m02_train())
        self.assertEqual(r['counts']['model_calls'], 0)
        self.assertEqual(r['counts']['seq'], 0)
        self.assertEqual(r['counts']['points_count'], 0)
        self.assertEqual(r['counts']['retirement_present'], 0)
        self.assertEqual(r['phase'], 'train')

    def test_use(self):
        r = build_exact_count_receipt(_m02_use())
        self.assertEqual(r['counts']['points_count'], 2)
        self.assertEqual(r['counts']['retirement_present'], 1)

    def test_missing_phase_raises(self):
        with self.assertRaises(ValueError):
            build_exact_count_receipt({'phase': 'bad', 'family': 'x', 'lesson_tid': 'L'})

    def test_missing_count_field_raises(self):
        d = _m02_train()
        del d['model_calls']
        with self.assertRaises(KeyError):
            build_exact_count_receipt(d)

    def test_non_int_count_raises(self):
        d = _m02_train()
        d['seq'] = 'zero'
        with self.assertRaises(TypeError):
            build_exact_count_receipt(d)

    def test_non_dict_raises(self):
        with self.assertRaises(TypeError):
            build_exact_count_receipt(None)


class TestReadback(unittest.TestCase):
    def test_positive(self):
        ec = build_exact_count_receipt(_m02_train())
        rv = _review()
        res = readback_with_count_guard(rv, {}, rv['review_sha256'], ec)
        self.assertTrue(res['positive'])
        self.assertEqual(res['count_sha256'], ec['count_sha256'])

    def test_no_exact_count_rejected(self):
        rv = _review()
        res = readback_with_count_guard(rv, {}, rv['review_sha256'], None)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'NO_EXACT_COUNT_RECEIPT')

    def test_missing_reference_rejected(self):
        ec = build_exact_count_receipt(_m02_train())
        rv = _review()
        res = readback_with_count_guard(rv, {}, None, ec)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'EXPECTED_REFERENCE_INVALID')

    def test_different_reference_rejected(self):
        ec = build_exact_count_receipt(_m02_train())
        rv = _review()
        res = readback_with_count_guard(rv, {}, 'b' * 64, ec)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'EXPECTED_REFERENCE_DIFFERENT')

    def test_count_drift_rejected(self):
        ec = build_exact_count_receipt(_m02_train())
        ec['counts']['model_calls'] = 99
        rv = _review()
        res = readback_with_count_guard(rv, {}, rv['review_sha256'], ec)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'COUNT_IDENTITY_DRIFT')

    def test_malformed_review_rejected(self):
        ec = build_exact_count_receipt(_m02_train())
        res = build_review_readback_context(ec, {}, {}, 'a' * 64)
        self.assertFalse(res['positive'])
        self.assertEqual(res['reason'], 'REVIEW_RECEIPT_MALFORMED')


if __name__ == '__main__':
    unittest.main()
