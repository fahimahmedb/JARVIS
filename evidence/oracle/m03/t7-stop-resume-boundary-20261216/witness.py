import json
import sqlite3
import unittest

MAIN_SHA = "ba0e05b868fd31e590a2e0458db3c1aee9e4152f"
PR99_SHA = "a1b8c0c180a0661059223985c967eef91091ef9b"
MAIN_CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
PR99_CORE_BLOB = "287a1b9677028362e1f81f05ed6c474952ae3080"
T7_PRIOR_RECEIPT_BLOB = "bd1e3166d10c8fda2f5d0bed017e0dde829fbc1e"
T7_PRIOR_WITNESS_BLOB = "cfee88d4f71927101ef82c279f4eb7be6caa18e4"

SCHEMA = """
CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
INSERT INTO control VALUES(1,0,0);
CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
INSERT INTO projects(id,stopped,last_served) VALUES('A',0,0);
CREATE TABLE tasks(
 id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL,
 priority INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 generation INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_until REAL, reason TEXT
);
CREATE TABLE receipts(task_id TEXT PRIMARY KEY, generation INTEGER NOT NULL, evidence TEXT NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL DEFAULT 0,
 kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
"""


class ExternalLedger:
    def __init__(self):
        self.applied = {}

    def apply(self, task_id):
        self.applied[task_id] = self.applied.get(task_id, 0) + 1
        return self.applied[task_id]


class ReducedStore:
    """Reduced SQLite model using the exact Store.stop and claim SQL decisions."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute(
            "INSERT INTO tasks(id,project,status,priority,attempts,generation) VALUES('A1','A','DONE_VERIFIED',30,1,1)"
        )
        self.db.execute("INSERT INTO receipts VALUES('A1',1,?)", (json.dumps({"verified": True}),))
        self.db.execute(
            "INSERT INTO tasks(id,project,status,priority,attempts,generation,owner,lease_until) "
            "VALUES('A2','A','LEASED',20,1,1,'worker-1',130)"
        )
        self.db.execute(
            "INSERT INTO tasks(id,project,status,priority,attempts,generation) VALUES('B1','A','PENDING',10,0,0)"
        )

    def event(self, kind, task_id=None, **detail):
        self.db.execute(
            "INSERT INTO events(kind,task_id,detail) VALUES(?,?,?)",
            (kind, task_id, json.dumps(detail, sort_keys=True)),
        )

    def stop(self, project=None, value=True):
        # Exact SQL/state transition from jarvis.core.Store.stop at pinned source.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if project is None:
                self.db.execute("UPDATE control SET stopped=? WHERE id=1", (int(value),))
                where, args = "", ()
            else:
                if not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
                    raise RuntimeError("UNKNOWN_PROJECT")
                self.db.execute("UPDATE projects SET stopped=? WHERE id=?", (int(value), project))
                where, args = " AND project=?", (project,)
            if value:
                self.db.execute(
                    "UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, "
                    "generation=generation+1, reason='STOP_REVOKED' WHERE status='LEASED'" + where,
                    args,
                )
            self.event("STOP" if value else "RESUME", project=project)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def claim(self, owner, seconds=30.0, now=100.0):
        # Exact relevant ordering and task transitions from jarvis.core.Store.claim.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                self.db.execute("COMMIT")
                return None
            expired = self.db.execute(
                "SELECT id,attempts FROM tasks WHERE status='LEASED' AND lease_until<=?", (now,)
            ).fetchall()
            for row in expired:
                status = "BLOCK" if row["attempts"] >= 3 else "PENDING"
                self.db.execute(
                    "UPDATE tasks SET status=?, owner=NULL, lease_until=NULL, reason='LEASE_EXPIRED' WHERE id=?",
                    (status, row["id"]),
                )
                self.event("LEASE_EXPIRED", row["id"], next=status)
            row = self.db.execute("""
                SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                WHERE t.status='PENDING' AND p.stopped=0
                ORDER BY p.last_served ASC,t.priority DESC,t.id ASC LIMIT 1
            """).fetchone()
            if row is None:
                self.db.execute("COMMIT")
                return None
            self.db.execute("UPDATE control SET seq=seq+1 WHERE id=1")
            seq = self.db.execute("SELECT seq FROM control WHERE id=1").fetchone()[0]
            self.db.execute("UPDATE projects SET last_served=? WHERE id=?", (seq, row["project"]))
            self.db.execute(
                "UPDATE tasks SET status='LEASED',owner=?,generation=generation+1,lease_until=?,"
                "attempts=attempts+1,reason=NULL WHERE id=?",
                (owner, now + seconds, row["id"]),
            )
            result = dict(self.db.execute("SELECT * FROM tasks WHERE id=?", (row["id"],)).fetchone())
            self.event("LEASED", row["id"], owner=owner, generation=result["generation"])
            self.db.execute("COMMIT")
            return result
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def task(self, task_id):
        return dict(self.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())

    def receipt(self, task_id):
        row = self.db.execute("SELECT * FROM receipts WHERE task_id=?", (task_id,)).fetchone()
        return None if row is None else dict(row)

    def close(self):
        self.db.close()


class T7StopResumeWitness(unittest.TestCase):
    def test_stop_after_effect_requeues_ambiguous_lease_and_resume_reexecutes(self):
        store = ReducedStore()
        ledger = ExternalLedger()
        try:
            first_effect_count = ledger.apply("A2")  # effect completed; finish/receipt has not happened
            self.assertEqual(first_effect_count, 1)
            store.stop(value=True)
            after_stop = store.task("A2")
            self.assertEqual(after_stop["status"], "PENDING")
            self.assertIsNone(after_stop["owner"])
            self.assertIsNone(after_stop["lease_until"])
            self.assertEqual(after_stop["generation"], 2)
            self.assertEqual(after_stop["reason"], "STOP_REVOKED")
            self.assertIsNone(store.claim("worker-during-stop", now=101))
            store.stop(value=False)
            second = store.claim("worker-after-resume", now=102)
            self.assertEqual(second["id"], "A2")
            self.assertEqual(second["generation"], 3)
            self.assertEqual(second["attempts"], 2)
            self.assertEqual(ledger.apply("A2"), 2)
            self.assertEqual(ledger.applied["A2"], 2)
        finally:
            store.close()

    def test_store_state_after_stop_is_identical_before_or_after_external_effect(self):
        before_effect = ReducedStore()
        after_effect = ReducedStore()
        ledger = ExternalLedger()
        try:
            ledger.apply("A2")  # only the second scenario has an external effect
            before_effect.stop(value=True)
            after_effect.stop(value=True)
            self.assertEqual(before_effect.task("A2"), after_effect.task("A2"))
            self.assertEqual(before_effect.task("A2")["status"], "PENDING")
            self.assertEqual(before_effect.task("A2")["reason"], "STOP_REVOKED")
            self.assertEqual(ledger.applied["A2"], 1)
        finally:
            before_effect.close()
            after_effect.close()

    def test_stop_preserves_prior_verified_receipt_and_keeps_B_pending(self):
        store = ReducedStore()
        try:
            receipt_before = store.receipt("A1")
            store.stop(value=True)
            self.assertEqual(store.receipt("A1"), receipt_before)
            self.assertEqual(store.task("B1")["status"], "PENDING")
            store.stop(value=False)
            next_task = store.claim("worker-after-resume", now=102)
            self.assertEqual(next_task["id"], "A2")
            self.assertEqual(store.receipt("A1"), receipt_before)
            self.assertEqual(store.task("B1")["status"], "PENDING")
        finally:
            store.close()

    def test_stop_blocks_claim_while_set_but_does_not_quarantine_ambiguous_task(self):
        store = ReducedStore()
        try:
            store.stop(value=True)
            self.assertIsNone(store.claim("worker-during-stop", now=101))
            self.assertEqual(store.task("A2")["status"], "PENDING")
            self.assertEqual(store.task("A2")["reason"], "STOP_REVOKED")
        finally:
            store.close()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(T7StopResumeWitness)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    import sys
    print("PYTHON_VERSION=" + sys.version.split()[0])
    print("MAIN_SHA=" + MAIN_SHA)
    print("PR99_SHA=" + PR99_SHA)
    print("MAIN_CORE_BLOB=" + MAIN_CORE_BLOB)
    print("PR99_CORE_BLOB=" + PR99_CORE_BLOB)
    print("PRIOR_T7_RECEIPT_BLOB=" + T7_PRIOR_RECEIPT_BLOB)
    print("PRIOR_T7_WITNESS_BLOB=" + T7_PRIOR_WITNESS_BLOB)
    print("RESULT=STOP_RESUME_AMBIGUOUS_EFFECT_REPLAY_REPRODUCED")
    print("SCOPE=reduced SQLite using exact Store.stop and claim SQL; synthetic external ledger; no product package/runtime/external effect")
    raise SystemExit(0 if result.wasSuccessful() else 1)
