import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_m03_restart_build_manifest_drift_gate import (
    RestartRefusal, gate_restart, check_restart_gate, perform_restart,
    REASON_DRIFT_DETECTED, REASON_MANIFEST_MISSING, REASON_MANIFEST_UNREADABLE,
)

def _match():
    return [{'path':'a.so','sha256':'aa','version':'1','abi':'1','timestamp':'T'}]
def _drift():
    return [{'path':'a.so','sha256':'BB','version':'1','abi':'1','timestamp':'T'}]
def _ts_shift():
    return [{'path':'a.so','sha256':'aa','version':'1','abi':'1','timestamp':'T2'}]
def _state(): return {'conversations':{'c1':{'k1':'r1'}},'mutation_count':1}
def _store(): return {'intents':{},'receipts':{},'acknowledgements':{},'events':[],'replay_count':0}

class TestUnit(unittest.TestCase):
    def test_identical_pass(self):
        self.assertTrue(gate_restart(_match(), _match()))
    def test_ts_only_pass(self):
        r = check_restart_gate(_match(), _ts_shift())
        self.assertFalse(r.critical)
    def test_sha_drift_refused(self):
        with self.assertRaises(RestartRefusal) as c:
            gate_restart(_match(), _drift())
        self.assertEqual(c.exception.reason, REASON_DRIFT_DETECTED)
    def test_missing_none(self):
        with self.assertRaises(RestartRefusal) as c:
            gate_restart(None, _match())
        self.assertEqual(c.exception.reason, REASON_MANIFEST_MISSING)
    def test_empty(self):
        with self.assertRaises(RestartRefusal) as c:
            gate_restart([], [])
        self.assertEqual(c.exception.reason, REASON_MANIFEST_MISSING)
    def test_unreadable(self):
        with self.assertRaises(RestartRefusal) as c:
            gate_restart('x', _match())
        self.assertEqual(c.exception.reason, REASON_MANIFEST_UNREADABLE)
    def test_both_none(self):
        with self.assertRaises(RestartRefusal) as c:
            gate_restart(None, None)
        self.assertEqual(c.exception.reason, REASON_MANIFEST_MISSING)

class TestIntegrationRestart(unittest.TestCase):
    def test_restart_allowed_on_match(self):
        s, st = _state(), _store()
        result = perform_restart(s, st, _match(), _match())
        self.assertEqual(result['status'], 'resumed')
        self.assertEqual(result['state'], s)
    def test_restart_refused_on_drift_no_mutation(self):
        s, st = _state(), _store()
        s_before = dict(s)
        with self.assertRaises(RestartRefusal) as c:
            perform_restart(s, st, _match(), _drift())
        self.assertEqual(c.exception.reason, REASON_DRIFT_DETECTED)
        self.assertEqual(s, s_before)
    def test_restart_refused_missing_no_mutation(self):
        s, st = _state(), _store()
        s_before = dict(s)
        with self.assertRaises(RestartRefusal) as c:
            perform_restart(s, st, None, _match())
        self.assertEqual(c.exception.reason, REASON_MANIFEST_MISSING)
        self.assertEqual(s, s_before)
    def test_restart_refused_unreadable(self):
        s, st = _state(), _store()
        with self.assertRaises(RestartRefusal) as c:
            perform_restart(s, st, [{'no_path':1}], _match())
        self.assertEqual(c.exception.reason, REASON_MANIFEST_UNREADABLE)
    def test_restart_allowed_ts_shift(self):
        result = perform_restart(_state(), _store(), _match(), _ts_shift())
        self.assertEqual(result['status'], 'resumed')

if __name__ == '__main__':
    unittest.main()
