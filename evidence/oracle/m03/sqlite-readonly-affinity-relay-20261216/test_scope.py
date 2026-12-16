import unittest, tempfile, pathlib, sqlite3, threading, time, os, shutil
from concurrent.futures import ThreadPoolExecutor
from jarvis.core import Store, LeaseScope, Refusal, digest, observe
from dataclasses import replace
class ScopeThread(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.fixtures=self.root/"fixtures"; self.fixtures.mkdir()
        (self.fixtures/"a.txt").write_bytes(b"synthetic A")
        (self.fixtures/"b.txt").write_bytes(b"synthetic B")
        self.path=self.root/"state.sqlite"
        self.store=Store(self.path,self.fixtures,create=True)
        self.addCleanup(self.store.close)
        self.pool=ThreadPoolExecutor(max_workers=2)
        self.addCleanup(self.pool.shutdown)
    def claim(self,project="alpha",name="a.txt",seconds=30):
        h=digest((self.fixtures/name).read_bytes())
        ident=self.store.submit(project,"sha256",name,h,h)["task_id"]
        lease=self.store.claim("worker",seconds=seconds,allowed_projects=(project,))
        self.assertEqual(lease["id"],ident)
        return lease,self.store.scope_for_lease(lease,project)
    def poll(self,scope):
        return self.pool.submit(scope.is_running).result(timeout=2)
    def test_worker_nominal_no_new_events(self):
        lease,scope=self.claim()
        before=self.store.status()
        self.assertTrue(scope.is_running())
        self.assertTrue(self.poll(scope))
        self.assertTrue(self.poll(scope))
        self.assertEqual(before,self.store.status())
    def test_writer_stays_thread_affine(self):
        lease,scope=self.claim()
        with self.assertRaises(sqlite3.ProgrammingError):
            self.pool.submit(lambda: self.store.db.execute("SELECT 1").fetchone()).result(timeout=2)
        self.assertTrue(self.poll(scope))
    def test_reader_physically_read_only(self):
        lease,scope=self.claim()
        def attempt():
            with self.store._scope_gate:
                r=self.store._scope_db
                self.assertEqual(r.execute("PRAGMA query_only").fetchone()[0],1)
                r.execute("PRAGMA query_only=OFF")
                try:
                    with self.assertRaises(sqlite3.OperationalError):
                        r.execute("UPDATE control SET stopped=1")
                finally: r.execute("PRAGMA query_only=ON")
        self.pool.submit(attempt).result(timeout=2)
        self.assertTrue(self.poll(scope))
        self.assertFalse(self.store.status()["global_stop"])
    def test_project_stop_resume_quarantine_and_b(self):
        lease,a=self.claim(); other,b=self.claim("beta","b.txt")
        self.store.stop("alpha")
        self.assertFalse(self.poll(a))
        self.assertTrue(self.poll(b))
        self.store.stop("alpha",False)
        self.assertFalse(self.poll(a))
        self.assertIsNone(self.store.claim("new",allowed_projects=("alpha",)))
        row=next(x for x in self.store.status()["tasks"] if x["id"]==lease["id"])
        self.assertEqual((row["status"],row["reason"]),("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN"))
    def test_other_store_committed_global_stop(self):
        lease,scope=self.claim()
        with Store(self.path,self.fixtures) as other:
            other.stop()
            self.assertFalse(self.poll(scope))
            other.stop(value=False)
        self.assertFalse(self.poll(scope))
    def test_renew_finish_and_wrong_identity(self):
        lease,scope=self.claim()
        self.assertFalse(self.poll(replace(scope,_generation=scope._generation+1)))
        self.assertFalse(self.poll(replace(scope,_owner="wrong")))
        self.assertFalse(self.poll(replace(scope,project="beta")))
        self.store.renew(lease,seconds=30)
        self.assertTrue(self.poll(scope))
        self.assertEqual(self.store.finish(lease,observe(self.fixtures,lease["op"],lease["input"]))["status"],"DONE_VERIFIED")
        self.assertFalse(self.poll(scope))
    def test_expiry(self):
        lease,scope=self.claim(seconds=1)
        self.assertTrue(self.poll(scope))
        while time.time()<=lease["lease_until"]: time.sleep(.02)
        self.assertFalse(self.poll(scope))
    def test_transaction_guard_and_rollback(self):
        lease,scope=self.claim()
        class Abort(Exception): pass
        try:
            with self.store.tx():
                self.store.db.execute("UPDATE control SET stopped=1")
                self.assertFalse(scope.is_running())
                self.assertFalse(self.poll(scope))
                with self.assertRaises(Refusal): self.store.scope_for_lease(lease,"alpha")
                raise Abort
        except Abort: pass
        self.assertTrue(self.poll(scope))
        self.assertFalse(self.store.status()["global_stop"])
    def test_database_lock_refuses_bounded(self):
        lease,scope=self.claim()
        other=sqlite3.connect(self.path,timeout=0,isolation_level=None)
        try:
            other.execute("BEGIN EXCLUSIVE")
            start=time.monotonic()
            self.assertFalse(self.poll(scope))
            self.assertLess(time.monotonic()-start,1)
            other.execute("ROLLBACK")
        finally: other.close()
        self.assertTrue(self.poll(scope))
    def test_path_replacement_sticky_refusal(self):
        lease,scope=self.claim()
        old=self.path.with_name("old.sqlite")
        os.rename(self.path,old)
        shutil.copyfile(old,self.path)
        try:
            self.assertFalse(self.poll(scope))
        finally:
            self.path.unlink()
            os.rename(old,self.path)
        self.assertFalse(self.poll(scope))
        with self.assertRaises(Refusal): self.store.scope_for_lease(lease,"alpha")
    def test_close_revokes(self):
        lease,scope=self.claim()
        self.store.close()
        self.assertFalse(self.poll(scope))
    def test_concurrent_polls_serialized_fail_closed(self):
        lease,scope=self.claim()
        with self.store._scope_gate:
            answers=[self.pool.submit(scope.is_running) for _ in range(2)]
            self.assertEqual([x.result(timeout=2) for x in answers],[False,False])
        self.assertTrue(self.poll(scope))
