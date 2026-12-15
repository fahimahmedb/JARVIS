import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.m01_mission_timing import ROOT, summarize


def archive(parent, *, wire=False, failed=False):
    lines = []
    t = 0

    def phase(name, event):
        nonlocal t
        t += 1_000_000_000
        lines.append(f'M02_PHASE {name} {event} wall_ns {t} monotonic_ns {t}')

    def hermes():
        phase('hermes_dev', 'START')
        if wire:
            row = {'usage': {'prompt_tokens': 5, 'completion_tokens': 2, 'total_tokens': 7},
                   'timings': {'prompt_n': 3, 'cache_n': 2, 'predicted_n': 2,
                               'prompt_ms': 100, 'predicted_ms': 100}}
            lines.append('DEV_WIRE_RESPONSE 1 200 0.2 ' + json.dumps(row))
        phase('hermes_dev', 'FAIL' if failed else 'END')

    for root in ROOT:
        phase(root, 'START')
        if root == parent:
            hermes()
        if root == 'transient_execution':
            phase('model_child', 'START')
            if parent == 'model_child':
                hermes()
            if parent == 'startup':
                phase('startup', 'START')
                hermes()
                phase('startup', 'END')
            phase('model_child', 'FAIL' if failed else 'END')
        if root == 'cleanup':
            lines.append('PASS_OWN_TRANSIENT_CLEANUP')
        phase(root, 'FAIL' if failed and root == 'transient_execution' else 'END')
    lines.append('M02_MODEL_ROUTE_EXIT ' + ('41' if failed else '0'))
    return ('\n'.join(lines) + '\n').encode()


class HermesTopologyTests(unittest.TestCase):
    def test_hermes_outside_model_child_refused(self):
        for parent in ROOT:
            for failed in (False, True):
                with self.subTest(parent=parent, failed=failed), self.assertRaisesRegex(ValueError, 'hermes dev outside model child'):
                    summarize(archive(parent, failed=failed))

    def test_nested_under_startup_refused_even_with_native_wire(self):
        for wire in (False, True):
            with self.subTest(wire=wire), self.assertRaisesRegex(ValueError, 'hermes dev outside model child'):
                summarize(archive('startup', wire=wire))

    def test_cli_false_phase_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'invalid.log'
            path.write_bytes(archive('copy_inputs'))
            out = subprocess.run([sys.executable, '-B', '-m', 'tools.m01_mission_timing', str(path)],
                                 capture_output=True, check=False)
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, b'')
        self.assertIn(b'BLOCK_ARCHIVE: hermes dev outside model child', out.stderr)

    def test_correct_parent_and_legacy_no_hermes(self):
        for failed in (False, True):
            r = summarize(archive('model_child', wire=True, failed=failed))
            self.assertEqual(r['route_exit'], 41 if failed else 0)
            self.assertEqual(r['phases']['hermes_dev']['terminal'], 'FAIL' if failed else 'END')
            self.assertEqual(r['native_totals']['fresh_tokens'], 3)
            self.assertFalse(r['qualified'])
        r = summarize(archive(None))
        self.assertNotIn('hermes_dev', r['phases'])
        self.assertIsNone(r['native_totals'])
        self.assertFalse(r['qualified'])
