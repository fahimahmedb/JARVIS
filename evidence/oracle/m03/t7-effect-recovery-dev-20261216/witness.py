import sqlite3, hashlib, json, unittest, sys, io, contextlib, tempfile
from pathlib import Path

MAIN_SHA = "b5efeaa47ccfcd24d294691df024e0be54174dfc"
PR99_SHA = "a1b8c0c180a0661059223985c967eef91091ef9b"
CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
SUPERVISOR_BLOB = "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea"
TEST_CORE_BLOB = "0303c29c02013be95ea3c1a92c299d8961d25855"
SFD_BLOB = "99a8fec59204f49cb4bcb69516afae1b39f4db23"
STRATEGY_BLOB = "e03be74f55af497bd16dfaa9f65863d69dd3bea7"
MAX_ATTEMPTS = 3

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

class ExternalLedger:
    """Synthetic external system that persists across Store process restarts."""
    def __init__(self):
        self.applied = {}
    def apply(self, task_id):
        self.applied[task_id] = self.applied.get(task_id, 0) + 1
        return {"task_id": task_id, "effect_count": self.applied[task_id]}

class ReducedStore:
    """SQLite reduction of the exact lease-expiry/claim/receipt decision; no external-ledger integration."""
    def __init__(self, path, initialize=False):
        self.path = str(path)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        if initialize:
            self.db.executescript("""
            CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
            INSERT INTO control VALUES(1,0,0);
            CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE tasks(id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL,
                priority INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                generation INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_until REAL, reason TEXT);
            CREATE TABLE receipts(task_id TEXT PRIMARY KEY, generation INTEGER NOT NULL, evidence TEXT NOT NULL);
            CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, task_id TEXT, detail TEXT);
            INSERT INTO projects(id,stopped,last_served) VALUES('P',0,0);
            """)
            self.db.commit()
    def add_task(self, ident, status="PENDING", priority=10):
        self.db.execute("INSERT INTO tasks(id,project,status,priority) VALUES(?,?,?,?)",
                        (ident,"P",status,priority))
        self.db.commit()
    def add_receipt(self, ident, generation=1):
        self.db.execute("INSERT INTO receipts VALUES(?,?,?)",(ident,generation,canonical({"verified":True})))
        self.db.commit()
    def claim(self, owner, seconds=1.0, now=100.0):
        with self.db:
            if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                return None
            expired=self.db.execute("SELECT id,attempts FROM tasks WHERE status='LEASED' AND lease_until<=?",(now,)).fetchall()
            for row in expired:
                status="BLOCK" if row["attempts"]>=MAX_ATTEMPTS else "PENDING"
                self.db.execute("UPDATE tasks SET status=?,owner=NULL,lease_until=NULL,reason='LEASE_EXPIRED' WHERE id=?",
                                (status,row["id"]))
                self.db.execute("INSERT INTO events(kind,task_id,detail) VALUES('LEASE_EXPIRED',?,?)",
                                (row["id"],status))
            row=self.db.execute("""
                SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                WHERE t.status='PENDING' AND p.stopped=0
                ORDER BY p.last_served ASC,t.priority DESC,t.id ASC LIMIT 1
            """).fetchone()
            if row is None:
                return None
            self.db.execute("UPDATE control SET seq=seq+1 WHERE id=1")
            seq=self.db.execute("SELECT seq FROM control WHERE id=1").fetchone()[0]
            self.db.execute("UPDATE projects SET last_served=? WHERE id='P'",(seq,))
            self.db.execute("UPDATE tasks SET status='LEASED',owner=?,generation=generation+1,lease_until=?,attempts=attempts+1,reason=NULL WHERE id=?",
                            (owner,now+seconds,row["id"]))
            self.db.execute("INSERT INTO events(kind,task_id,detail) VALUES('LEASED',?,?)",(row["id"],owner))
            return dict(self.db.execute("SELECT * FROM tasks WHERE id=?",(row["id"],)).fetchone())
    def finish(self, lease):
        with self.db:
            self.db.execute("UPDATE tasks SET status='DONE_VERIFIED',owner=NULL,lease_until=NULL WHERE id=?",(lease["id"],))
            self.db.execute("INSERT INTO receipts VALUES(?,?,?)",(lease["id"],lease["generation"],canonical({"fixture_observation":"PASS"})))
            self.db.execute("INSERT INTO events(kind,task_id,detail) VALUES('DONE_VERIFIED',?,?)",(lease["id"],"local fixture receipt"))
    def status(self, ident):
        task=dict(self.db.execute("SELECT * FROM tasks WHERE id=?",(ident,)).fetchone())
        receipts=self.db.execute("SELECT count(*) FROM receipts WHERE task_id=?",(ident,)).fetchone()[0]
        return task,receipts
    def close(self):
        self.db.close()

class T7Witness(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"store.sqlite"
        self.store=ReducedStore(self.path,initialize=True)
        self.ledger=ExternalLedger()
        self.store.add_task("A1",status="DONE_VERIFIED",priority=30)
        self.store.add_receipt("A1")
        self.store.add_task("A2",status="PENDING",priority=20)
        self.store.add_task("B",status="PENDING",priority=10)
    def tearDown(self):
        try: self.store.close()
        except Exception: pass
        self.tmp.cleanup()

    def test_crash_after_A2_effect_before_receipt_reclaims_and_repeats_A2(self):
        first=self.store.claim("worker-1",seconds=1,now=100)
        self.assertEqual(first["id"],"A2")
        self.assertEqual(first["attempts"],1)
        self.ledger.apply("A2") # native-effect boundary; process crashes before finish()
        task,receipts=self.store.status("A2")
        self.assertEqual(task["status"],"LEASED")
        self.assertEqual(receipts,0)
        self.store.close() # simulated process exit; SQLite state persists
        self.store=ReducedStore(self.path,initialize=False)
        second=self.store.claim("worker-2",seconds=10,now=102)
        self.assertEqual(second["id"],"A2")
        self.assertEqual(second["attempts"],2)
        self.assertEqual(second["generation"],2)
        self.ledger.apply("A2") # blind second effect; no ledger query in claim()
        self.assertEqual(self.ledger.applied["A2"],2)
        task,receipts=self.store.status("A2")
        self.assertEqual(task["status"],"LEASED")
        self.assertEqual(receipts,0)
        a1,a1_receipts=self.store.status("A1")
        self.assertEqual(a1["status"],"DONE_VERIFIED")
        self.assertEqual(a1_receipts,1)

    def test_after_max_attempts_expiry_status_is_BLOCK_not_UNKNOWN(self):
        lease=self.store.claim("worker-1",seconds=1,now=100)
        self.assertEqual(lease["id"],"A2")
        self.ledger.apply("A2")
        self.store.close()
        self.store=ReducedStore(self.path,initialize=False)
        lease=self.store.claim("worker-2",seconds=1,now=102)
        self.assertEqual(lease["attempts"],2)
        self.ledger.apply("A2")
        self.store.close()
        self.store=ReducedStore(self.path,initialize=False)
        lease=self.store.claim("worker-3",seconds=1,now=104)
        self.assertEqual(lease["attempts"],3)
        self.ledger.apply("A2")
        self.store.close()
        self.store=ReducedStore(self.path,initialize=False)
        next_lease=self.store.claim("worker-4",seconds=1,now=106)
        self.assertEqual(next_lease["id"],"B")
        task,receipts=self.store.status("A2")
        self.assertEqual(task["status"],"BLOCK")
        self.assertEqual(receipts,0)
        self.assertEqual(self.ledger.applied["A2"],3)

    def test_B_remains_pending_and_A1_verified_receipt_is_preserved(self):
        first=self.store.claim("worker-1",seconds=1,now=100)
        self.ledger.apply("A2")
        self.store.close()
        self.store=ReducedStore(self.path,initialize=False)
        second=self.store.claim("worker-2",seconds=10,now=102)
        self.ledger.apply("A2")
        self.store.finish(second)
        b=self.store.claim("worker-3",seconds=10,now=103)
        self.assertEqual(b["id"],"B")
        a1,a1_receipts=self.store.status("A1")
        self.assertEqual((a1["status"],a1_receipts),("DONE_VERIFIED",1))
        self.assertEqual(self.ledger.applied["A2"],2)

    def test_store_recovery_has_no_external_ledger_or_idempotency_field(self):
        tables={r["name"] for r in self.store.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        task_columns={r["name"] for r in self.store.db.execute("PRAGMA table_info(tasks)")}
        self.assertNotIn("external_effects",tables)
        self.assertNotIn("idempotency_key",task_columns)
        self.assertNotIn("external_ledger_ref",task_columns)

    def test_global_stop_blocks_reclaim_but_does_not_reconcile_effect(self):
        first=self.store.claim("worker-1",seconds=1,now=100)
        self.ledger.apply("A2")
        self.store.db.execute("UPDATE control SET stopped=1 WHERE id=1")
        self.store.db.commit()
        self.store.close()
        self.store=ReducedStore(self.path,initialize=False)
        lease=self.store.claim("worker-2",seconds=10,now=102)
        self.assertIsNone(lease)
        task,receipts=self.store.status("A2")
        self.assertEqual(task["status"],"LEASED")
        self.assertEqual(receipts,0)
        self.assertEqual(self.ledger.applied["A2"],1)

suite=unittest.defaultTestLoader.loadTestsFromTestCase(T7Witness)
buf=io.StringIO()
with contextlib.redirect_stdout(buf),contextlib.redirect_stderr(buf):
    result=unittest.TextTestRunner(verbosity=2).run(suite)
log=buf.getvalue()
print(log)
print("PYTHON_VERSION="+sys.version.split()[0])
print("MAIN_SHA="+MAIN_SHA)
print("PR99_SHA="+PR99_SHA)
print("CORE_BLOB="+CORE_BLOB)
print("SUPERVISOR_BLOB="+SUPERVISOR_BLOB)
print("TEST_CORE_BLOB="+TEST_CORE_BLOB)
print("SFD_BLOB="+SFD_BLOB)
print("STRATEGY_BLOB="+STRATEGY_BLOB)
print("RESULT=COUNTEREXAMPLE_CONFIRMED")
print("SCOPE=reduced SQLite lease-expiry/claim/receipt path with synthetic external ledger; not native runtime or actual external effect")
print("PROCESS_EXIT="+("0" if result.wasSuccessful() else "1"))
