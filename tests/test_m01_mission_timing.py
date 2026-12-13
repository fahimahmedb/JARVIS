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


def partial_fixture():
    raw=fixture(code=55).replace(b'DEV_WIRE_RESPONSE 1 ',
        (phase('hermes_dev','START',15)+'\nDEV_WIRE_RESPONSE 1 ').encode())
    raw=raw.replace((phase('model_child','END',16)+'\n').encode(), b'')
    raw=raw.replace(b'transient_execution END',b'transient_execution FAIL')
    return raw.replace((phase('transient_execution','START',13)+'\n').encode(),
        (phase('transient_execution','START',13)+'\nRunning as unit: jarvis-m02-model-fixture.service\n').encode())


def pin(raw):
    import hashlib
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


class PartialFailedArchiveTests(unittest.TestCase):
    def test_strict_default_refuses(self):
        raw=partial_fixture()
        with self.assertRaisesRegex(ValueError,'unbalanced phase'):
            summarize(raw,pin(raw))

    def test_explicit_partial_with_pin(self):
        raw=partial_fixture()
        x=summarize(raw,pin(raw),allow_partial_failed=True)
        self.assertEqual(x['status'],'PARTIAL_FAILED_ARCHIVE')
        self.assertEqual(x['route_exit'],55)
        self.assertEqual(x['incomplete_phases'],['model_child','hermes_dev'])
        for name in x['incomplete_phases']:
            self.assertIsNone(x['phases'][name]['duration_s'])
            self.assertIsNone(x['phases'][name]['end_ns'])
            self.assertEqual(x['phases'][name]['terminal'],'UNKNOWN')
        self.assertIsNone(x['http_wall_s'])
        self.assertIsNone(x['native_totals'])
        self.assertEqual(len(x['requests']),1)
        self.assertEqual(x['request_coverage'],'partial_observations_only')
        self.assertFalse(x['qualified'])
        self.assertAlmostEqual(x['wall_s'],18e-9)

    def test_missing_pin_refused(self):
        with self.assertRaises(ValueError):
            summarize(partial_fixture(),allow_partial_failed=True)

    def test_no_partial_success_or_unverified_cleanup(self):
        raw=partial_fixture()
        for bad in (raw.replace(b'M02_MODEL_ROUTE_EXIT 55',b'M02_MODEL_ROUTE_EXIT 0'),
                    raw.replace(b'transient_execution FAIL',b'transient_execution END'),
                    raw.replace(b'PASS_OWN_TRANSIENT_CLEANUP\n',b''),
                    raw.replace(b'Running as unit: jarvis-m02-model-fixture.service\n',b''),
                    raw.replace(b'cleanup END',b'cleanup FAIL'),
                    raw.replace(b'M02_MODEL_ROUTE_EXIT 55\n',b''),
                    raw.replace(b'hermes_dev START',b'unknown_phase START')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                summarize(bad,pin(bad),allow_partial_failed=True)

    def test_success_unchanged_under_opt_in(self):
        raw=fixture()
        self.assertEqual(summarize(raw,pin(raw)),summarize(raw,pin(raw),allow_partial_failed=True))

    def test_partial_http_cannot_exceed_parent(self):
        raw=partial_fixture().replace(b'DEV_WIRE_RESPONSE 1 200 0 ',b'DEV_WIRE_RESPONSE 1 200 1 ')
        with self.assertRaisesRegex(ValueError,'HTTP time exceeds observed parent phase'):
            summarize(raw,pin(raw),allow_partial_failed=True)
