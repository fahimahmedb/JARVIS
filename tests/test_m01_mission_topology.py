import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.m01_mission_timing import ROOT, summarize


def archive(parent, *, wire=True):
    lines = []
    t = 0

    def phase(name, event):
        nonlocal t
        t += 1_000_000_000
        lines.append(f'M02_PHASE {name} {event} wall_ns {t} monotonic_ns {t}')

    for root in ROOT:
        phase(root, 'START')
        if root == parent:
            phase('model_child', 'START')
            if wire:
                row = {'usage': {'prompt_tokens': 5, 'completion_tokens': 2, 'total_tokens': 7},
                       'timings': {'prompt_n': 3, 'cache_n': 2, 'predicted_n': 2,
                                   'prompt_ms': 100, 'predicted_ms': 100}}
                lines.append('DEV_WIRE_RESPONSE 1 200 0.2 ' + json.dumps(row))
            phase('model_child', 'END')
        if root == 'cleanup':
            lines.append('PASS_OWN_TRANSIENT_CLEANUP')
        phase(root, 'END')
    lines.append('M02_MODEL_ROUTE_EXIT 0')
    return ('\n'.join(lines) + '\n').encode()


class MissionTopologyTests(unittest.TestCase):
    def test_model_child_outside_execution_refused(self):
        for parent in ('preflight', 'copy_inputs', 'prepare_envelope', 'cleanup'):
            for wire in (False, True):
                with self.subTest(parent=parent, wire=wire), self.assertRaises(ValueError):
                    summarize(archive(parent, wire=wire))

    def test_cli_misattribution_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'invalid.log'
            path.write_bytes(archive('cleanup'))
            out = subprocess.run([sys.executable, '-m', 'tools.m01_mission_timing', str(path)],
                                 capture_output=True, check=False)
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, b'')
        self.assertIn(b'BLOCK_ARCHIVE:', out.stderr)

    def test_correct_parent_preserves_measurement(self):
        x = summarize(archive('transient_execution'))
        self.assertEqual(x['route_exit'], 0)
        self.assertEqual(x['native_totals']['fresh_tokens'], 3)
        self.assertEqual(x['http_wall_s'], 0.2)
        self.assertFalse(x['qualified'])

    def test_no_model_child_does_not_invent_metrics(self):
        x = summarize(archive(None))
        self.assertIsNone(x['native_totals'])
        self.assertIsNone(x['http_wall_s'])
        self.assertFalse(x['qualified'])
