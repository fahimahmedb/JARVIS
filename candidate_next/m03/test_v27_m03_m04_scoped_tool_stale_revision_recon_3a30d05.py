"""Tests for scoped tool stale-revision reconcile gate."""
import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_m04_scoped_tool_stale_revision_recon_3a30d05 import (
    ScopedToolReconciler, StaleRevisionRefusal, reconcile, validate_scoped_result,
    build_refusal_receipt, REASON_MISSING_REVISION, REASON_STALE_REVISION,
    REASON_INVALID_REVISION, REASON_INVALID_CURRENT, RECEIPT_REFUSED)

class TestNominal(unittest.TestCase):
    def test_apply_at_current_succeeds(self):
        r = ScopedToolReconciler(); r.set_file_revision('/a', 5)
        res = r.apply({'tool_id':'T','file_path':'/a','revision':5,'payload':{'x':1}})
        self.assertEqual(res['status'],'applied'); self.assertEqual(r.mutation_count,1)
    def test_stale_refuses_with_receipt(self):
        r = ScopedToolReconciler(); r.set_file_revision('/a', 6)
        with self.assertRaises(StaleRevisionRefusal) as c: r.apply({'tool_id':'T','file_path':'/a','revision':5,'payload':{}})
        self.assertEqual(c.exception.reason, REASON_STALE_REVISION)
        self.assertEqual(r.mutation_count,0); self.assertEqual(len(r.refusal_receipts),1)
    def test_replay_preserves_draft(self):
        r = ScopedToolReconciler(); r.set_file_revision('/a', 10)
        for _ in range(3):
            with self.assertRaises(StaleRevisionRefusal): r.apply({'tool_id':'T','file_path':'/a','revision':3,'payload':{}})
        self.assertEqual(r.get_file_revision('/a'),10)
    def test_reconcile_stale_receipt_deterministic(self):
        sc = {'tool_id':'T','file_path':'/a','revision':4,'payload':{}}
        r1 = reconcile(sc, 5); r2 = reconcile(sc, 5)
        self.assertEqual(r1, r2); self.assertEqual(r1['status'], RECEIPT_REFUSED)

class TestCurrentRevisionValidation(unittest.TestCase):
    def _scoped(self, rev=3): return {'tool_id':'T','file_path':'/a','revision':rev,'payload':{}}
    def test_bool_current_rejected(self):
        with self.assertRaises(StaleRevisionRefusal) as c: reconcile(self._scoped(), True)
        self.assertEqual(c.exception.reason, REASON_INVALID_CURRENT)
    def test_float_current_rejected(self):
        with self.assertRaises(StaleRevisionRefusal) as c: reconcile(self._scoped(), 5.0)
        self.assertEqual(c.exception.reason, REASON_INVALID_CURRENT)
    def test_none_current_rejected(self):
        with self.assertRaises(StaleRevisionRefusal) as c: reconcile(self._scoped(), None)
        self.assertEqual(c.exception.reason, REASON_INVALID_CURRENT)
    def test_negative_current_rejected(self):
        with self.assertRaises(StaleRevisionRefusal) as c: reconcile(self._scoped(), -1)
        self.assertEqual(c.exception.reason, REASON_INVALID_CURRENT)
    def test_string_current_rejected(self):
        with self.assertRaises(StaleRevisionRefusal): reconcile(self._scoped(), '5')
    def test_invalid_current_no_mutation(self):
        r = ScopedToolReconciler()
        r.file_revisions['/a'] = 'corrupt'
        with self.assertRaises(StaleRevisionRefusal) as c:
            r.apply({'tool_id':'T','file_path':'/a','revision':5,'payload':{}})
        self.assertEqual(c.exception.reason, REASON_INVALID_CURRENT)
        self.assertEqual(r.mutation_count, 0)

class TestBoundary(unittest.TestCase):
    def test_revision_zero(self): self.assertEqual(reconcile({'tool_id':'T','file_path':'/a','revision':0,'payload':{}},0)['status'],'applied')
    def test_large_revision(self): self.assertEqual(reconcile({'tool_id':'T','file_path':'/a','revision':10**18,'payload':{}},0)['status'],'applied')
    def test_revision_ahead_succeeds(self): self.assertEqual(reconcile({'tool_id':'T','file_path':'/a','revision':10,'payload':{}},5)['status'],'applied')

class TestNegative(unittest.TestCase):
    def test_missing_revision(self):
        with self.assertRaises(StaleRevisionRefusal) as c: validate_scoped_result({'tool_id':'T'})
        self.assertEqual(c.exception.reason, REASON_MISSING_REVISION)
    def test_bool_revision(self):
        with self.assertRaises(StaleRevisionRefusal): validate_scoped_result({'tool_id':'T','file_path':'/a','revision':True})
    def test_negative_revision(self):
        with self.assertRaises(StaleRevisionRefusal) as c: validate_scoped_result({'tool_id':'T','file_path':'/a','revision':-1})
        self.assertEqual(c.exception.reason, REASON_INVALID_REVISION)
    def test_non_dict_scoped(self):
        with self.assertRaises(StaleRevisionRefusal): validate_scoped_result('x')
    def test_no_mutation_missing_revision(self):
        r = ScopedToolReconciler(); r.set_file_revision('/a',5)
        with self.assertRaises(StaleRevisionRefusal): r.apply({'tool_id':'T','file_path':'/a','payload':{}})
        self.assertEqual(r.mutation_count,0)

if __name__ == '__main__': unittest.main()
