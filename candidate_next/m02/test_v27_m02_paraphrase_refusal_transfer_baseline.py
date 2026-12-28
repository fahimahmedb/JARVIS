"""Tests for v27 paraphrase refusal transfer baseline exact counts."""

import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_paraphrase_refusal_transfer_baseline as mod


class TestCanonicalBaseline(unittest.TestCase):
    def test_nominal(self):
        b = mod.canonical_baseline('F02', epoch=1, build='x', refusal_counts={'train': 3, 'use': 1})
        self.assertEqual(b['total'], 4)
        self.assertEqual(b['family'], 'F02')
        self.assertEqual(b['refusal_counts']['train'], 3)

    def test_missing_phase_raises(self):
        with self.assertRaises(ValueError):
            mod.canonical_baseline('F02', epoch=1, build='x', refusal_counts={'train': 1})

    def test_empty_family_raises(self):
        with self.assertRaises(ValueError):
            mod.canonical_baseline('', epoch=1, build='x', refusal_counts={'train': 0, 'use': 0})

    def test_negative_count_raises(self):
        with self.assertRaises(ValueError):
            mod.canonical_baseline('F02', epoch=1, build='x', refusal_counts={'train': -1, 'use': 0})


class TestParaphraseEntry(unittest.TestCase):
    def test_nominal(self):
        p = mod.paraphrase_entry('p1', 'hello world', refusal_phase='train', refusal_count=3)
        self.assertEqual(p['paraphrase_id'], 'p1')
        self.assertEqual(p['refusal_count'], 3)
        self.assertEqual(p['refusal_phase'], 'train')

    def test_bad_phase_raises(self):
        with self.assertRaises(ValueError):
            mod.paraphrase_entry('p1', 'text', refusal_phase='invalid')

    def test_empty_id_raises(self):
        with self.assertRaises(ValueError):
            mod.paraphrase_entry('', 'text')

    def test_negative_count_raises(self):
        with self.assertRaises(ValueError):
            mod.paraphrase_entry('p1', 'text', refusal_count=-1)


class TestCompareTransfer(unittest.TestCase):
    def setUp(self):
        self.baseline = mod.canonical_baseline('F02', epoch=1, build='x', refusal_counts={'train': 3, 'use': 1})

    def test_nominal_exact_match(self):
        paraphrases = [mod.paraphrase_entry('p1', 'variant text', refusal_phase='train', refusal_count=3)]
        result = mod.compare_transfer(self.baseline, paraphrases)
        self.assertTrue(result['all_exact'])
        self.assertEqual(result['results'][0]['delta'], 0)

    def test_delta_nonzero_when_count_differs(self):
        paraphrases = [mod.paraphrase_entry('p1', 'variant', refusal_phase='train', refusal_count=5)]
        result = mod.compare_transfer(self.baseline, paraphrases)
        self.assertFalse(result['all_exact'])
        self.assertEqual(result['results'][0]['delta'], 2)

    def test_phase_mismatch_fails_exact(self):
        """A paraphrase that changes refusal phase must fail exact-count comparison."""
        paraphrases = [mod.paraphrase_entry('p1', 'variant', refusal_phase='use', refusal_count=3)]
        result = mod.compare_transfer(self.baseline, paraphrases)
        self.assertFalse(result['all_exact'])
        self.assertTrue(result['results'][0]['phase_mismatch'])

    def test_empty_paraphrases_raises(self):
        with self.assertRaises(ValueError):
            mod.compare_transfer(self.baseline, [])

    def test_malformed_paraphrase_records_error(self):
        paraphrases = [{'schema': 'wrong'}]
        result = mod.compare_transfer(self.baseline, paraphrases)
        self.assertIn('PARAPHRASE_MALFORMED', result['errors'])


class TestEvaluateExactTransfer(unittest.TestCase):
    def setUp(self):
        self.baseline = mod.canonical_baseline('F02', epoch=1, build='x', refusal_counts={'train': 2, 'use': 0})

    def test_pass_nominal(self):
        p = [mod.paraphrase_entry('p1', 'ok', refusal_phase='train', refusal_count=2)]
        result = mod.evaluate_exact_transfer(self.baseline, p)
        self.assertTrue(result['pass'])

    def test_absent_baseline_raises_not_zero_pass(self):
        """An absent paraphrase baseline must not be treated as a zero-count pass."""
        with self.assertRaises(ValueError):
            mod.evaluate_exact_transfer(None, [])

    def test_count_mismatch_fails(self):
        p = [mod.paraphrase_entry('p1', 'ok', refusal_phase='train', refusal_count=7)]
        result = mod.evaluate_exact_transfer(self.baseline, p)
        self.assertFalse(result['pass'])
        self.assertEqual(result['reason'], 'count_or_phase_mismatch')

    def test_phase_change_fails(self):
        p = [mod.paraphrase_entry('p1', 'ok', refusal_phase='use', refusal_count=2)]
        result = mod.evaluate_exact_transfer(self.baseline, p)
        self.assertFalse(result['pass'])


if __name__ == '__main__':
    unittest.main()
