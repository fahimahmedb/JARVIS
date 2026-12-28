"""Tests for the dated swap discontinuity projection (M01, OWNER 2026-12-27 F).

Positive coverage: three-way separation (zero / absent / reset) on synthetic
fixtures of the real ``collect_swap`` archive format, dating of every
observation, reuse of the versioned contract.
Negative coverage: no negative delta presented as a gain, no invented date,
no real system measurement, rejection of malformed or unordered archives.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner_1227f_resource_swap_reset_classification as cand  # noqa: E402

REPORT = cand.REPORT
CANDIDATE = Path(__file__).resolve().parent / 'owner_1227f_resource_swap_reset_classification.py'
REPO_ROOT = Path(__file__).resolve().parents[2]
UNIT = 'jarvis-m02-model-fixture.service'
_ABSENT = object()


def row(t=1, swap=_ABSENT, wall=None, invocation='a' * 32, peak=50, inode=42,
        swap_max='max'):
    """Synthetic fixture in the real m01-cgroup-snapshot-v1 probe format."""
    values = {'memory.peak': str(peak), 'memory.max': '100',
              'memory.current': '20', 'memory.events': 'max 0\noom 0\noom_kill 0',
              'memory.swap.max': swap_max}
    if swap is not _ABSENT:
        values['memory.swap.current'] = swap
    record = {'schema': 'm01-cgroup-snapshot-v1', 'unit': UNIT,
              'invocation_id': invocation, 'device': 32, 'inode': inode,
              'membership': '/system.slice/' + UNIT,
              'end_monotonic_ns': t, 'values': values}
    if wall is not None:
        record['end_wall_ns'] = wall
    return record


def legacy_row(t, swap=_ABSENT, invocation='a' * 32):
    """Synthetic fixture in the real pre-schema (legacy) probe format."""
    values = dict(row()['values'])
    if swap is not _ABSENT:
        values['memory.swap.current'] = swap
    return {'unit': UNIT,
            'properties': {'InvocationID': invocation,
                           'ControlGroup': '/system.slice/' + UNIT},
            'identity': [32, 42], 'monotonic_ns': t, 'cgroup': values}


def archive(*rows):
    return ('\n'.join(json.dumps(r) for r in rows) + '\n').encode()


def walk(value, path=()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from walk(item, path + (key,))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk(item, path + (index,))
    else:
        yield path, value


class SwapResetClassificationTests(unittest.TestCase):
    def test_zero_absent_value_separated_and_all_dated(self):
        rows = [row(t=1000, swap='0', wall=111),
                row(t=2000),
                row(t=3000, swap='4096', wall=333)]
        payload = cand.project(archive(*rows))
        self.assertFalse(payload['qualified'])
        self.assertFalse(payload['swap_projection']['qualified'])
        discontinuity = payload['runs'][0]['swap_discontinuity']
        observations = discontinuity['observations']
        self.assertEqual([o['value_state'] for o in observations],
                         ['OBSERVED_ZERO', 'COUNTER_ABSENT', 'OBSERVED_VALUE'])
        self.assertEqual([o['observed_at_monotonic_ns'] for o in observations],
                         [1000, 2000, 3000])
        self.assertEqual([o['observed_at_wall_ns'] for o in observations],
                         [111, None, 333])
        self.assertEqual([o['value_bytes'] for o in observations], [0, None, 4096])
        # Delta spans the absent sample between the two present ones: 4096-0.
        self.assertEqual([o['delta_bytes'] for o in observations], [None, None, 4096])
        self.assertEqual([o['continuity'] for o in observations],
                         ['NO_PRIOR_OBSERVATION', 'NOT_EVALUABLE_COUNTER_ABSENT',
                          'CONTINUOUS'])
        self.assertEqual(discontinuity['value_state_counts'],
                         {'OBSERVED_ZERO': 1, 'COUNTER_ABSENT': 1,
                          'OBSERVED_VALUE': 1})
        self.assertEqual(discontinuity['reset_count'], 0)
        self.assertEqual(discontinuity['reset_events'], [])

    def test_explicit_null_counter_is_absent_not_zero(self):
        payload = cand.project(archive(row(t=10, swap=None), row(t=20, swap='0')))
        observations = payload['runs'][0]['swap_discontinuity']['observations']
        self.assertEqual([o['value_state'] for o in observations],
                         ['COUNTER_ABSENT', 'OBSERVED_ZERO'])
        self.assertIsNone(observations[0]['value_bytes'])
        self.assertEqual(observations[0]['continuity'],
                         'NOT_EVALUABLE_COUNTER_ABSENT')

    def test_reset_is_dated_on_observation_without_negative_delta(self):
        payload = cand.project(archive(row(t=10, swap='8192'),
                                       row(t=20, swap='4096')))
        run = payload['runs'][0]
        discontinuity = run['swap_discontinuity']
        first, second = discontinuity['observations']
        self.assertEqual(first['continuity'], 'NO_PRIOR_OBSERVATION')
        self.assertEqual(second['continuity'], 'COUNTER_RESET_OBSERVED')
        self.assertIsNone(second['delta_bytes'])
        self.assertEqual(discontinuity['continuity_counts'],
                         {'NO_PRIOR_OBSERVATION': 1,
                          'COUNTER_RESET_OBSERVED': 1})
        self.assertEqual(discontinuity['reset_count'], 1)
        event, = discontinuity['reset_events']
        self.assertEqual(event['observed_at_monotonic_ns'], 20)
        self.assertEqual(event['previous_observed_at_monotonic_ns'], 10)
        self.assertEqual(event['previous_value_bytes'], 8192)
        self.assertEqual(event['value_bytes'], 4096)
        self.assertIsNone(event['delta_bytes'])
        self.assertEqual(event['reset_date'], 'NOT_ESTABLISHED_IN_ARCHIVE')
        self.assertIsNone(second['observed_at_wall_ns'])
        # The versioned collect_swap summary is preserved untouched.
        self.assertEqual(run['swap_observations']['max_sampled_current_bytes'],
                         8192)

    def test_positive_after_zero_is_continuous_and_zero_after_positive_is_both(self):
        payload = cand.project(archive(row(t=10, swap='0'), row(t=20, swap='4096'),
                                       row(t=30, swap='0')))
        discontinuity = payload['runs'][0]['swap_discontinuity']
        observations = discontinuity['observations']
        self.assertEqual([o['continuity'] for o in observations],
                         ['NO_PRIOR_OBSERVATION', 'CONTINUOUS',
                          'COUNTER_RESET_OBSERVED'])
        self.assertEqual(observations[1]['delta_bytes'], 4096)
        # A reset landing on zero keeps both classifications visible.
        self.assertEqual(observations[2]['value_state'], 'OBSERVED_ZERO')
        self.assertEqual(observations[2]['continuity'], 'COUNTER_RESET_OBSERVED')
        self.assertIsNone(observations[2]['delta_bytes'])
        self.assertEqual(discontinuity['reset_count'], 1)

    def test_absent_gap_does_not_erase_discontinuity_or_invent_dates(self):
        payload = cand.project(archive(row(t=100, swap='1000'),
                                       row(t=200),
                                       row(t=300, swap='500')))
        discontinuity = payload['runs'][0]['swap_discontinuity']
        observations = discontinuity['observations']
        self.assertEqual(observations[1]['continuity'],
                         'NOT_EVALUABLE_COUNTER_ABSENT')
        self.assertEqual(observations[2]['continuity'], 'COUNTER_RESET_OBSERVED')
        self.assertIsNone(observations[2]['delta_bytes'])
        event, = discontinuity['reset_events']
        self.assertEqual(event['observed_at_monotonic_ns'], 300)
        # The previous *present* observation is referenced, not the gap.
        self.assertEqual(event['previous_observed_at_monotonic_ns'], 100)
        self.assertEqual(event['reset_date'], 'NOT_ESTABLISHED_IN_ARCHIVE')

    def test_absent_then_zero_invents_no_reset(self):
        payload = cand.project(archive(row(t=10), row(t=20, swap='0')))
        discontinuity = payload['runs'][0]['swap_discontinuity']
        observations = discontinuity['observations']
        self.assertEqual(observations[0]['value_state'], 'COUNTER_ABSENT')
        self.assertEqual(observations[1]['value_state'], 'OBSERVED_ZERO')
        self.assertEqual(observations[1]['continuity'], 'NO_PRIOR_OBSERVATION')
        self.assertEqual(discontinuity['reset_count'], 0)
        self.assertEqual(discontinuity['reset_events'], [])

    def test_alternating_resets_keep_each_observation_date(self):
        payload = cand.project(archive(row(t=10, swap='8192'),
                                       row(t=20, swap='4096'),
                                       row(t=30, swap='8192'),
                                       row(t=40, swap='1024')))
        discontinuity = payload['runs'][0]['swap_discontinuity']
        self.assertEqual([o['continuity'] for o in discontinuity['observations']],
                         ['NO_PRIOR_OBSERVATION', 'COUNTER_RESET_OBSERVED',
                          'CONTINUOUS', 'COUNTER_RESET_OBSERVED'])
        self.assertEqual([o['delta_bytes'] for o in discontinuity['observations']],
                         [None, None, 4096, None])
        self.assertEqual([e['observed_at_monotonic_ns']
                          for e in discontinuity['reset_events']], [20, 40])
        self.assertEqual(discontinuity['reset_count'], 2)

    def test_legacy_format_uses_its_own_source_date(self):
        payload = cand.project(archive(legacy_row(5, swap='100'),
                                       legacy_row(9, swap='25')))
        discontinuity = payload['runs'][0]['swap_discontinuity']
        self.assertEqual([o['observed_at_monotonic_ns']
                          for o in discontinuity['observations']], [5, 9])
        event, = discontinuity['reset_events']
        self.assertEqual(event['observed_at_monotonic_ns'], 9)
        self.assertEqual(event['previous_observed_at_monotonic_ns'], 5)
        self.assertIsNone(discontinuity['observations'][0]['observed_at_wall_ns'])

    def test_every_date_comes_from_a_source_line(self):
        rows = [row(t=10, swap='0', wall=1000), row(t=20),
                row(t=30, swap='7000'), row(t=40, swap='100', wall=4000)]
        payload = cand.project(archive(*rows))
        source_monotonic = {r['end_monotonic_ns'] for r in rows}
        source_wall = {r['end_wall_ns'] for r in rows if 'end_wall_ns' in r}
        seen = []
        for run in payload['runs']:
            for observation in run['swap_discontinuity']['observations']:
                self.assertIn(observation['observed_at_monotonic_ns'],
                              source_monotonic)
                if observation['observed_at_wall_ns'] is not None:
                    self.assertIn(observation['observed_at_wall_ns'], source_wall)
                seen.append(observation['observed_at_monotonic_ns'])
        self.assertEqual(seen, [10, 20, 30, 40])
        event, = payload['runs'][0]['swap_discontinuity']['reset_events']
        self.assertIn(event['observed_at_monotonic_ns'], source_monotonic)
        self.assertIn(event['previous_observed_at_monotonic_ns'], source_monotonic)
        self.assertEqual(event['observed_at_monotonic_ns'], 40)
        self.assertEqual(event['previous_observed_at_monotonic_ns'], 30)

    def test_versioned_report_reused_not_reinvented(self):
        rows = [row(t=10, swap='0'), row(t=20), row(t=30, swap='4096')]
        mine = cand.project(archive(*rows))
        theirs = REPORT.summarize(archive(*rows))
        # Core versioned report untouched.
        self.assertEqual(mine['scope'], theirs['scope'])
        self.assertEqual(mine['qualified'], theirs['qualified'])
        self.assertEqual(
            [{k: v for k, v in run.items() if k != 'swap_discontinuity'}
             for run in mine['runs']], theirs['runs'])
        # collect_swap summary contract identical.
        self.assertEqual(mine['runs'][0]['swap_observations'],
                         theirs['runs'][0]['swap_observations'])
        # Value axis extracted by the versioned metrics() contract.
        expected = [REPORT.metrics(r['values']).get('swap_current_bytes')
                    for r in rows]
        self.assertEqual([o['value_bytes'] for o in
                          mine['runs'][0]['swap_discontinuity']['observations']],
                         expected)
        self.assertEqual(expected, [0, None, 4096])
        # Markdown of the versioned report is preserved as prefix.
        self.assertTrue(cand.markdown(mine).startswith(REPORT.markdown(theirs)))

    def test_markdown_dates_reset_and_flags_qualification(self):
        payload = cand.project(archive(row(t=10, swap='8192'),
                                        row(t=20, swap='4096'),
                                        row(t=30)))
        text = cand.markdown(payload)
        self.assertIn('COUNTER_RESET_OBSERVED', text)
        self.assertIn('NOT_ESTABLISHED_IN_ARCHIVE', text)
        self.assertIn('COUNTER_ABSENT', text)
        self.assertIn('| 20 |', text)
        self.assertIn('UNKNOWN', text)
        # No pipe-delimited negative number: a decrease is never a negative delta.
        self.assertNotRegex(text, r'\|\s*-\d')
        self.assertIn("ne peut être négatif", text)
        self.assertEqual(text.splitlines()[-1], 'qualified = false')
        self.assertIn('qualified = false', REPORT.markdown(payload))

    def test_output_contains_no_negative_value_and_no_gain_key(self):
        rows = [row(t=10, swap='8192'), row(t=20), row(t=30, swap='0'),
                row(t=40, swap='4096')]
        payload = cand.project(archive(*rows))
        for path, value in walk(payload):
            key = path[-1] if path else ''
            if isinstance(key, str):
                self.assertNotIn('gain', key.lower())
                if 'delta' in key and isinstance(value, (int, float)) \
                        and not isinstance(value, bool):
                    self.assertGreaterEqual(value, 0, path)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                self.assertGreaterEqual(value, 0, (path, value))

    def test_rejections_reuse_versioned_contract(self):
        cases = {
            'empty archive': b'',
            'duplicate json key': b'{"unit":1,"unit":2}\n',
            'not json': b'not-json\n',
            'foreign unit': archive(dict(row(), unit='other.service')),
            'malformed swap current': archive(row(t=10, swap='max')),
            'negative swap current': archive(row(t=10, swap=-1)),
            'malformed swap limit': archive(row(t=10, swap='0', swap_max='bad')),
            'unordered dates': archive(row(t=10, swap='1'), row(t=10, swap='2')),
            'decreasing dates': archive(row(t=20, swap='1'), row(t=10, swap='2')),
            'identity change': archive(row(t=10, swap='1'), row(t=20, swap='2', inode=43)),
            'invalid wall date': archive(row(t=10, swap='0', wall='not-a-date')),
            'non bytes input': 'not-bytes',
        }
        for name, raw in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                cand.project(raw)

    def test_oversized_archive_refused_before_parsing(self):
        with self.assertRaises(ValueError):
            cand.project(b'x' * (REPORT.MAX_BYTES + 1))

    def test_no_real_measurement_in_candidate_source(self):
        source = CANDIDATE.read_text(encoding='utf-8')
        for token in ('socket', 'subprocess', 'urllib', 'requests', 'http://',
                      'https://', '/sys/', 'fs/cgroup', 'psutil', 'popen',
                      'import os'):
            self.assertNotIn(token, source)
        # Qualification can only be asserted as false by this candidate.
        self.assertIn("'qualified': False", source)
        self.assertNotIn("'qualified': True", source)

    def test_cli_executes_offline_on_given_file_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / 'fixture.jsonl'
            fixture.write_bytes(archive(row(t=10, swap='4096'),
                                         row(t=20, swap='1024'),
                                         row(t=30)))
            done = subprocess.run(
                [sys.executable, str(CANDIDATE), str(fixture), '--json'],
                capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT))
            self.assertEqual(done.returncode, 0, done.stderr)
            payload = json.loads(done.stdout)
            self.assertFalse(payload['qualified'])
            event, = payload['runs'][0]['swap_discontinuity']['reset_events']
            self.assertEqual(event['observed_at_monotonic_ns'], 20)
            self.assertIsNone(event['delta_bytes'])
            rendered = subprocess.run(
                [sys.executable, str(CANDIDATE), str(fixture)],
                capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT))
            self.assertEqual(rendered.returncode, 0, rendered.stderr)
            self.assertIn('qualified = false', rendered.stdout)
            missing = subprocess.run(
                [sys.executable, str(CANDIDATE), str(Path(tmp) / 'absent.jsonl')],
                capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT))
            self.assertEqual(missing.returncode, 2)
            self.assertTrue(missing.stderr.startswith('BLOCK_ARCHIVE:'),
                            missing.stderr)
            self.assertEqual(missing.stdout, '')


if __name__ == '__main__':
    unittest.main()
