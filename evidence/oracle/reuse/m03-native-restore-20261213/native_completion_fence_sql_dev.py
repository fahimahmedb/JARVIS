"""M03 DEV witness: exact native completion SQL + stricter worker CAS predicate.
No live database, handler, model, remote worker, or production mutation.
Standalone use: python -I -B native_completion_fence_sql_dev.py /path/to/kanban_db.py
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

PIN = "a2d337774b868f194f93f445f844ecc9c4b8d814"
FENCE = """
 AND status = 'running'
 AND claim_lock = ?
 AND claim_expires >= ?
 AND EXISTS (
   SELECT 1 FROM task_runs r
   WHERE r.id = tasks.current_run_id
     AND r.task_id = tasks.id
     AND r.status = 'running'
     AND r.ended_at IS NULL
     AND r.claim_lock = tasks.claim_lock
     AND r.claim_expires >= ?
 )
"""

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def extract(raw):
    require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == PIN,
            "SOURCE_PIN")
    tree = ast.parse(raw)
    schema = next(ast.literal_eval(n.value) for n in tree.body
                  if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SCHEMA_SQL" for t in n.targets))
    func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "complete_task")
    sql = next(ast.literal_eval(n.value) for n in ast.walk(func)
               if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "sql" for t in n.targets))
    extra = next(ast.literal_eval(n.value) for n in ast.walk(func)
                 if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == "sql")
    require(extra == " AND current_run_id = ?", "SOURCE_RUN_CAS")
    return schema, sql + extra

def run(schema, native):
    print("SOURCE_BLOB", PIN, flush=True)
    print("SCHEMA_SHA256", hashlib.sha256(schema.encode()).hexdigest(), flush=True)
    print("NATIVE_RUN_CAS_SHA256", hashlib.sha256(native.encode()).hexdigest(), flush=True)
    print("PYTHON", sys.version.split()[0], "SQLITE", sqlite3.sqlite_version, flush=True)
    now = 2000000000  # frozen synthetic wall-clock; no clock changes on host
    cases = [
      ("valid", {}, {}, "lock-a", 1, 1),
      ("task_expired", {"claim_expires":now-1}, {}, "lock-a", 1, 0),
      ("run_expired", {}, {"claim_expires":now-1}, "lock-a", 1, 0),
      ("task_null_lease", {"claim_expires":None}, {}, "lock-a", 1, 0),
      ("wrong_claim", {}, {}, "lock-b", 1, 0),
      ("divergent_run_claim", {}, {"claim_lock":"lock-b"}, "lock-a", 1, 0),
      ("foreign_run", {}, {"task_id":"other"}, "lock-a", 1, 0),
      ("run_ended", {}, {"ended_at":now-1}, "lock-a", 1, 0),
      ("run_not_running", {}, {"status":"released"}, "lock-a", 1, 0),
      ("task_blocked_stale_pointer", {"status":"blocked"}, {}, "lock-a", 1, 0),
      ("task_reclaimed", {"current_run_id":2}, {}, "lock-a", 0, 0),
      ("lease_boundary", {"claim_expires":now}, {"claim_expires":now}, "lock-a", 1, 1),
    ]
    with tempfile.TemporaryDirectory(prefix="jarvis-m03-cas-dev-") as directory:
        path=Path(directory)/"fixture.db"
        with sqlite3.connect(path) as c:
            c.executescript(schema)
        def reset(task_delta, run_delta):
            with sqlite3.connect(path) as c:
                c.execute("DELETE FROM tasks")
                c.execute("DELETE FROM task_runs")
                t=dict(id="task",title="synthetic",status="running",created_at=now-20,
                       current_run_id=1,claim_lock="lock-a",claim_expires=now+20)
                r=dict(id=1,task_id="task",status="running",started_at=now-10,
                       claim_lock="lock-a",claim_expires=now+20)
                for table,values,delta in (("tasks",t,task_delta),("task_runs",r,run_delta)):
                    values.update(delta)
                    c.execute("INSERT INTO "+table+" ("+",".join(values)+") VALUES ("+
                              ",".join("?" for _ in values)+")",tuple(values.values()))
        def apply(guarded, lock):
            with sqlite3.connect(path, isolation_level=None) as c:
                c.execute("BEGIN IMMEDIATE")
                before = c.execute("SELECT status, result, claim_lock FROM tasks WHERE id='task'").fetchone()
                args=("proof",now,"task",1)
                if guarded:
                    args+= (lock,now,now)
                count=c.execute(native+(FENCE if guarded else ""),args).rowcount
                after=c.execute("SELECT status, result, claim_lock FROM tasks WHERE id='task'").fetchone()
                require(after==(("done","proof",None) if count else before),"STATE")
                c.execute("COMMIT")
                return count
        for label, td, rd, lock, expected_native, expected_candidate in cases:
            reset(td,rd)
            a=apply(False,lock)
            reset(td,rd)
            b=apply(True,lock)
            require((a,b)==(expected_native,expected_candidate),"CASE:"+label)
            print("CASE",label,"native",a,"candidate",b,flush=True)
        reset({}, {})
        # A separate controller transaction changes the lease before the candidate write.
        # This is not a real STOP event; it models revocation on the existing board.
        with sqlite3.connect(path) as other:
            other.execute("UPDATE tasks SET claim_lock='new-lock' WHERE id='task'")
        require(apply(True,"lock-a")==0,"REVOKE_BEFORE_WRITE")
        print("PASS_REVOKE_BEFORE_WRITE",flush=True)
        reset({}, {})
        require(apply(True,"lock-a")==1 and apply(True,"lock-a")==0,"DUPLICATE")
        print("PASS_DUPLICATE_NO_SECOND_UPDATE",flush=True)
        with sqlite3.connect(path) as c:
            require(c.execute("PRAGMA integrity_check").fetchone()[0]=="ok","INTEGRITY")
        print("PASS_SQLITE_INTEGRITY",flush=True)
    require(not path.exists(),"SCRATCH_CLEANUP")
    print("PASS_SCRATCH_CLEANUP",flush=True)
    print("PASS_SCOPE_M03_NATIVE_COMPLETION_CAS_SQL_COMPONENT_ONLY 14/14",flush=True)

if __name__=="__main__":
    run(*extract(Path(sys.argv[1]).read_bytes()))
