import json
import unittest
from tools.m01_mission_timing import summarize


def phase(name, event, t):
    return f'M02_PHASE {name} {event} wall_ns {t} monotonic_ns {t}'


def fixture(native=True, code=0):
    names = [('preflight','START',1),('preflight','END',2),('copy_inputs','START',3),
             ('copy_inputs','END',10),('prepare_envelope','START',11),('prepare_envelope','END',12),
             ('transient_execution','START',13),('model_child','START',14)]
    lines = [phase(n,e,t) for n,e,t in names]
    row = {'usage':{'prompt_tokens':5,'completion_tokens':2,'total_tokens':7}}
    if native:
        row['timings']={'prompt_n':3,'cache_n':2,'predicted_n':2,'prompt_ms':0,'predicted_ms':0}
    lines += ['DEV_WIRE_RESPONSE 1 200 0 '+json.dumps(row), phase('model_child','END',16),
              phase('transient_execution','END',17), phase('cleanup','START',18),
              'PASS_OWN_TRANSIENT_CLEANUP',phase('cleanup','END',19),f'M02_MODEL_ROUTE_EXIT {code}']
    return ('\n'.join(lines)+'\n').encode()


class MissionTimingTests(unittest.TestCase):
    def test_nested_not_double_counted(self):
        x=summarize(fixture())
        self.assertAlmostEqual(x['wall_s'],18e-9)
        self.assertAlmostEqual(x['outside_root_phases_s'],4e-9)
        self.assertEqual(x['native_totals']['fresh_tokens'],3)
        self.assertFalse(x['qualified'])
        self.assertIsNone(x['human_time_s'])

    def test_missing_native_unknown_not_zero(self):
        x=summarize(fixture(False))
        self.assertIsNone(x['native_totals'])
        self.assertEqual(x['http_wall_s'],0)

    def test_failure_not_success(self):
        x=summarize(fixture(code=41).replace(b'model_child END',b'model_child FAIL'))
        self.assertEqual(x['route_exit'],41)
        self.assertEqual(x['phases']['model_child']['terminal'],'FAIL')
        self.assertFalse(x['qualified'])

    def test_conflicting_native_counts_refused(self):
        with self.assertRaises(ValueError):
            summarize(fixture().replace(b'"cache_n": 2',b'"cache_n": 3'))

    def test_incomplete_duplicate_and_reverse_refused(self):
        raw=fixture()
        for bad in (raw.replace(b'M02_MODEL_ROUTE_EXIT 0\n',b''),
                    raw+raw, raw.replace(b'monotonic_ns 10',b'monotonic_ns 1'),
                    raw.replace(b'model_child END',b'model_child FAIL'),
                    raw.replace(b'DEV_WIRE_RESPONSE 1 ',b'DEV_WIRE_RESPONSE 2 ')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                summarize(bad)

    def test_pin_refused(self):
        with self.assertRaises(ValueError):
            summarize(fixture(),'0'*40)
        raw=fixture(); x=summarize(raw)
        self.assertEqual(summarize(raw,x['source_blob']),x)

    def test_duplicate_json_and_nonfinite_refused(self):
        for raw in (fixture().replace(b'"prompt_n": 3',b'"prompt_n": 3,"prompt_n": 3'),
                    fixture().replace(b'"prompt_ms": 0',b'"prompt_ms": NaN')):
            with self.assertRaises(ValueError):
                summarize(raw)
