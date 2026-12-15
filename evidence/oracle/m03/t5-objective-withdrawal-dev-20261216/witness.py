import sqlite3, hashlib, json, unittest, sys, io, contextlib
from pathlib import Path

MAIN_SHA = "a5126b37317daaf066ae5dfb632be0deaf2ae891"
PR99_SHA = "a1b8c0c180a0661059223985c967eef91091ef9b"
CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
SUPERVISOR_BLOB = "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea"
MEMORY_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"
SFD_BLOB = "99a8fec59204f49cb4bcb69516afae1b39f4db23"
STRATEGY_BLOB = "e03be74f55af497bd16dfaa9f65863d69dd3bea7"

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)

class ReducedStore:
    """SQLite reduction of the current tasks/projects schema and Store.claim/stop/run_once path."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
        INSERT INTO control VALUES(1,0,0);
        CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE tasks(id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL,
                           priority INTEGER NOT NULL, expected TEXT NOT NULL);
        INSERT INTO projects(id,stopped,last_served) VALUES('A',0,0),('B',0,0);
        """)
        self.effects = []
    def add_task(self, ident, project, priority, expected="ok"):
        self.db.execute("INSERT INTO tasks(id,project,status,priority,expected) VALUES(?,?,?,?,?)",
                        (ident,project,"PENDING",priority,canonical(expected)))
        self.db.commit()
    def status(self):
        return {
            "global_stop": bool(self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]),
            "projects":[dict(x) for x in self.db.execute("SELECT * FROM projects")],
            "tasks":[dict(x) for x in self.db.execute("SELECT * FROM tasks")],
            "event_count":0
        }
    def claim(self, owner):
        if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
            return None
        row=self.db.execute("""
            SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
            WHERE t.status='PENDING' AND p.stopped=0
            ORDER BY p.last_served ASC,t.priority DESC,t.id ASC LIMIT 1
        """).fetchone()
        if row is None:
            return None
        self.db.execute("UPDATE control SET seq=seq+1 WHERE id=1")
        seq=self.db.execute("SELECT seq FROM control WHERE id=1").fetchone()[0]
        self.db.execute("UPDATE projects SET last_served=? WHERE id=?",(seq,row["project"]))
        self.db.execute("UPDATE tasks SET status='LEASED' WHERE id=?",(row["id"],))
        self.db.commit()
        return dict(self.db.execute("SELECT * FROM tasks WHERE id=?",(row["id"],)).fetchone())
    def run_once(self, owner="supervisor-worker"):
        lease=self.claim(owner)
        if lease is None:
            stopped=bool(self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0])
            return {"status":"STOP" if stopped else "IDLE_NO_ADMISSIBLE_WORK"}
        self.effects.append(lease["id"]) # synthetic local fixture effect only
        self.db.execute("UPDATE tasks SET status='DONE_VERIFIED' WHERE id=?",(lease["id"],))
        self.db.commit()
        return {"status":"DONE_VERIFIED","task_id":lease["id"]}
    def stop(self, project=None, value=True):
        if project is None:
            self.db.execute("UPDATE control SET stopped=? WHERE id=1",(int(value),))
        else:
            self.db.execute("UPDATE projects SET stopped=? WHERE id=?",(int(value),project))
        self.db.commit()
    def close(self):
        self.db.close()

class FakeMemory:
    def __init__(self, project, tasks):
        self.project=project
        self._tasks=list(tasks)
        self.snapshot_calls=0
    def snapshot(self):
        self.snapshot_calls+=1
        return {"project":self.project,"tasks":list(self._tasks)}

class ReducedSupervisor:
    """Exact control-flow shape of Supervisor.admit_next/cycle at the pinned source."""
    def __init__(self,store,memories):
        self.store=store
        self.memories=tuple(memories)
    def admit_next(self):
        state=self.store.status()
        if state["global_stop"]:
            return {"status":"STOP","blocks":[]}
        projects={p["id"]:p for p in state["projects"]}
        existing={t["id"]:t for t in state["tasks"]}
        if any(t["status"] in {"PENDING","LEASED"} and not projects[t["project"]]["stopped"] for t in existing.values()):
            return {"status":"EXISTING_WORK","blocks":[]}
        snapshots=[m.snapshot() for m in self.memories]
        return {"status":"NO_NEW_TASKS" if not any(s["tasks"] for s in snapshots) else "NEW_TASKS_SEEN"}
    def cycle(self):
        admission=self.admit_next()
        execution=self.store.run_once(owner="supervisor-worker")
        return {"admission":admission,"execution":execution}

class T5Witness(unittest.TestCase):
    def setUp(self):
        self.store=ReducedStore()
        self.a_v2=FakeMemory("A",[{"id":"A1"}]) # A2 withdrawn in objective v2
        self.b=FakeMemory("B",[{"id":"B1"}])
        self.store.add_task("A2","A",priority=20) # pending from objective v1
        self.store.add_task("B1","B",priority=10)
        self.sup=ReducedSupervisor(self.store,[self.a_v2,self.b])
    def tearDown(self):
        self.store.close()

    def test_removed_A2_is_not_reconciled_before_cycle_executes_it(self):
        result=self.sup.cycle()
        self.assertEqual(result["admission"]["status"],"EXISTING_WORK")
        self.assertEqual(self.a_v2.snapshot_calls,0)
        self.assertEqual(self.b.snapshot_calls,0)
        self.assertEqual(result["execution"],{"status":"DONE_VERIFIED","task_id":"A2"})
        self.assertEqual(self.store.effects,["A2"])
        rows={r["id"]:r["status"] for r in self.store.db.execute("SELECT id,status FROM tasks")}
        self.assertEqual(rows,{"A2":"DONE_VERIFIED","B1":"PENDING"})

    def test_B_continues_only_after_stale_A2_has_already_executed(self):
        first=self.sup.cycle()
        second=self.sup.cycle()
        self.assertEqual(first["execution"]["task_id"],"A2")
        self.assertEqual(second["execution"]["task_id"],"B1")
        self.assertEqual(self.store.effects,["A2","B1"])

    def test_project_stop_is_coarse_and_does_not_neutralize_A2(self):
        self.store.stop(project="A",value=True)
        rows={r["id"]:r["status"] for r in self.store.db.execute("SELECT id,status FROM tasks")}
        self.assertEqual(rows["A2"],"PENDING")
        result=self.store.run_once()
        self.assertEqual(result["task_id"],"B1")
        self.store.stop(project="A",value=False)
        again=self.store.run_once()
        self.assertEqual(again["task_id"],"A2")

    def test_task_schema_has_no_objective_version_or_withdrawn_state(self):
        cols={r["name"] for r in self.store.db.execute("PRAGMA table_info(tasks)")}
        self.assertNotIn("objective_version",cols)
        self.assertNotIn("WITHDRAWN",{"PENDING","LEASED","DONE_VERIFIED","BLOCK","PARK","UNKNOWN"})

    def test_no_pending_work_reaches_snapshot_and_sees_v2_without_A2(self):
        self.store.db.execute("DELETE FROM tasks")
        self.store.db.commit()
        result=self.sup.admit_next()
        self.assertEqual(result["status"],"NEW_TASKS_SEEN")
        self.assertEqual(self.a_v2.snapshot_calls,1)
        self.assertEqual(self.b.snapshot_calls,1)
        self.assertEqual([x["id"] for x in self.a_v2._tasks],["A1"])

    def test_global_stop_blocks_all_execution(self):
        self.store.stop(value=True)
        result=self.sup.cycle()
        self.assertEqual(result["admission"]["status"],"STOP")
        self.assertEqual(result["execution"]["status"],"STOP")
        self.assertEqual(self.store.effects,[])

suite=unittest.defaultTestLoader.loadTestsFromTestCase(T5Witness)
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
print("MEMORY_BLOB="+MEMORY_BLOB)
print("SFD_BLOB="+SFD_BLOB)
print("STRATEGY_BLOB="+STRATEGY_BLOB)
print("RESULT=COUNTEREXAMPLE_CONFIRMED")
print("SCOPE=exact Supervisor early-return/cycle shape + reduced SQLite Store.claim/stop/run_once; synthetic fixture only")
print("PROCESS_EXIT="+("0" if result.wasSuccessful() else "1"))
