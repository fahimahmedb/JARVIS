"""M03 lease-backed scope: reduced source-slice witness, not a package test."""
import re, sqlite3, time, unittest
from dataclasses import dataclass
from typing import Any

SOURCE_BASE = "b9c46a2903f9486bf77e11f99ee4ca429df0eeb8"
CORE_BLOB = "8d94f837c7c40f39e9478fda6715012883c5c6fe"
TESTS_BLOB = "fccd5edd90bbccb9e13f99ae159a18be4faf4953"
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")

class Refusal(RuntimeError): pass

@dataclass(frozen=True)
class LeaseScope:
    _store: Any
    task_id: str
    project: str
    _owner: str
    _generation: int
    def is_running(self) -> bool:
        try:
            row = self._store._active(
                {"id": self.task_id, "owner": self._owner, "generation": self._generation},
                time.time(),
            )
        except Refusal:
            return False
        return row["project"] == self.project

class StoreFixture:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE control(id INTEGER PRIMARY KEY, stopped INTEGER NOT NULL);
            INSERT INTO control VALUES(1,0);
            CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE tasks(id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL,
                owner TEXT, generation INTEGER NOT NULL DEFAULT 0, lease_until REAL);
            INSERT INTO projects(id,stopped) VALUES('p',0);
        """)
    def add(self, ident):
        self.db.execute("INSERT INTO tasks(id,project,status) VALUES(?,?,'PENDING')",(ident,"p"))
        self.db.commit()
    def claim(self, ident, owner="worker"):
        self.db.execute("UPDATE tasks SET status='LEASED',owner=?,generation=generation+1,lease_until=? WHERE id=? AND status='PENDING'",
                        (owner,time.time()+60,ident))
        self.db.commit()
        return dict(self.db.execute("SELECT * FROM tasks WHERE id=?",(ident,)).fetchone())
    # Exact Store._active body; only the SQL fixture is reduced.
    def _active(self, lease, now):
        row = self.db.execute("""
            SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop
            FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c WHERE t.id=?
        """,(lease["id"],)).fetchone()
        if (row is None or row["status"]!="LEASED" or row["owner"]!=lease["owner"]
                or row["generation"]!=lease["generation"] or row["lease_until"]<=now
                or row["project_stop"] or row["global_stop"]):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return row
    # Exact Store.scope_for_lease body from the pinned product blob.
    def scope_for_lease(self, lease, expected_project: str) -> LeaseScope:
        if (type(lease) is not dict or not isinstance(lease.get("id"),str)
            or not re.fullmatch(r"[a-f0-9]{64}",lease["id"])
            or not isinstance(lease.get("project"),str) or not SAFE_NAME.fullmatch(lease["project"])
            or not isinstance(lease.get("owner"),str) or not SAFE_NAME.fullmatch(lease["owner"])
            or type(lease.get("generation")) is not int or lease["generation"]<1
            or not isinstance(expected_project,str) or not SAFE_NAME.fullmatch(expected_project)):
            raise Refusal("INVALID_LEASE_SCOPE")
        row=self._active(lease,time.time())
        if row["project"]!=lease["project"] or row["project"]!=expected_project:
            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
        return LeaseScope(self,row["id"],row["project"],row["owner"],row["generation"])
    def stop(self, project=None, value=True):
        if project is None:
            self.db.execute("UPDATE control SET stopped=? WHERE id=1",(int(value),)); where,args="",""
        else:
            self.db.execute("UPDATE projects SET stopped=? WHERE id=?",(int(value),project)); where,args=" AND project=?",(project,)
        if value:
            self.db.execute("UPDATE tasks SET status='PENDING',owner=NULL,lease_until=NULL,generation=generation+1 WHERE status='LEASED'"+where,args if args else ())
        self.db.commit()
    def finish(self, lease):
        row=self._active(lease,time.time())
        self.db.execute("UPDATE tasks SET status='DONE_VERIFIED',owner=NULL,lease_until=NULL WHERE id=?",(row["id"],))
        self.db.commit()

class Tests(unittest.TestCase):
    def setUp(self):
        self.s=StoreFixture(); self.a="a"*64; self.s.add(self.a)
    def tearDown(self): self.s.db.close()
    def test_typed_frozen_scope_snapshots_claim(self):
        lease=self.s.claim(self.a); scope=self.s.scope_for_lease(lease,"p")
        self.assertIsInstance(scope,LeaseScope); self.assertTrue(scope.is_running())
        lease["project"]="q"; lease["owner"]="other"; lease["generation"]+=1
        self.assertTrue(scope.is_running())
        with self.assertRaises(AttributeError): scope.project="q"
    def test_mutated_project_wrong_grant_and_generation_refused(self):
        lease=self.s.claim(self.a); changed=dict(lease); changed["project"]="q"
        with self.assertRaisesRegex(Refusal,"M03_SCOPE_GRANT_MISMATCH"): self.s.scope_for_lease(changed,"q")
        with self.assertRaisesRegex(Refusal,"M03_SCOPE_GRANT_MISMATCH"): self.s.scope_for_lease(lease,"q")
        stale=dict(lease); stale["generation"]+=1
        with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"): self.s.scope_for_lease(stale,"p")
    def test_malformed_inputs_refused(self):
        lease=self.s.claim(self.a)
        for bad in (None,{},{"id":self.a,"project":"p","owner":"worker","generation":True}):
            with self.assertRaises(Refusal): self.s.scope_for_lease(bad,"p")
        with self.assertRaisesRegex(Refusal,"INVALID_LEASE_SCOPE"): self.s.scope_for_lease(lease,"../p")
    def test_database_project_drift_revokes(self):
        lease=self.s.claim(self.a); scope=self.s.scope_for_lease(lease,"p")
        self.s.db.execute("INSERT INTO projects(id,stopped) VALUES('q',0)")
        self.s.db.execute("UPDATE tasks SET project='q' WHERE id=?",(self.a,)); self.s.db.commit()
        self.assertFalse(scope.is_running())
    def test_expiry_revokes(self):
        lease=self.s.claim(self.a); scope=self.s.scope_for_lease(lease,"p")
        self.s.db.execute("UPDATE tasks SET lease_until=0 WHERE id=?",(self.a,)); self.s.db.commit()
        self.assertFalse(scope.is_running())
    def test_project_stop_resume_does_not_reopen_old_scope(self):
        lease=self.s.claim(self.a); scope=self.s.scope_for_lease(lease,"p")
        self.s.stop("p",True); self.assertFalse(scope.is_running())
        self.s.stop("p",False); self.assertFalse(scope.is_running())
        new=self.s.claim(self.a,"worker2"); self.assertTrue(self.s.scope_for_lease(new,"p").is_running())
    def test_global_stop_resume_does_not_reopen_old_scope(self):
        lease=self.s.claim(self.a); scope=self.s.scope_for_lease(lease,"p")
        self.s.stop(value=True); self.assertFalse(scope.is_running())
        self.s.stop(value=False); self.assertFalse(scope.is_running())
    def test_completion_revokes_scope(self):
        lease=self.s.claim(self.a); scope=self.s.scope_for_lease(lease,"p")
        self.s.finish(lease); self.assertFalse(scope.is_running())

def run(stream):
    return unittest.TextTestRunner(stream=stream,verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
