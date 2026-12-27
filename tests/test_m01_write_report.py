import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import m01_resource_report as report

UNIT = 'jarvis-m02-model-write-fixture.service'


def row(t, io=None, invocation='a'*32):
    values = {'memory.peak': '50', 'memory.max': '100', 'memory.current': '20',
              'memory.events': 'max 0\noom 0\noom_kill 0',
              'cpu.stat': f'usage_usec {t}'}
    if io is not None:
        values['io.stat'] = io
    return {'schema': 'm01-cgroup-snapshot-v1', 'unit': UNIT,
            'invocation_id': invocation, 'device': 32, 'inode': 42,
            'membership': '/system.slice/'+UNIT, 'end_monotonic_ns': t,
            'values': values}


def archive(*rows):
    return ('\n'.join(json.dumps(r) for r in rows)+'\n').encode()


def run(*rows):
    return report.summarize(archive(*rows), include_write=True)['runs'][0]


class WriteReportTests(unittest.TestCase):
    def test_multi_device_deltas_are_independent_and_not_totals(self):
        a = row(1, '8:0 rbytes=100 wbytes=200\n8:1 rbytes=20 wbytes=40')
        b = row(2, '8:1 rbytes=30 wbytes=55\n8:0 rbytes=140 wbytes=260')
        c = row(3, '8:0 rbytes=150 wbytes=270\n8:1 rbytes=40 wbytes=60')
        r = run(a, b, c)
        self.assertEqual(r['observed_interval']['read_bytes'], 70)
        self.assertEqual(r['observed_interval']['write_bytes'], 90)
        self.assertEqual(r['latest_interval']['write_bytes'], 15)
        self.assertEqual(r['observed_interval']['usage_usec'], 2)

    def test_partial_write_does_not_hide_read_and_inverse(self):
        for first, last, expected in (
                ('8:0 rbytes=10 wbytes=20\n8:1 rbytes=1',
                 '8:0 rbytes=15 wbytes=30\n8:1 rbytes=2', (6, None)),
                ('8:0 rbytes=10 wbytes=20\n8:1 wbytes=1',
                 '8:0 rbytes=15 wbytes=30\n8:1 wbytes=2', (None, 11)),
                ('8:0 rbytes=10 wbytes=20', '8:0 rbytes=10 wbytes=20', (0, 0))):
            with self.subTest(first=first):
                d = run(row(1, first), row(2, last))['observed_interval']
                self.assertEqual((d['read_bytes'], d['write_bytes']), expected)

    def test_gap_cannot_restore_whole_window_write(self):
        for missing in ('8:0 rbytes=20', '', None, '8:1 rbytes=20 wbytes=20'):
            with self.subTest(missing=missing):
                r = run(row(1, '8:0 rbytes=10 wbytes=100'), row(2, missing),
                        row(3, '8:0 rbytes=30 wbytes=50'), row(4, '8:0 rbytes=40 wbytes=90'))
                self.assertIsNone(r['observed_interval']['write_bytes'])
                self.assertEqual(r['latest_interval']['write_bytes'], 40)
                self.assertEqual(r['observed_interval']['usage_usec'], 3)

    def test_adjacent_known_write_decrease_refused_even_if_other_device_missing(self):
        for second in ('8:0 rbytes=20 wbytes=90\n8:1 rbytes=2',
                       '8:0 rbytes=20 wbytes=90\n8:2 rbytes=2 wbytes=4'):
            a = row(1, '8:0 rbytes=10 wbytes=100\n8:1 rbytes=1 wbytes=1')
            b = row(2, second)
            with self.subTest(second=second):
                with self.assertRaises(ValueError):
                    run(a, b)
                # Default mode intentionally preserves historical read-only contract.
                self.assertFalse(report.summarize(archive(a,b))['qualified'])

    def test_singleton_and_invocation_partition(self):
        data = archive(row(1, '8:0 wbytes=100'), row(2, '8:0 wbytes=5', 'b'*32))
        result = report.summarize(data, include_write=True)
        self.assertEqual(len(result['runs']), 2)
        self.assertTrue(all(r['observed_interval'] is None for r in result['runs']))
        self.assertIn('Écriture disque (Mio)', report.markdown(result, include_write=True))
        self.assertIn('UNKNOWN', report.markdown(result, include_write=True))
        self.assertFalse(result['qualified'])

    def test_default_does_not_add_write_field_or_column(self):
        data = archive(row(1, '8:0 rbytes=1 wbytes=2'), row(2, '8:0 rbytes=5 wbytes=8'))
        default = report.summarize(data)
        extended = report.summarize(data, include_write=True)
        for r in extended['runs']:
            for k in ('observed_interval','latest_interval'):
                r[k].pop('write_bytes')
        self.assertEqual(default, extended)
        self.assertNotIn('Écriture disque (Mio)', report.markdown(default))

    def test_cli_json_markdown_and_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'snapshot.jsonl'
            p.write_bytes(archive(row(1, '8:0 rbytes=1 wbytes=2'), row(2, '8:0 rbytes=5 wbytes=8')))
            def call(*args):
                return subprocess.run([sys.executable, '-I', '-B', report.__file__, str(p), *args],
                                      capture_output=True, timeout=5)
            default = call('--json')
            self.assertEqual(default.returncode, 0)
            self.assertNotIn('write_bytes', json.loads(default.stdout)['runs'][0]['observed_interval'])
            extended = call('--json', '--include-write')
            self.assertEqual(extended.returncode, 0, extended.stderr)
            self.assertEqual(json.loads(extended.stdout)['runs'][0]['observed_interval']['write_bytes'], 6)
            md = call('--include-write')
            self.assertEqual(md.returncode, 0)
            self.assertIn('Écriture disque (Mio)', md.stdout.decode())
            p.write_bytes(archive(row(1, '8:0 rbytes=1 wbytes=8'), row(2, '8:0 rbytes=5 wbytes=2')))
            refusal = call('--json','--include-write')
            self.assertEqual(refusal.returncode, 2)
            self.assertEqual(refusal.stdout, b'')
            self.assertTrue(refusal.stderr.startswith(b'BLOCK_ARCHIVE: '))


if __name__ == '__main__':
    unittest.main()
