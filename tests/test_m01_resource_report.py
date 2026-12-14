import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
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

    def test_markdown_preserves_invocation_identity_in_every_table(self):
        invocations = ('a'*32, 'b'*32)
        result = report.summarize(archive(
            row(1, 50, invocation=invocations[0]),
            row(2, 60, invocation=invocations[0]),
            row(3, 70, invocation=invocations[1]),
            row(4, 80, invocation=invocations[1])))
        tables = [line for line in report.markdown(result).splitlines()
                  if line.startswith('|')]
        self.assertEqual(len(tables), 12)
        for i in range(0, len(tables), 4):
            header, separator, *rows = [line.strip('|').split('|')
                                         for line in tables[i:i+4]]
            self.assertEqual(header[1].strip(), 'InvocationID')
            self.assertEqual(len(header), len(separator))
            self.assertEqual([len(cells) for cells in rows], [len(header)]*2)
            self.assertEqual([cells[0].strip() for cells in rows], [UNIT]*2)
            self.assertEqual([cells[1].strip() for cells in rows], list(invocations))
        self.assertFalse(result['qualified'])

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
                    archive(dict(row(), values={})), archive(row(peak=19))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                report.summarize(raw)


    def test_unsigned_counter_representation_bound(self):
        maximum = 10**20 - 1
        for value in (maximum, str(maximum)):
            with self.subTest(value=value):
                sample = row()
                sample['values']['memory.peak'] = value
                self.assertEqual(report.summarize(archive(sample))['runs'][0]
                                 ['observed_peak_bytes'], maximum)
        for value in (10**20, str(10**20)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                sample = row()
                sample['values']['memory.peak'] = value
                report.summarize(archive(sample))

    def test_malformed_optional_metrics_refuse_archive(self):
        for key, value in (('cpu.stat', 42), ('memory.stat', {}),
                           ('io.stat', {}), ('cpu.pressure', []),
                           ('io.pressure', True), ('memory.pressure', 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                sample = row()
                sample['values'][key] = value
                report.summarize(archive(sample))
        sample = row()
        sample['values']['cpu.stat'] = None
        self.assertFalse(report.summarize(archive(sample))['qualified'])

    def test_cli_malformed_archive_refuses_both_formats(self):
        malformed = (('memory.peak', 10**400),
                     ('memory.peak', '1' + '0'*400), ('cpu.stat', 42),
                     ('io.stat', {}), ('memory.pressure', []))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fixture.jsonl'
            for key, value in malformed:
                sample = row()
                sample['values'][key] = value
                path.write_bytes(archive(sample))
                for flags in ([], ['--json']):
                    with self.subTest(key=key, flags=flags):
                        result = subprocess.run(
                            [sys.executable, '-B', report.__file__, str(path), *flags],
                            capture_output=True, timeout=10)
                        self.assertEqual(result.returncode, 2)
                        self.assertEqual(result.stdout, b'')
                        self.assertTrue(result.stderr.startswith(b'BLOCK_ARCHIVE: '))

    def test_interval_deltas_not_totals(self):
        a,b = row(1,50), row(2000000001,80)
        for r, cpu, read, fault in ((a,2000000,100,7),(b,3000000,300,9)):
            r['values'].update({'cpu.stat': f'usage_usec {cpu}\nthrottled_usec {cpu}',
                'memory.stat': f'workingset_refault_file {fault}\npgmajfault 1',
                'io.stat': f'8:0 rbytes={read} wbytes=0',
                'io.pressure': f'full avg10=0.00 total={cpu}'})
        d=report.summarize(archive(a,b))['runs'][0]['observed_interval']
        self.assertEqual(d['elapsed_ns'],2000000000)
        self.assertEqual(d['usage_usec'],1000000)
        self.assertEqual(d['read_bytes'],200)
        self.assertEqual(d['workingset_refault_file'],2)
        self.assertEqual(d['io_full_usec'],1000000)
        self.assertIsNone(d['memory_full_usec'])

    def test_missing_counter_and_changed_device_unknown(self):
        a,b = row(1,50),row(2,80)
        a['values']['io.stat']='8:0 rbytes=100'
        b['values']['io.stat']='8:1 rbytes=200'
        d=report.summarize(archive(a,b))['runs'][0]['observed_interval']
        self.assertIsNone(d['read_bytes'])
        self.assertIsNone(d['usage_usec'])
        self.assertIsNone(report.summarize(archive(a))['runs'][0]['observed_interval'])

    def test_reset_or_decreasing_io_rejected(self):
        for key,x,y in (('cpu.stat','usage_usec 10','usage_usec 9'),
                         ('io.stat','8:0 rbytes=10','8:0 rbytes=9')):
            a,b=row(1,50),row(2,80)
            a['values'][key]=x
            b['values'][key]=y
            with self.subTest(key=key),self.assertRaises(ValueError):
                report.summarize(archive(a,b))

    def test_over_limit_peak_preserved_without_events(self):
        a,b = row(1,90), row(2,105)
        r = report.summarize(archive(a,b))
        run = r['runs'][0]
        self.assertEqual(run['observed_peak_bytes'], 105)
        self.assertEqual(run['remaining_bytes'], -5)
        self.assertEqual(run['status'], 'LIMIT_REACHED_OR_RECLAIM_OBSERVED')
        self.assertFalse(r['qualified'])

    def test_over_limit_peak_preserves_oom_precedence(self):
        r = report.summarize(archive(row(1,105,1,1)))['runs'][0]
        self.assertEqual(r['remaining_bytes'], -5)
        self.assertEqual(r['status'], 'OOM_OBSERVED')

    def test_partial_io_device_read_counter_is_unknown(self):
        a,b = row(1,50), row(2,80)
        a['values'].update({'io.stat': '8:0 rbytes=100\n8:1 wbytes=5',
                            'cpu.stat': 'usage_usec 10'})
        b['values'].update({'io.stat': '8:0 rbytes=300\n8:1 wbytes=15',
                            'cpu.stat': 'usage_usec 20'})
        d = report.summarize(archive(a,b))['runs'][0]['observed_interval']
        self.assertIsNone(d['read_bytes'])
        self.assertEqual(d['usage_usec'], 10)

    def test_duplicate_io_device_without_first_read_counter_rejected(self):
        a = row()
        a['values']['io.stat'] = '8:0 wbytes=5\n8:0 rbytes=100'
        with self.assertRaises(ValueError):
            report.summarize(archive(a))

    def test_swap_sample_in_middle_not_hidden_by_zero_endpoints(self):
        a,b,c = row(1,50), row(2,70), row(3,80)
        for r,current in ((a,0),(b,4096),(c,0)):
            r['values'].update({'memory.swap.current': str(current),
                                'memory.swap.max': '0'})
        result = report.summarize(archive(a,b,c))
        swap = result['runs'][0]['swap_observations']
        self.assertEqual(swap, {'current_samples': 3,
            'max_sampled_current_bytes': 4096, 'limit_samples': 3,
            'limits_observed': [0]})
        self.assertIn('4096', report.markdown(result))
        self.assertFalse(result['qualified'])

    def test_missing_swap_samples_remain_explicit(self):
        a,b = row(1,50), row(2,80)
        a['values']['memory.swap.max'] = '0'
        result = report.summarize(archive(a,b))
        self.assertEqual(result['runs'][0]['swap_observations'], {
            'current_samples': 0, 'max_sampled_current_bytes': None,
            'limit_samples': 1, 'limits_observed': [0]})
        self.assertIn('UNKNOWN', report.markdown(result))
        b['values'].update({'memory.swap.current': '0', 'memory.swap.max': 'max'})
        swap = report.summarize(archive(a,b))['runs'][0]['swap_observations']
        self.assertEqual(swap, {'current_samples': 1,
            'max_sampled_current_bytes': 0, 'limit_samples': 2,
            'limits_observed': [0, 'max']})

    def test_malformed_swap_counter_rejected(self):
        for field,value in (('memory.swap.current','max'),
                            ('memory.swap.current',-1),
                            ('memory.swap.max','bad')):
            a = row()
            a['values'][field] = value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                report.summarize(archive(a))

    def test_device_change_and_return_does_not_restore_window_total(self):
        a,b,c,d = row(1,50), row(2,60), row(3,70), row(4,80)
        for r,device,count in ((a,'8:0',100),(b,'8:1',200),
                               (c,'8:0',300),(d,'8:0',340)):
            r['values']['io.stat'] = f'{device} rbytes={count}'
        run = report.summarize(archive(a,b,c,d))['runs'][0]
        self.assertIsNone(run['observed_interval']['read_bytes'])
        self.assertEqual(run['latest_interval']['read_bytes'], 40)

    def test_missing_middle_io_does_not_hide_uncertainty_or_cpu(self):
        a,b,c,d = row(1,50), row(2,60), row(3,70), row(4,80)
        for r,count,cpu in ((a,100,10),(b,None,20),(c,300,30),(d,340,40)):
            r['values']['cpu.stat'] = f'usage_usec {cpu}'
            if count is not None:
                r['values']['io.stat'] = f'8:0 rbytes={count}'
        run = report.summarize(archive(a,b,c,d))['runs'][0]
        self.assertIsNone(run['observed_interval']['read_bytes'])
        self.assertEqual(run['observed_interval']['usage_usec'], 30)
        self.assertEqual(run['latest_interval']['read_bytes'], 40)

    def test_partial_io_observed_reset_still_rejected(self):
        a,b = row(1,50), row(2,80)
        a['values']['io.stat'] = '8:0 rbytes=100\n8:1 wbytes=5'
        b['values']['io.stat'] = '8:0 rbytes=90\n8:1 wbytes=15'
        with self.assertRaises(ValueError):
            report.summarize(archive(a,b))

    def test_common_device_reset_with_changed_device_set_rejected(self):
        a,b = row(1,50), row(2,80)
        a['values']['io.stat'] = '8:0 rbytes=100\n8:1 rbytes=5'
        b['values']['io.stat'] = '8:0 rbytes=90\n8:2 rbytes=15'
        with self.assertRaises(ValueError):
            report.summarize(archive(a,b))

    def test_returning_device_after_gap_does_not_invent_continuity(self):
        a,b,c,d = row(1,50), row(2,60), row(3,70), row(4,80)
        for r,device,count in ((a,'8:0',100),(b,'8:1',200),
                               (c,'8:0',50),(d,'8:0',90)):
            r['values']['io.stat'] = f'{device} rbytes={count}'
        run = report.summarize(archive(a,b,c,d))['runs'][0]
        self.assertIsNone(run['observed_interval']['read_bytes'])
        self.assertEqual(run['latest_interval']['read_bytes'],40)

    def test_known_scalar_counter_decrease_after_missing_sample_rejected(self):
        for field,template in (
                ('cpu.stat','usage_usec {}'),
                ('cpu.stat','throttled_usec {}'),
                ('memory.stat','workingset_refault_file {}'),
                ('memory.stat','pgmajfault {}'),
                ('cpu.pressure','full avg10=0.00 total={}'),
                ('io.pressure','full avg10=0.00 total={}'),
                ('memory.pressure','full avg10=0.00 total={}')):
            a,b,c,d = row(1,50), row(2,60), row(3,70), row(4,80)
            for r,n in ((a,10),(b,100),(d,90)):
                r['values'][field] = template.format(n)
            with self.subTest(field=field,template=template),self.assertRaises(ValueError):
                report.summarize(archive(a,b,c,d))

    def test_missing_scalar_sample_with_monotone_endpoints_keeps_delta(self):
        a,b,c,d = row(1,50), row(2,60), row(3,70), row(4,80)
        for r,n in ((a,10),(b,100),(d,110)):
            r['values']['cpu.stat'] = f'usage_usec {n}'
        run = report.summarize(archive(a,b,c,d))['runs'][0]
        self.assertEqual(run['observed_interval']['usage_usec'],100)
        self.assertIsNone(run['latest_interval']['usage_usec'])
