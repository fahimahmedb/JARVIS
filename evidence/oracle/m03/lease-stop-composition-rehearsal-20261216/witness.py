from __future__ import annotations
import hashlib, json, re, sqlite3, time, unittest, sys
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

# The source strings below are exact source slices, with terminal LF normalization.
SLICES = {}
SLICES['schema'] = r'''SCHEMA = """
CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
INSERT INTO control VALUES(1,0,0);
CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
CREATE TABLE tasks(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), op TEXT NOT NULL,
 input TEXT NOT NULL, source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL, priority INTEGER NOT NULL,
 capability TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PENDING','LEASED','DONE_VERIFIED','BLOCK','PARK','UNKNOWN')), owner TEXT, generation INTEGER NOT NULL DEFAULT 0,
 lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
);
CREATE TABLE receipts(task_id TEXT PRIMARY KEY REFERENCES tasks(id), generation INTEGER NOT NULL, evidence TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
CREATE TABLE quota(name TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0));
INSERT INTO quota VALUES('synthetic',2);
PRAGMA user_version=1;
"""
OPS = {"sha256", "line_count"}
CAPS = {"local", "mac"}
MAX_ATTEMPTS = 3
MAX_BYTES = 1024 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")

'''
SLICES['canonical'] = '''def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

'''
SLICES['lease'] = '''@dataclass(frozen=True)
class LeaseScope:
    """Typed, in-process project scope backed by one exact active lease."""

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
'''
SLICES['tx'] = '''    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
'''
SLICES['event'] = '''    def event(self, kind, task_id=None, **detail):
        self.db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",
                        (time.time(), kind, task_id, canonical(detail)))
'''
SLICES['active'] = '''    def _active(self, lease, now):
        row = self.db.execute("""
            SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop
            FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c WHERE t.id=?
        """, (lease["id"],)).fetchone()
        if (row is None or row["status"] != "LEASED" or row["owner"] != lease["owner"]
                or row["generation"] != lease["generation"] or row["lease_until"] <= now
                or row["project_stop"] or row["global_stop"]):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return row
'''
SLICES['claim'] = '''    def claim(self, owner, seconds=30.0, available=("local",), *, now=None, allowed_projects=None):
        if not SAFE_NAME.fullmatch(owner) or not 0 < seconds <= 3600 or not set(available) <= CAPS:
            raise Refusal("INVALID_LEASE")
        scoped=allowed_projects is not None
        if scoped:
            if not isinstance(allowed_projects,(tuple,list,frozenset)) or not 1<=len(allowed_projects)<=10 or not all(isinstance(p,str) and SAFE_NAME.fullmatch(p) for p in allowed_projects) or not available:
                raise Refusal("INVALID_WORKER_SCOPE")
            projects=tuple(sorted(set(allowed_projects)))
            project_where=" AND project IN ("+",".join("?" for _ in projects)+") AND capability IN ("+",".join("?" for _ in available)+")"
            selection_where=" AND t.project IN ("+",".join("?" for _ in projects)+") AND t.capability IN ("+",".join("?" for _ in available)+")"
            selection_args=projects+tuple(available)
        else:
            projects=()
            project_where=""
            selection_where=""
            selection_args=()
        with self.tx():
            now = time.time() if now is None else now
            if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                return None
            expired = self.db.execute("SELECT id,attempts FROM tasks WHERE status='LEASED' AND lease_until<=?"+project_where, (now,)+selection_args).fetchall()
            for row in expired:
                status = "BLOCK" if row["attempts"] >= MAX_ATTEMPTS else "PENDING"
                self.db.execute("UPDATE tasks SET status=?, owner=NULL, lease_until=NULL, reason='LEASE_EXPIRED' WHERE id=?", (status, row["id"]))
                self.event("LEASE_EXPIRED", row["id"], next=status)
            if not scoped:
                unavailable = self.db.execute("SELECT t.id,t.capability FROM tasks t JOIN projects p ON t.project=p.id WHERE t.status='PENDING' AND p.stopped=0").fetchall()
                for row in unavailable:
                    if row["capability"] not in available:
                        self.db.execute("UPDATE tasks SET status='PARK',reason='CAPABILITY_UNAVAILABLE' WHERE id=?", (row["id"],))
                        self.event("PARK", row["id"], reason="CAPABILITY_UNAVAILABLE")
            row = self.db.execute("""
                SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                WHERE t.status='PENDING' AND p.stopped=0
            """+selection_where+" ORDER BY p.last_served ASC,t.priority DESC,t.id ASC LIMIT 1",selection_args).fetchone()
            if row is None:
                return None
            self.db.execute("UPDATE control SET seq=seq+1 WHERE id=1")
            seq = self.db.execute("SELECT seq FROM control WHERE id=1").fetchone()[0]
            self.db.execute("UPDATE projects SET last_served=? WHERE id=?", (seq, row["project"]))
            self.db.execute("UPDATE tasks SET status='LEASED',owner=?,generation=generation+1,lease_until=?,attempts=attempts+1,reason=NULL WHERE id=?",
                            (owner, now+seconds, row["id"]))
            result = dict(self.db.execute("SELECT * FROM tasks WHERE id=?", (row["id"],)).fetchone())
            self.event("LEASED", row["id"], owner=owner, generation=result["generation"])
            return result
'''
SLICES['scope'] = r'''    def scope_for_lease(self, lease, expected_project: str) -> LeaseScope:
        """Bind an active claim to a trusted expected project and expose a fail-closed poll."""
        if (
            type(lease) is not dict
            or not isinstance(lease.get("id"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", lease["id"])
            or not isinstance(lease.get("project"), str)
            or not SAFE_NAME.fullmatch(lease["project"])
            or not isinstance(lease.get("owner"), str)
            or not SAFE_NAME.fullmatch(lease["owner"])
            or type(lease.get("generation")) is not int
            or lease["generation"] < 1
            or not isinstance(expected_project, str)
            or not SAFE_NAME.fullmatch(expected_project)
        ):
            raise Refusal("INVALID_LEASE_SCOPE")
        row = self._active(lease, time.time())
        if row["project"] != lease["project"] or row["project"] != expected_project:
            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
        return LeaseScope(self, row["id"], row["project"], row["owner"], row["generation"])
'''
SLICES['stop'] = '''    def stop(self, project=None, value=True):
        with self.tx():
            if project is None:
                self.db.execute("UPDATE control SET stopped=? WHERE id=1", (int(value),))
                where, args = "", ()
            else:
                if not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
                    raise Refusal("UNKNOWN_PROJECT")
                self.db.execute("UPDATE projects SET stopped=? WHERE id=?", (int(value), project))
                where, args = " AND project=?", (project,)
            if value:
                # A lease may already have produced an external effect without a durable receipt.
                # Quarantine it; RESUME must not automatically retry an ambiguous effect.
                self.db.execute("UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_EFFECT_OUTCOME_UNKNOWN' WHERE status='LEASED'" + where, args)
            self.event("STOP" if value else "RESUME", project=project)
'''
SLICES['old_stop'] = '''    def stop(self, project=None, value=True):
        with self.tx():
            if project is None:
                self.db.execute("UPDATE control SET stopped=? WHERE id=1", (int(value),))
                where, args = "", ()
            else:
                if not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
                    raise Refusal("UNKNOWN_PROJECT")
                self.db.execute("UPDATE projects SET stopped=? WHERE id=?", (int(value), project))
                where, args = " AND project=?", (project,)
            if value:
                # A stale worker cannot finalize after STOP, even after resume.
                self.db.execute("UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_REVOKED' WHERE status='LEASED'" + where, args)
            self.event("STOP" if value else "RESUME", project=project)
'''
EXPECTED = {'schema':(1349,'2144d1f3'),'canonical':(140,'d23bd48e'),'lease':(523,'e5d9c6a8'),'tx':(238,'aee38793'),'event':(210,'42868242'),'active':(586,'bea60684'),'claim':(3327,'41584df2'),'scope':(1101,'e76623df'),'stop':(1035,'d2186cde'),'old_stop':(914,'89101ebd')}
def fnv(s):
    h=2166136261
    for c in s: h=((h^ord(c))*16777619)&0xffffffff
    return f'{h:08x}'
for k,s in SLICES.items():
    assert (len(s),fnv(s))==EXPECTED[k], (k,len(s),fnv(s))
    print('SOURCE_SLICE',k,len(s),fnv(s),hashlib.sha256(s.encode()).hexdigest(),flush=True)
class Refusal(RuntimeError): pass
exec(SLICES['schema']+SLICES['canonical']+SLICES['lease'],globals())
for cls,stop in [('CandidateStore','stop'),('LegacyStore','old_stop')]:
    src=f'class {cls}:\n'+''.join(SLICES[n] for n in ('tx','event','active','claim','scope',stop))
    exec(src,globals())

def fixture(cls):
    s=cls();s.db=sqlite3.connect(':memory:',isolation_level=None);s.db.row_factory=sqlite3.Row
    s.db.execute('PRAGMA foreign_keys=ON');s.db.executescript(SCHEMA)
    s.db.executemany('INSERT INTO projects(id) VALUES(?)',[('p',),('q',)])
    return s

def seed(s,p,ident):
    s.db.execute("INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) VALUES(?,?,?,?,?,?,?,?,?,?)",(ident,p,'line_count','fixture','0'*64,'1','synthetic',0,'local','PENDING'))
    return ident

def get(s,ident):
    return dict(s.db.execute('SELECT * FROM tasks WHERE id=?',(ident,)).fetchone())

class CompositionTests(unittest.TestCase):
    def make(self,cls=CandidateStore):
        s=fixture(cls);self.addCleanup(s.db.close)
        return s
    def claim_scope(self,s,p='p',ident='a'*64):
        seed(s,p,ident);lease=s.claim('worker',seconds=60,allowed_projects=(p,));self.assertEqual(lease['id'],ident)
        scope=s.scope_for_lease(lease,p);self.assertTrue(scope.is_running());return lease,scope
    def test_legacy_requeues_same_task(self):
        s=self.make(LegacyStore);lease,scope=self.claim_scope(s);s.stop('p');s.stop('p',value=False)
        new=s.claim('new',seconds=60,allowed_projects=('p',));self.assertEqual(new['id'],lease['id']);self.assertFalse(scope.is_running());self.assertTrue(s.scope_for_lease(new,'p').is_running())
    def test_candidate_rejects_old_test_expectation(self):
        s=self.make();lease,scope=self.claim_scope(s);s.stop('p');s.stop('p',value=False)
        self.assertIsNone(s.claim('new',seconds=60,allowed_projects=('p',)))
        row=get(s,lease['id']);self.assertEqual((row['status'],row['reason'],row['generation'],row['owner'],row['lease_until']),('BLOCK','STOP_EFFECT_OUTCOME_UNKNOWN',lease['generation']+1,None,None));self.assertFalse(scope.is_running())
        with self.assertRaisesRegex(Refusal,'STALE_OR_STOPPED_LEASE'):s.scope_for_lease(lease,'p')
    def test_corrected_fixture_new_identity_only(self):
        s=self.make();lease,scope=self.claim_scope(s);s.stop('p');s.stop('p',value=False)
        self.assertIsNone(s.claim('new',seconds=60,allowed_projects=('p',)))
        fresh=seed(s,'p','b'*64);new=s.claim('new',seconds=60,allowed_projects=('p',));self.assertEqual(new['id'],fresh);self.assertNotEqual(new['id'],lease['id']);self.assertTrue(s.scope_for_lease(new,'p').is_running());self.assertFalse(scope.is_running());self.assertEqual(get(s,lease['id'])['status'],'BLOCK')
    def test_project_stop_does_not_invalidate_independent_live_scope(self):
        s=self.make();a,sa=self.claim_scope(s);b,sb=self.claim_scope(s,'q','b'*64);s.stop('p');self.assertFalse(sa.is_running());self.assertTrue(sb.is_running());s.stop('p',value=False);self.assertTrue(sb.is_running());self.assertEqual(get(s,b['id'])['generation'],b['generation'])
    def test_global_stop_blocks_both_active_scopes_but_not_fresh_pending_after_resume(self):
        s=self.make();a,sa=self.claim_scope(s);b,sb=self.claim_scope(s,'q','b'*64);fresh=seed(s,'q','c'*64);s.stop();self.assertFalse(sa.is_running());self.assertFalse(sb.is_running());self.assertIsNone(s.claim('new'));s.stop(value=False);new=s.claim('new');self.assertEqual(new['id'],fresh);self.assertTrue(s.scope_for_lease(new,'q').is_running());self.assertFalse(sa.is_running());self.assertFalse(sb.is_running());self.assertEqual(get(s,a['id'])['status'],'BLOCK');self.assertEqual(get(s,b['id'])['status'],'BLOCK')
    def test_stop_event_failure_is_atomic(self):
        s=self.make();a,sa=self.claim_scope(s);s.db.execute("CREATE TRIGGER reject_stop BEFORE INSERT ON events WHEN NEW.kind='STOP' BEGIN SELECT RAISE(ABORT,'fixture event failure'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError,'fixture event failure'):s.stop('p')
        self.assertTrue(sa.is_running());self.assertEqual(get(s,a['id'])['generation'],a['generation']);self.assertEqual(s.db.execute("SELECT stopped FROM projects WHERE id='p'").fetchone()[0],0);self.assertEqual(s.db.execute("SELECT COUNT(*) FROM events WHERE kind='STOP'").fetchone()[0],0)
    def test_expiry_residual_not_closed(self):
        s=self.make();a,sa=self.claim_scope(s);now=a['lease_until']+1;new=s.claim('new',seconds=60,now=now,allowed_projects=('p',));self.assertEqual(new['id'],a['id']);self.assertGreater(new['generation'],a['generation']);self.assertFalse(sa.is_running());self.assertEqual(s.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASE_EXPIRED'").fetchone()[0],1)
    def test_sqlite_integrity(self):
        s=self.make();self.claim_scope(s);s.stop('p');s.stop('p',value=False);self.assertEqual(s.db.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(s.db.execute('PRAGMA foreign_key_check').fetchall(),[])

if __name__=='__main__':
    print('CPython',sys.version.split()[0],'SQLite',sqlite3.sqlite_version,flush=True)
    unittest.main(verbosity=2)
