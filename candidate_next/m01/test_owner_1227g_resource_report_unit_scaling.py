"""Paired tests for the M01 resource-report unit-scaling candidate.

Positive dimensions: exact same-dimension scaling, one explicit unit per
cell, sampled zero stays a real zero, coherent display overrides, and an
end-to-end render of the actual tools/m01_resource_report.py summarize()
contract (pinned by its versioned sha256).

Wiring: the candidate formatter is proven branchable through the
versioned render path — ``wire`` swaps it into the pinned module's
``markdown`` and the versioned ``main()`` itself emits the candidate
report, then ``restore`` reinstates the production formatter.

Non-regression: this file executes the existing versioned M01 suites
(tests/test_m01_resource_report.py, test_m01_cgroup_probe.py,
test_m01_accounting_cli.py) as subprocesses and surfaces their result
lines, so the candidate verification command also proves the existing
suites still pass.

Negative dimensions: missing data renders UNKNOWN and never a zero;
cross-dimension scale changes, unknown units, non-numeric or non-integer
quantities, malformed reports, a module without the report contract and
qualified promotion are refused.

DEV_CANDIDATE_ONLY: local fixture tests, not product qualification.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TOOL = REPO / 'tools' / 'm01_resource_report.py'
TOOL_SHA256 = '490cf505e5c1fe96e66e8448bdc1d3592f07d3f4b42077ee531b1ad2bced0b8b'

# Existing versioned suites around the report contract: their execution is
# part of this candidate's verification, rc=0 required.
EXISTING_SUITES = ('tests.test_m01_resource_report',
                   'tests.test_m01_cgroup_probe',
                   'tests.test_m01_accounting_cli')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_pinned_tool():
    # The versioned tool is part of the repo under test: its absence or
    # drift is a contract failure, never a tolerated condition.
    if not TOOL.is_file():
        raise AssertionError('versioned tool absent: ' + str(TOOL))
    observed = hashlib.sha256(TOOL.read_bytes()).hexdigest()
    if observed != TOOL_SHA256:
        raise AssertionError('versioned tool drifted from pinned sha256: ' + observed)
    return _load(TOOL, 'm01_resource_report_pinned')


units = _load(HERE / 'owner_1227g_resource_report_unit_scaling.py', 'm01_unit_scaling_candidate')


def run_full():
    return {
        'unit': 'jarvis-m02-model-test.service',
        'invocation_id': 'a' * 32,
        'samples': 3,
        'observed_peak_bytes': 2 * 1024 ** 2,
        'memory_max_bytes': 4 * 1024 ** 2,
        'remaining_bytes': 2 * 1024 ** 2,
        'events': {'max': 0, 'oom': 0, 'oom_kill': 0},
        'status': 'NO_LIMIT_EVENT_OBSERVED',
        'swap_observations': {'current_samples': 2, 'max_sampled_current_bytes': 0,
                              'limit_samples': 2, 'limits_observed': ['max', 1073741824]},
        'observed_interval': {'elapsed_ns': 2 * 10 ** 9, 'usage_usec': 1500000,
                              'throttled_usec': 250000, 'read_bytes': 5 * 2 ** 20,
                              'workingset_refault_file': 7, 'io_full_usec': 3000000},
    }


def run_missing():
    return {
        'unit': 'jarvis-m02-model-gap.service',
        'invocation_id': 'b' * 32,
        'samples': 1,
        'observed_peak_bytes': 1024 ** 2,
        'memory_max_bytes': 2 * 1024 ** 2,
        'remaining_bytes': 1024 ** 2,
        'events': {'max': 1, 'oom': 0, 'oom_kill': 0},
        'status': 'LIMIT_REACHED_OR_RECLAIM_OBSERVED',
        'swap_observations': {'current_samples': 0, 'max_sampled_current_bytes': None,
                              'limit_samples': 0, 'limits_observed': []},
        'observed_interval': None,
    }


def report():
    return {'scope': 'archived_partial_observations_only', 'qualified': False,
            'runs': [run_full(), run_missing()]}


class ConvertTests(unittest.TestCase):
    def test_same_dimension_scaling_exact(self):
        self.assertEqual(units.convert(1024, 'B', 'Kio'), 1.0)
        self.assertEqual(units.convert(2 ** 20, 'B', 'Mio'), 1.0)
        self.assertEqual(units.convert(3, 'Mio', 'B'), 3 * 1024 ** 2)
        self.assertEqual(units.convert(10 ** 9, 'ns', 's'), 1.0)
        self.assertEqual(units.convert(1500000, 'us', 's'), 1.5)
        self.assertEqual(units.convert(2, 's', 'ms'), 2000.0)

    def test_cross_dimension_scale_change_refused(self):
        for source, target in (('Mio', 's'), ('us', 'B'), ('B', 'n'), ('s', 'Kio'), ('n', 'B')):
            with self.subTest(source=source, target=target):
                with self.assertRaisesRegex(units.UnitError, 'inconsistent scale change'):
                    units.convert(1, source, target)

    def test_unknown_unit_refused(self):
        for source, target in (('MiB', 'B'), ('B', 'MiB'), ('octets', 'B'), ('', 's')):
            with self.subTest(source=source, target=target):
                with self.assertRaises(units.UnitError):
                    units.convert(1, source, target)

    def test_non_numeric_quantity_refused(self):
        for value in ('2048', None, True, float('nan'), float('inf'), [1]):
            with self.subTest(value=value):
                with self.assertRaises(units.UnitError):
                    units.convert(value, 'B', 'Kio')


class FormatTests(unittest.TestCase):
    def test_explicit_unit_on_every_value(self):
        self.assertEqual(units.format_quantity(2 ** 20, 'B', 'Mio'), '1.000 Mio')
        self.assertEqual(units.format_quantity(1024, 'B', 'Kio'), '1.000 Kio')
        self.assertEqual(units.format_quantity(2 * 10 ** 9, 'ns', 's'), '2.000 s')
        self.assertEqual(units.format_quantity(1500000, 'us', 's'), '1.500 s')
        self.assertEqual(units.format_quantity(3, 'Mio', 'Mio'), '3.000 Mio')

    def test_missing_is_unknown_never_zero(self):
        for unit, display in (('B', 'Mio'), ('ns', 's'), ('n', None)):
            with self.subTest(unit=unit):
                rendered = units.format_quantity(None, unit, display)
                self.assertEqual(rendered, units.UNKNOWN)
                self.assertNotIn('0', rendered)

    def test_counts_are_integers(self):
        self.assertEqual(units.format_quantity(7, 'n'), '7')
        for value in (2.5, True, '7'):
            with self.subTest(value=value):
                with self.assertRaises(units.UnitError):
                    units.format_quantity(value, 'n')

    def test_incoherent_override_not_hidden_by_unknown(self):
        # Even for a missing value, an inconsistent display scale is refused.
        with self.assertRaisesRegex(units.UnitError, 'inconsistent scale change'):
            units.format_quantity(None, 'B', 's')
        with self.assertRaises(units.UnitError):
            units.format_quantity(None, 'B', 'MiB')

    def test_precision_validated(self):
        self.assertEqual(units.format_quantity(2 ** 20, 'B', 'Mio', precision=0), '1 Mio')
        for precision in (-1, 13, True, 2.0):
            with self.subTest(precision=precision):
                with self.assertRaises(units.UnitError):
                    units.format_quantity(None, 'B', 'Mio', precision=precision)


class RenderTests(unittest.TestCase):
    def test_markdown_tables_are_structured(self):
        rendered = units.render_markdown(report())
        group = []
        tables = []
        for line in rendered.splitlines() + ['']:
            if line.startswith('|'):
                group.append(line)
            elif group:
                tables.append(group)
                group = []
        self.assertEqual(len(tables), 3)
        for table in tables:
            widths = {row.count('|') for row in table}
            self.assertEqual(len(widths), 1, table)

    def test_values_render_with_explicit_units(self):
        rendered = units.render_markdown(report())
        self.assertIn('| jarvis-m02-model-test.service | ' + 'a' * 32
                      + ' | 3 | 2.000 Mio | 4.000 Mio | 2.000 Mio | 0 / 0 / 0'
                      ' | NO_LIMIT_EVENT_OBSERVED |', rendered)
        self.assertIn('| 2.000 s | 1.500 s | 0.250 s | 5.000 Mio | 7 | 3.000 s |', rendered)
        self.assertIn('qualified = false', rendered)

    def test_sampled_zero_stays_a_measured_zero(self):
        # run_full sampled swap current == 0 twice: a real zero, not UNKNOWN.
        rendered = units.render_markdown(report())
        self.assertIn('| 0.000 Mio | 2 / 3 | max, 1024.000 Mio | 2 / 3 |', rendered)

    def test_missing_data_unknown_not_zero(self):
        rendered = units.render_markdown(report()).splitlines()
        gap_activity = next(row for row in rendered if row.startswith('| jarvis-m02-model-gap'))
        # only the second gap line is the activity table (6 unknown measures)
        gap_rows = [row for row in rendered if row.startswith('| jarvis-m02-model-gap')]
        self.assertEqual(gap_rows[-1].count(units.UNKNOWN), 6)
        self.assertIn('| UNKNOWN | 0 / 1 | UNKNOWN | 0 / 1 |', gap_rows[1])
        self.assertNotIn('None', '\n'.join(rendered))

    def test_coherent_display_override(self):
        rendered = units.render_markdown(report(), display_units={'read_bytes': 'Gio'})
        self.assertIn('0.005 Gio', rendered)

    def test_incoherent_display_override_refused(self):
        for override in ({'read_bytes': 's'}, {'samples': 'Mio'}, {'nowhere': 'Mio'},
                         {'read_bytes': 'MiB'}):
            with self.subTest(override=override):
                with self.assertRaises(units.UnitError):
                    units.render_markdown(report(), display_units=override)

    def test_non_numeric_report_field_refused(self):
        broken = report()
        broken['runs'][0]['observed_peak_bytes'] = '2MiB'
        with self.assertRaises(units.UnitError):
            units.render_markdown(broken)

    def test_event_counters_must_be_integers(self):
        for events in ({'max': 0.5, 'oom': 0, 'oom_kill': 0},
                       {'max': True, 'oom': 0, 'oom_kill': 0}):
            broken = report()
            broken['runs'][0]['events'] = events
            with self.subTest(events=events):
                with self.assertRaises(units.UnitError):
                    units.render_markdown(broken)

    def test_malformed_report_refused(self):
        with self.assertRaises(units.UnitError):
            units.render_markdown({'scope': 'x', 'runs': []})
        with self.assertRaises(units.UnitError):
            units.render_markdown(['not', 'a', 'report'])
        with self.assertRaises(KeyError):
            units.render_markdown({'qualified': False})

    def test_negative_margin_renders_as_measured(self):
        broken = report()
        broken['runs'][0]['remaining_bytes'] = -1024
        self.assertIn('-0.001 Mio', units.render_markdown(broken))

    def test_qualified_never_promoted(self):
        inflated = report()
        inflated['qualified'] = True
        rendered = units.render_markdown(inflated)
        self.assertIn('qualified = false', rendered)
        self.assertNotIn('qualified = true', rendered.lower().replace('false', ''))


class EndToEndContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = _load_pinned_tool()

    def line(self):
        return json.dumps({
            'unit': 'jarvis-m02-model-e2e.service',
            'properties': {'InvocationID': 'ab' * 16,
                           'ControlGroup': '/system.slice/jarvis-m02-model-e2e.service'},
            'identity': [8, 12],
            'monotonic_ns': 1000,
            'cgroup': {'memory.peak': '524288', 'memory.max': '1048576',
                       'memory.current': '1024',
                       'memory.events': 'max 0\noom 0\noom_kill 0\n',
                       'memory.swap.current': '4096', 'memory.swap.max': 'max'},
        }) + '\n'

    def test_summarize_contract_renders_with_explicit_units(self):
        summary = self.tool.summarize(self.line().encode())
        run = summary['runs'][0]
        for key in ('unit', 'invocation_id', 'samples', 'observed_peak_bytes',
                    'memory_max_bytes', 'remaining_bytes', 'events', 'status',
                    'swap_observations', 'observed_interval'):
            self.assertIn(key, run)
        self.assertIsNone(run['observed_interval'])
        rendered = units.render_markdown(summary)
        self.assertIn('| 0.500 Mio | 1.000 Mio | 0.500 Mio |', rendered)
        self.assertIn('0.004 Mio', rendered)  # 4096 sampled swap bytes
        activity = [row for row in rendered.splitlines() if row.startswith('| jarvis-m02-model-e2e')]
        self.assertEqual(activity[-1].count(units.UNKNOWN), 6)
        self.assertIn('qualified = false', rendered)

    def test_archive_rejection_still_report_level(self):
        with self.assertRaises(ValueError):
            self.tool.summarize(b'')


class ProductionWiringTests(unittest.TestCase):
    """Branchement proof: the candidate renders through the versioned path.

    The versioned module is imported pinned, ``wire`` binds the candidate
    formatter as its render function, and the versioned ``main()`` itself
    produces the report; ``restore`` puts the production formatter back.
    No production file is edited.
    """

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_pinned_tool()

    def snapshots(self):
        """Two adjacent observations of one invocation, with real deltas."""
        def line(mono, usage, throttled, refault, total, rbytes):
            return json.dumps({
                'unit': 'jarvis-m02-model-wire.service',
                'properties': {'InvocationID': 'cd' * 16,
                               'ControlGroup': '/system.slice/jarvis-m02-model-wire.service'},
                'identity': [8, 12],
                'monotonic_ns': mono,
                'cgroup': {'memory.peak': '524288', 'memory.max': '1048576',
                           'memory.current': '1024',
                           'memory.events': 'max 0\noom 0\noom_kill 0\n',
                           'memory.swap.current': '4096', 'memory.swap.max': 'max',
                           'cpu.stat': f'usage_usec {usage}\nthrottled_usec {throttled}\n',
                           'memory.stat': f'workingset_refault_file {refault}\npgmajfault 1\n',
                           'io.stat': f'8:16 rbytes={rbytes} wbytes=0\n',
                           'io.pressure': ('some avg10=0.00 avg60=0.00 avg300=0.00 total=4000000\n'
                                           f'full avg10=0.00 avg60=0.00 avg300=0.00 total={total}\n'),
                           'memory.pressure': ('some avg10=0.00 avg60=0.00 avg300=0.00 total=1000000\n'
                                               'full avg10=0.00 avg60=0.00 avg300=0.00 total=2000000\n')},
            })
        return (line(10 ** 9, 1_000_000, 100_000, 5, 5_000_000, 1_048_576) + '\n'
                + line(2 * 10 ** 9, 2_500_000, 350_000, 12, 8_000_000, 2_097_152) + '\n').encode()

    def run_wired_main(self):
        production = self.tool.markdown
        restore = units.wire(self.tool)
        out = io.StringIO()
        try:
            with tempfile.TemporaryDirectory(prefix='m01-wire-') as tmp:
                archive = Path(tmp) / 'snapshots.jsonl'
                archive.write_bytes(self.snapshots())
                with mock.patch.object(sys, 'argv', ['m01_resource_report.py', str(archive)]), \
                        redirect_stdout(out):
                    rc = self.tool.main()
        finally:
            restore()
            self.assertIs(self.tool.markdown, production)
        self.assertEqual(rc, 0)
        return out.getvalue()

    def test_wire_rejects_module_without_report_contract(self):
        for module in (object(), type('Partial', (), {'markdown': str})(),
                       type('Partial', (), {'summarize': str})()):
            with self.subTest(module=module):
                with self.assertRaises(units.UnitError):
                    units.wire(module)

    def test_wired_versioned_main_renders_candidate_units(self):
        rendered = self.run_wired_main()
        self.assertIn('# M01 — Diagnostic mémoire (candidat, unités explicites par cellule)', rendered)
        self.assertNotIn('pilote en lecture seule', rendered)
        # Real measured deltas through the versioned summarize + main path.
        self.assertIn('| jarvis-m02-model-wire.service | ' + 'cd' * 16
                      + ' | 2 | 0.500 Mio | 1.000 Mio | 0.500 Mio | 0 / 0 / 0'
                      + ' | NO_LIMIT_EVENT_OBSERVED |', rendered)
        self.assertIn('| 1.000 s | 1.500 s | 0.250 s | 1.000 Mio | 7 | 3.000 s |', rendered)
        self.assertIn('qualified = false', rendered)

    def test_restore_reinstates_production_formatter(self):
        production = self.tool.markdown
        rendered = self.run_wired_main()  # restore already ran in its finally
        self.assertIs(self.tool.markdown, production)
        direct = production(self.tool.summarize(self.snapshots()))
        self.assertTrue(direct.startswith(units.PROD_HEADER))
        self.assertIn('Pic observé (Mio)', direct)
        self.assertNotIn(units.PROD_HEADER, rendered)

    def test_markdown_drop_in_signature_matches_versioned_call(self):
        # The versioned path calls markdown(report) with one positional argument.
        summary = self.tool.summarize(self.snapshots())
        rendered = units.markdown(summary)
        self.assertIn('# M01 — Diagnostic mémoire (candidat, unités explicites par cellule)', rendered)
        self.assertIn('qualified = false', rendered)
        with self.assertRaises(units.UnitError):
            units.markdown({'scope': 'x', 'runs': []})


class ExistingSuiteRegressionTests(unittest.TestCase):
    """The verification command must also prove the existing suites run."""

    def test_existing_m01_suites_still_pass(self):
        for target in EXISTING_SUITES:
            proc = subprocess.run([sys.executable, '-m', 'unittest', target],
                                  cwd=str(REPO), capture_output=True, text=True, timeout=600)
            summary = [line for line in proc.stderr.splitlines()
                       if line.startswith(('Ran ', 'OK', 'FAILED'))]
            print(f'{target}: rc={proc.returncode} ' + ' | '.join(summary), flush=True)
            self.assertEqual(proc.returncode, 0,
                             target + ' failed:\n' + (proc.stderr or proc.stdout)[-4000:])


if __name__ == '__main__':
    unittest.main()
