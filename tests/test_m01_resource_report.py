import json
import unittest
from tools import m01_resource_report as report

UNIT = 'jarvis-m02-model-fixture.service'


def row(t=1, peak=50, max_events=0, oom=0, invocation='a'*32):
    return {'schema': 'm01-cgroup-snapshot-v1', 'unit': UNIT,
            'invocation_id': invocation, 'device': 32, 'inode': 42,
            'membership': '/system.slice/'+UNIT, 'end_monotonic_ns': t,
            'values': {'memory.peak': str(peak), 'memory.max': '100',
                       'memory.current': '20',
                       'memory.events': f'max {max_events}\noom {oom}\noom_kill 0'}}


def archive(*rows):
    return ('\n'.join(json.dumps(r) for r in rows)+'\n').encode()


class ReportTests(unittest.TestCase):
    def test_cumulative_events_not_summed(self):
        r = report.summarize(archive(row(1, 100, 373), row(2, 100, 373)))['runs'][0]
        self.assertEqual(r['events']['max'], 373)
        self.assertEqual(r['remaining_bytes'], 0)
        self.assertEqual(r['status'], 'LIMIT_REACHED_OR_RECLAIM_OBSERVED')

    def test_separate_invocations(self):
        r = report.summarize(archive(row(1, 50), row(2, 90, invocation='b'*32)))
        self.assertEqual(len(r['runs']), 2)
        self.assertFalse(r['qualified'])

    def test_legacy_and_current_same_invocation(self):
        first = {'unit': UNIT, 'properties': {'InvocationID': 'a'*32,
                 'ControlGroup': '/system.slice/'+UNIT}, 'identity': [32,42],
                 'monotonic_ns': 1, 'cgroup': row()['values']}
        r = report.summarize(archive(first, row(2, 60)))['runs'][0]
        self.assertEqual(r['samples'], 2)
        self.assertEqual(r['observed_peak_bytes'], 60)

    def test_no_events_not_qualification(self):
        r = report.summarize(archive(row()))
        self.assertEqual(r['runs'][0]['status'], 'NO_LIMIT_EVENT_OBSERVED')
        self.assertFalse(r['qualified'])
        self.assertIn('qualified = false', report.markdown(r))

    def test_oom_precedence(self):
        self.assertEqual(report.summarize(archive(row(1,100,2,1)))['runs'][0]['status'], 'OOM_OBSERVED')

    def test_discontinuities_fail(self):
        for changed in (row(1, 80), row(2,40), row(2,90,0),
                        dict(row(2,90,1), inode=43)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                report.summarize(archive(row(1,50,1), changed))

    def test_invalid_archive_fails(self):
        for raw in (b'', b'{"a":1,"a":2}\n', b'not-json', archive(dict(row(),unit='other.service')),
                    archive(dict(row(), values={})), archive(row(peak=101))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                report.summarize(raw)
