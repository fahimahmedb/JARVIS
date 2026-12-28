#!/usr/bin/env python3
"""Substantive positive/negative tests: non-contiguous interval coverage."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import owner_1227h_resource_interval_noncontiguous_coverage as cand  # noqa: E402


def contiguous(t, usage, read=None, device='8:0'):
    counters = {'usage_usec': usage, 'throttled_usec': 0}
    if read is not None:
        counters['read_bytes_by_device'] = {device: read}
        counters['read_bytes_known_by_device'] = {device: read}
    return (t, counters)


def changed_device_set(t, usage):
    """Same scalar counters, device set differs: identity not established."""
    return (t, {'usage_usec': usage, 'throttled_usec': 0,
                'read_bytes_by_device': {'8:16': 4242},
                'read_bytes_known_by_device': {'8:16': 4242}})


class PositiveThreeSpacedObservations(unittest.TestCase):
    def setUp(self):
        # three spaced observations: 1s..3s contiguous, 3s..10s with a gap
        self.obs = [contiguous(1_000_000_000, 1000, read=500),
                    contiguous(3_000_000_000, 4000, read=900),
                    changed_device_set(10_000_000_000, 9000)]
        self.rep = cand.report(self.obs)

    def test_window_is_first_to_last_observation(self):
        self.assertEqual(self.rep['window_duration_ns'], 9_000_000_000)

    def test_covered_is_only_the_contiguous_step(self):
        self.assertEqual(self.rep['covered_duration_ns'], 2_000_000_000)
        self.assertFalse(self.rep['covered'])
        self.assertEqual(self.rep['gap_duration_ns'], 7_000_000_000)
        self.assertEqual(
            self.rep['covered_duration_ns'] + self.rep['gap_duration_ns'],
            self.rep['window_duration_ns'])

    def test_step_detail_distinguishes_covered_and_gap(self):
        first, second = self.rep['steps']
        self.assertFalse(first['gap'])
        self.assertEqual(first['usage_usec'], 3000)
        self.assertEqual(first['read_bytes'], 400)
        self.assertTrue(second['gap'])
        self.assertEqual(second['elapsed_ns'], 7_000_000_000)
        self.assertEqual(self.rep['gap_spans'][0]['gap_ns'], 7_000_000_000)

    def test_gap_is_unknown_not_interpolated(self):
        second = self.rep['steps'][1]
        self.assertIsNone(second['usage_usec'])
        self.assertIsNone(second['read_bytes'])
        # the endpoint values are never mixed into a fabricated delta
        self.assertNotIn(5000, [v for v in second.values() if isinstance(v, int)])

    def test_markdown_reports_unknown_and_never_zero_for_gap(self):
        text = cand.markdown(self.rep)
        self.assertIn('UNKNOWN', text)
        self.assertIn('qualified = false', text)
        self.assertIn('| 1 | 7.000000 | yes | UNKNOWN | UNKNOWN |', text)

    def test_cli_runs_offline_without_network(self):
        import io
        import contextlib
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            code = cand.main([])
        self.assertEqual(code, 0)
        self.assertIn('M01', buf.getvalue())
        self.assertIn('9.000000', buf.getvalue())


class PositiveFullyContiguousThreeObservations(unittest.TestCase):
    def test_covered_equals_window(self):
        obs = [contiguous(0, 100, read=10),
               contiguous(1_000_000_000, 210, read=60),
               contiguous(4_000_000_000, 900, read=260)]
        rep = cand.report(obs)
        self.assertEqual(rep['window_duration_ns'], 4_000_000_000)
        self.assertEqual(rep['covered_duration_ns'], 4_000_000_000)
        self.assertEqual(rep['gap_duration_ns'], 0)
        self.assertTrue(rep['covered'])
        self.assertEqual(rep['steps'][1]['usage_usec'], 690)
        self.assertEqual(rep['steps'][1]['read_bytes'], 200)
        self.assertEqual(rep['gap_spans'], [])

    def test_missing_counter_is_unknown_not_zero(self):
        a = (0, {'usage_usec': 5})
        b = (2_000_000_000, {'usage_usec': 9})
        rep = cand.report([a, b])
        step = rep['steps'][0]
        self.assertEqual(step['usage_usec'], 4)
        self.assertIsNone(step['throttled_usec'])
        self.assertIsNone(step['read_bytes'])
        self.assertFalse(step['gap'])

    def test_minimum_gap_marks_span_without_dropping_window(self):
        obs = [contiguous(0, 1), contiguous(1_000_000, 2),
               contiguous(6_000_000_000, 3)]
        rep = cand.report(obs, minimum_gap_ns=1_000_000)
        self.assertFalse(rep['covered'])
        self.assertEqual(rep['covered_duration_ns'], 1_000_000)
        self.assertEqual(rep['gap_duration_ns'], 5_999_000_000)


class ContractReuse(unittest.TestCase):
    def test_cumulative_keys_match_versioned_tool(self):
        repo = HERE.resolve().parents[1]
        tool = repo / 'tools' / 'm01_resource_report.py'
        self.assertTrue(tool.exists(),
                        'versioned interface tools/m01_resource_report.py '
                        'must be present for contract-reuse qualification')
        import importlib.util
        spec = importlib.util.spec_from_file_location('_vtool', tool)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(cand.CUMULATIVE_KEYS, mod.CUMULATIVE_KEYS)

    def test_contiguous_step_matches_versioned_interval(self):
        obs = [contiguous(0, 10, read=1), contiguous(5_000_000_000, 70, read=11)]
        rep = cand.report(obs)
        expected = cand._interval(obs[0], obs[1], read_contiguous=True)
        for key, value in expected.items():
            self.assertEqual(rep['steps'][0][key], value)


class NegativeRefusals(unittest.TestCase):
    def test_future_observation_refused_never_current(self):
        obs = [contiguous(0, 1), contiguous(1_000_000_000, 2),
               contiguous(9_000_000_000, 3)]
        with self.assertRaises(cand.Refusal) as ctx:
            cand.report(obs, now=2_000_000_000)
        self.assertEqual(str(ctx.exception), 'FUTURE_OBSERVATION')
        with self.assertRaises(cand.Refusal):
            cand.report(obs, now=8_999_999_999)

    def test_future_observation_at_boundary_accepted(self):
        obs = [contiguous(0, 1), contiguous(1_000_000_000, 2)]
        rep = cand.report(obs, now=1_000_000_000)
        self.assertTrue(rep['covered'])

    def test_decreasing_cumulative_counter_refused(self):
        obs = [contiguous(0, 100), contiguous(1_000_000_000, 40)]
        with self.assertRaises(cand.Refusal) as ctx:
            cand.report(obs)
        self.assertTrue(str(ctx.exception).startswith('COUNTER_DISCONTINUITY'))

    def test_decreasing_device_counter_across_uneven_sets_is_gap_not_negative(self):
        obs = [contiguous(0, 10, read=100),
               (2_000_000_000, {'usage_usec': 20,
                                 'read_bytes_by_device': {'8:0': 10},
                                 'read_bytes_known_by_device': {'8:0': 10}})]
        rep = cand.report(obs)
        self.assertTrue(rep['steps'][0]['gap'])
        self.assertIsNone(rep['steps'][0]['read_bytes'])

    def test_nonincreasing_timestamps_refused(self):
        with self.assertRaises(cand.Refusal) as ctx:
            cand.report([contiguous(5_000_000, 1), contiguous(5_000_000, 2)])
        self.assertEqual(str(ctx.exception), 'NONINCREASING_OBSERVATION')

    def test_single_observation_refused(self):
        with self.assertRaises(cand.Refusal) as ctx:
            cand.report([contiguous(0, 1)])
        self.assertEqual(str(ctx.exception), 'NEED_AT_LEAST_TWO_OBSERVATIONS')

    def test_empty_and_malformed_input_refused(self):
        for bad in ([], [], [[]], [(0, {})], [(0, {}, 1)], 'nope',
                    [(0, {'usage_usec': 1}), ('x', {'usage_usec': 2})]):
            with self.assertRaises(cand.Refusal):
                cand.report(bad)

    def test_string_counter_refused(self):
        obs = [(0, {'usage_usec': 'ten'}), (1_000_000_000, {'usage_usec': 11})]
        with self.assertRaises(cand.Refusal):
            cand.report(obs)

    def test_coverage_never_exceeds_window(self):
        for obs in (
            [contiguous(0, 1), contiguous(1_000_000_000, 2)],
            [contiguous(0, 1), contiguous(3_000_000_000, 2),
             changed_device_set(8_000_000_000, 3)],
            [contiguous(0, 1, read=7),
             (2_000_000_000, {'usage_usec': 2,
                               'read_bytes_by_device': {'8:0': 1}})],
        ):
            rep = cand.report(obs)
            self.assertLessEqual(rep['covered_duration_ns'],
                                 rep['window_duration_ns'])
            self.assertEqual(rep['covered_duration_ns'] + rep['gap_duration_ns'],
                             rep['window_duration_ns'])


class NoFalseQualification(unittest.TestCase):
    def test_report_never_claims_qualification(self):
        rep = cand.report([contiguous(0, 1), contiguous(1_000_000_000, 2)])
        self.assertFalse(rep['qualified'])
        self.assertEqual(rep['scope'], 'local_candidate_interval_report')


if __name__ == '__main__':
    unittest.main()
