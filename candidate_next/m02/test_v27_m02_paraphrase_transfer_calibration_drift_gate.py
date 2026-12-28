import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_paraphrase_transfer_calibration_drift_gate import (
    canonical_counts, paraphrase_variant, drift_ratio, calibration_drift_gate,
    run_baseline_gate, DRIFT_BAND,
)


def mk(tid, outcome):
    return {'tid': tid, 'outcome': outcome, 'phase': 'probe'}


class TestCanonicalCounts(unittest.TestCase):
    def test_nominal(self):
        self.assertEqual(canonical_counts([mk('a', 'pass'), mk('b', 'fail')]),
                         {'pass': 1, 'fail': 1, 'total': 2})

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            canonical_counts([])

    def test_missing_outcome_raises(self):
        with self.assertRaises(KeyError):
            canonical_counts([{'tid': 'x'}])

    def test_unknown_outcome_raises(self):
        with self.assertRaises(ValueError):
            canonical_counts([{'outcome': 'maybe'}])


class TestParaphraseVariant(unittest.TestCase):
    def test_negate_flips(self):
        self.assertEqual(paraphrase_variant(mk('a', 'pass'), 'negate')['outcome'], 'fail')

    def test_identity_preserves(self):
        self.assertEqual(paraphrase_variant(mk('a', 'pass'), 'identity')['outcome'], 'pass')

    def test_swap_even_flips(self):
        self.assertEqual(paraphrase_variant(mk('a', 'pass'), 'swap', index=0)['outcome'], 'fail')

    def test_swap_odd_preserves(self):
        self.assertEqual(paraphrase_variant(mk('a', 'pass'), 'swap', index=1)['outcome'], 'pass')

    def test_unknown_raises(self):
        with self.assertRaises(ValueError):
            paraphrase_variant(mk('a', 'pass'), 'bogus')


class TestDriftRatio(unittest.TestCase):
    def test_zero_drift(self):
        c = {'pass': 2, 'fail': 2, 'total': 4}
        self.assertEqual(drift_ratio(c, c), 0.0)

    def test_full_drift(self):
        self.assertAlmostEqual(drift_ratio({'pass': 4, 'fail': 0, 'total': 4},
                                           {'pass': 0, 'fail': 4, 'total': 4}), 1.0)

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            drift_ratio({'pass': 0, 'fail': 0, 'total': 0}, {'pass': 1, 'fail': 0, 'total': 1})


class TestCalibrationDriftGate(unittest.TestCase):
    def test_identity_only_passes(self):
        receipts = [mk('t{}'.format(i), 'pass') for i in range(10)]
        self.assertTrue(calibration_drift_gate(receipts, transforms=['identity'])['gate_passed'])

    def test_negate_causes_drift(self):
        receipts = [mk('t{}'.format(i), 'pass') for i in range(10)]
        r = calibration_drift_gate(receipts, transforms=['negate'])
        self.assertFalse(r['gate_passed'])
        self.assertIsNotNone(r['results'][0]['failing_pair'])

    def test_swap_real_drift_within_band(self):
        receipts = [mk('t{}'.format(i), 'pass') for i in range(20)]
        r = calibration_drift_gate(receipts, transforms=['swap'], band=0.51)
        self.assertTrue(r['gate_passed'])

    def test_swap_real_drift_beyond_band(self):
        receipts = [mk('t{}'.format(i), 'pass') for i in range(20)]
        r = calibration_drift_gate(receipts, transforms=['swap'], band=0.15)
        self.assertFalse(r['gate_passed'])
        self.assertIsNotNone(r['results'][0]['failing_pair'])

    def test_boundary_exactly_band_no_drift(self):
        # 3 receipts: 2 pass 1 fail -> negate -> pass rate 1/3. drift = 1/3.
        receipts = [mk('t0', 'pass'), mk('t1', 'pass'), mk('t2', 'fail')]
        r = calibration_drift_gate(receipts, transforms=['negate'], band=1.0 / 3.0)
        self.assertAlmostEqual(r['results'][0]['drift_ratio'], 1.0 / 3.0)
        self.assertTrue(r['gate_passed'])

    def test_boundary_just_above_band(self):
        # drift = 1/3 ~= 0.3333; band 0.33 is strictly below -> drift reported.
        receipts = [mk('t0', 'pass'), mk('t1', 'pass'), mk('t2', 'fail')]
        r = calibration_drift_gate(receipts, transforms=['negate'], band=0.33)
        self.assertFalse(r['gate_passed'])
        self.assertIsNotNone(r['results'][0]['failing_pair'])

    def test_empty_raises_not_zero_pass(self):
        with self.assertRaises(ValueError):
            calibration_drift_gate([])


class TestRunBaselineGate(unittest.TestCase):
    def test_stable_baseline_passes(self):
        receipts = [mk('t{}'.format(i), 'pass') for i in range(10)]
        self.assertTrue(run_baseline_gate(receipts, paraphrase_sets={'identity': list(receipts)})['gate_passed'])

    def test_paraphrase_changes_decision_fails(self):
        receipts = [mk('t{}'.format(i), 'pass') for i in range(10)]
        para = [mk('t{}'.format(i), 'fail') for i in range(10)]
        r = run_baseline_gate(receipts, paraphrase_sets={'bad': para})
        self.assertFalse(r['gate_passed'])
        self.assertEqual(r['failures'][0]['set'], 'bad')

    def test_missing_counts_raises(self):
        with self.assertRaises(ValueError):
            run_baseline_gate([])


if __name__ == '__main__':
    unittest.main()
