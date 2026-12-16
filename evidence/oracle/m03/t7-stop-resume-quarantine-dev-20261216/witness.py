import sqlite3
import unittest

SCHEMA = """
CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
INSERT INTO control VALUES(1,0,0);
CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
CREATE TABLE tasks(
 id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL,
 owner TEXT, generation INTEGER NOT NULL DEFAULT 0, lease_until REAL,
 attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
);
CREATE TABLE receipts(task_id TEXT PRIMARY KEY, evidence TEXT NOT NULL);
"""

def make_db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    db.execute("INSERT INTO projects(id,stopped) VALUES('A',0),('B',0)")
    db.execute("INSERT INTO tasks(id,project,status) VALUES('A2','A','PENDING'),('B1','B','PENDING'),('DONE','B','DONE_VERIFIED')")
    db.execute("INSERT INTO receipts(task_id,evidence) VALUES('DONE','verified')")
    return db

def claim(db, owner, project=None):
    if db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
        return None
    where = " AND t.project=?" if project else ""
    args = (project,) if project else ()
    row = db.execute(
        "SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id "
        "WHERE t.status='PENDING' AND p.stopped=0" + where +
        " ORDER BY p.last_served ASC,t.id ASC LIMIT 1", args
    ).fetchone()
    if row is None:
        return None
    db.execute("UPDATE tasks SET status='LEASED',owner=?,generation=generation+1 WHERE id=?",
               (owner,row["id"]))
    db.commit()
    return dict(db.execute("SELECT * FROM tasks WHERE id=?",(row["id"],)).fetchone())

def stop_legacy(db, project=None, value=True):
    if project is None:
        db.execute("UPDATE control SET stopped=? WHERE id=1",(int(value),))
        where,args="",()
    else:
        db.execute("UPDATE projects SET stopped=? WHERE id=?",(int(value),project))
        where,args=" AND project=?",(project,)
    if value:
        db.execute("UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_REVOKED' WHERE status='LEASED'"+where,args)
    db.commit()

def stop_fixed(db, project=None, value=True):
    # Exact Store.stop control/project gate, with ambiguous in-flight work quarantined.
    if project is None:
        db.execute("UPDATE control SET stopped=? WHERE id=1",(int(value),))
        where,args="",()
    else:
        db.execute("UPDATE projects SET stopped=? WHERE id=?",(int(value),project))
        where,args=" AND project=?",(project,)
    if value:
        db.execute("UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_EFFECT_OUTCOME_UNKNOWN' WHERE status='LEASED'"+where,args)
    db.commit()

class Refusal(RuntimeError):
    pass

def finish(db, lease):
    row=db.execute("SELECT status,owner,generation FROM tasks WHERE id=?",(lease["id"],)).fetchone()
    if (row is None or row["status"]!="LEASED" or row["owner"]!=lease["owner"]
            or row["generation"]!=lease["generation"]):
        raise Refusal("STALE_OR_STOPPED_LEASE")
    return "DONE"

class StopResumeQuarantineTests(unittest.TestCase):
    def test_legacy_stop_resume_reproduces_second_claim(self):
        db=make_db()
        first=claim(db,"worker")
        self.assertEqual(first["id"],"A2")
        effects={"A2":1}  # synthetic external effect happened before durable receipt
        stop_legacy(db,value=True)
        self.assertIsNone(claim(db,"worker2"))
        stop_legacy(db,value=False)
        second=claim(db,"worker2")
        self.assertEqual(second["id"],"A2")
        effects["A2"]+=1
        self.assertEqual(effects["A2"],2)

    def test_fixed_global_stop_quarantines_ambiguous_task_and_preserves_B(self):
        db=make_db()
        first=claim(db,"worker")
        self.assertEqual(first["id"],"A2")
        effects={"A2":1}
        stop_fixed(db,value=True)
        row=db.execute("SELECT status,reason,generation FROM tasks WHERE id='A2'").fetchone()
        self.assertEqual((row["status"],row["reason"]),("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN"))
        self.assertEqual(row["generation"],first["generation"]+1)
        self.assertIsNone(claim(db,"worker2"))
        stop_fixed(db,value=False)
        second=claim(db,"worker2")
        self.assertEqual(second["id"],"B1")
        self.assertEqual(effects["A2"],1)
        self.assertEqual(db.execute("SELECT evidence FROM receipts WHERE task_id='DONE'").fetchone()[0],"verified")
        self.assertEqual(db.execute("SELECT status FROM tasks WHERE id='A2'").fetchone()[0],"BLOCK")

    def test_fixed_project_stop_quarantines_only_project_A(self):
        db=make_db()
        first=claim(db,"worker")
        self.assertEqual(first["id"],"A2")
        stop_fixed(db,project="A",value=True)
        b=claim(db,"worker-B")
        self.assertEqual(b["id"],"B1")
        stop_fixed(db,project="A",value=False)
        self.assertIsNone(claim(db,"worker-A",project="A"))
        self.assertEqual(db.execute("SELECT status FROM tasks WHERE id='A2'").fetchone()[0],"BLOCK")

    def test_stale_worker_cannot_finalize_after_quarantine(self):
        db=make_db()
        first=claim(db,"worker")
        stop_fixed(db,value=True)
        row=db.execute("SELECT status,owner,generation FROM tasks WHERE id=?",(first["id"],)).fetchone()
        self.assertNotEqual(row["status"],"LEASED")
        self.assertIsNone(row["owner"])
        self.assertGreater(row["generation"],first["generation"])
        with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
            finish(db,first)

    def test_inflight_effect_after_stop_is_not_replayed(self):
        db=make_db()
        first=claim(db,"worker")
        self.assertEqual(first["id"],"A2")
        effects={"A2":0}
        stop_fixed(db,value=True)
        effects["A2"]+=1  # STOP cannot cancel an already-running external effect.
        with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
            finish(db,first)
        stop_fixed(db,value=False)
        second=claim(db,"worker2")
        self.assertEqual(second["id"],"B1")
        self.assertEqual(effects["A2"],1)
        self.assertEqual(db.execute("SELECT status FROM tasks WHERE id='A2'").fetchone()[0],"BLOCK")

if __name__ == "__main__":
    unittest.main(verbosity=2)
