"""M03 opt-in fenced completion candidate for LOCAL-ONLY controller receipts.

No runtime installation. Existing callers unchanged; no PR contract bypass,
arbitrary metadata, artifact handoff, or manual force on the strict route.
Run: python -I -B native_completion_fence_patch_dev.py DB_SOURCE CONNECT_SOURCE ACCEPTANCE_SOURCE
Emit full-source patch: add --patch (all source pins checked).
"""
from __future__ import annotations
import ast
import contextlib
import difflib
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time
import types
from typing import Any, Iterable, Optional

PINS = ("a2d337774b868f194f93f445f844ecc9c4b8d814",
        "3da95d714ed5fd1323acb2fb54e711127f7722b5",
        "bbc56b6725c20c2f97bb88d3a879715b23d6572e")
NAMES = ("_append_event","_end_run","_first_line","_json_or_null","_current_run_id",
         "_synthesize_ended_run","_parents_satisfied","_claim_is_live","complete_task",
         "_gate_created_cards","_substantive_text","_gate_empty_completion",
         "_completed_event_payload","_cleaned_artifact_paths","_merge_completion_prose_artifacts")
FENCE = """ AND status = 'running'
 AND COALESCE(completion_contract, '') IN ('', 'local-only')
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
 )"""

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def once(s, old, new):
    require(s.count(old)==1, "PATCH_ANCHOR:"+old)
    return s.replace(old,new,1)

def patch_complete(s):
    s=once(s,"    fire_lifecycle_hook: bool = True, force: bool = False,\n",
           "    fire_lifecycle_hook: bool = True, force: bool = False,\n    expected_claim_lock: Any = _UNSET,\n")
    s=once(s,"    now = int(time.time())\n    # Cheap pre-check",
           """    # Opt-in only for an externally bound controller's local comparison.
    # An explicitly missing claim never falls back to the manual route.
    claim_fenced = expected_claim_lock is not _UNSET
    if claim_fenced and (
        type(expected_run_id) is not int or expected_run_id <= 0
        or type(expected_claim_lock) is not str or not expected_claim_lock.strip()
        or force or metadata is not None or created_cards is not None
        or not (_substantive_text(summary) or _substantive_text(result))
    ):
        return False
    now = int(time.time())
    # Cheap pre-check""")
    s=once(s,"    acceptance = prepare_acceptance(conn, task_id, expected_run_id, metadata)\n",
           """    # The native PR prepare step can bind a contract BEFORE the terminal
    # transaction. The strict route refuses non-local contracts in its atomic
    # UPDATE and never enters that step. Existing callers are unchanged.
    if claim_fenced and metadata is not None:
        return False
    acceptance = None if claim_fenced else prepare_acceptance(conn, task_id, expected_run_id, metadata)
""")
    s=once(s,'        sql = """\n                UPDATE tasks',
           '        if claim_fenced:\n            now = int(time.time())  # authority time inside the write lock\n        sql = """\n                UPDATE tasks')
    s=once(s,"        if conn.execute(sql, params).rowcount != 1:\n",
           "        if claim_fenced:\n            sql += "+repr(FENCE)+"\n"
           "            params = (*params, expected_claim_lock, now, now)\n"
           "        if conn.execute(sql, params).rowcount != 1:\n")
    return s

def sha(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

def extract(raws):
    for raw,pin in zip(raws,PINS):
        require(sha(raw)==pin,"SOURCE_PIN:"+pin)
    db,connect,acceptance=[r.decode() for r in raws]
    tree=ast.parse(db)
    schema=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id=="SCHEMA_SQL" for t in n.targets))
    parts={n.name:ast.get_source_segment(db,n) for n in tree.body
           if isinstance(n,ast.FunctionDef) and n.name in NAMES}
    tx=next(n for n in ast.parse(connect).body if isinstance(n,ast.FunctionDef) and n.name=="write_txn")
    txn="@contextlib.contextmanager\n"+ast.get_source_segment(connect,tx)
    require('("completion_contract", "completion_contract TEXT")' in connect,"MIGRATION")
    return schema,parts,txn,acceptance

def run(schema, parts, txn, acceptance):
    require(set(parts)==set(NAMES),"SOURCE_PARTS")
    candidate=patch_complete(parts["complete_task"])
    print("SOURCE_PINS",*PINS,flush=True)
    print("NATIVE_FUNCTION_SHA256",hashlib.sha256(parts["complete_task"].rstrip().encode()).hexdigest(),flush=True)
    print("CANDIDATE_FUNCTION_SHA256",hashlib.sha256(candidate.rstrip().encode()).hexdigest(),flush=True)
    print("PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,flush=True)
    now=2000000000
    with tempfile.TemporaryDirectory(prefix="jarvis-m03-native-fence-") as directory:
        path=Path(directory)/"board.db"
        conn=sqlite3.connect(path,isolation_level=None)
        conn.row_factory=sqlite3.Row
        conn.executescript(schema)
        conn.execute("ALTER TABLE tasks ADD COLUMN completion_contract TEXT")
        counters={"prepare":0,"collect":0,"hooks":0}
        def forbidden(*a,**kw):
            raise RuntimeError("UNEXPECTED_EXTERNAL_OR_ARTIFACT")
        def collect(*a,**kw):
            counters["collect"]+=1
            return forbidden()
        def hook(*a,**kw): counters["hooks"]+=1
        g=dict(globals())
        g.update(_UNSET=object(),time=types.SimpleNamespace(time=lambda:now),
                 _kb=types.SimpleNamespace(_assert_not_delegated_child_mutation=lambda p:None),
                 _main_db_file=lambda c:str(path),
                 _execute_boundary_with_retry=lambda c,s:c.execute(s),
                 _check_file_length_invariant=lambda c:None,
                 _worker_alive=lambda *a:False,
                 _scratch_workspace=lambda *a:None,
                 _verify_created_cards=forbidden,_stage_completion_artifacts=forbidden,
                 _flag_phantom_prose_refs=lambda *a:None,_clear_failure_counter=lambda *a:None,
                 recompute_ready=lambda *a:None,_cleanup_workspace=lambda *a:None,
                 get_task=lambda c,t:c.execute("SELECT * FROM tasks WHERE id=?",(t,)).fetchone(),
                 _fire_task_hook=hook,_REVIEW_APPROVED_NOTE="Review approved without additional evidence.")
        # Native transaction and complete_task plus exact state/run/event helpers.
        exec(compile(txn,"pinned-write-txn","exec"),g)
        for n in NAMES:
            exec(compile(parts[n],"pinned-"+n,"exec"),g)
        original=g["complete_task"]
        exec(compile(candidate,"candidate-complete-task","exec"),g)
        patched=g["complete_task"]
        # Exact acceptance module, only external collect is replaced by a trap.
        pkg=types.ModuleType("hermes_cli");pkg.__path__=[]
        cm=types.ModuleType("hermes_cli.kanban_db_connect");cm.write_txn=g["write_txn"]
        am=types.ModuleType("hermes_cli.kanban_pr_acceptance");am._PR=re.compile(r"never-match");am.collect_acceptance=collect
        dm=types.ModuleType("hermes_cli.kanban_db");dm._append_event=g["_append_event"]
        store=types.ModuleType("hermes_cli.kanban_pr_acceptance_store")
        for mod in (pkg,cm,am,dm,store):sys.modules[mod.__name__]=mod
        exec(compile(acceptance,"pinned-acceptance-store","exec"),store.__dict__)
        real_prepare=store.prepare_acceptance
        def counted_prepare(*a,**kw):
            counters["prepare"]+=1
            return real_prepare(*a,**kw)
        store.prepare_acceptance=counted_prepare
        def reset(td=None,rd=None,manual=False):
            conn.executescript("DELETE FROM task_events;DELETE FROM task_links;DELETE FROM tasks;DELETE FROM task_runs;")
            t=dict(id="task",title="synthetic",status="ready" if manual else "running",created_at=now-20,
                   current_run_id=None if manual else 1,claim_lock=None if manual else "lock-a",
                   claim_expires=None if manual else now+20,completion_contract="local-only")
            r=dict(id=1,task_id="task",status="running",started_at=now-10,claim_lock="lock-a",claim_expires=now+20)
            t.update(td or {});r.update(rd or {})
            for table,values in [("tasks",t)]+([] if manual else [("task_runs",r)]):
                conn.execute("INSERT INTO "+table+" ("+",".join(values)+") VALUES ("+
                             ",".join("?" for _ in values)+")",tuple(values.values()))
        def snapshot():
            return tuple(tuple(tuple(r) for r in conn.execute("SELECT * FROM "+t+" ORDER BY id"))
                         for t in ("tasks","task_runs","task_events"))
        def closed():
            t=conn.execute("SELECT status,current_run_id,claim_lock FROM tasks WHERE id='task'").fetchone()
            r=conn.execute("SELECT status,outcome,ended_at FROM task_runs WHERE task_id='task'").fetchone()
            events=conn.execute("SELECT count(*) FROM task_events WHERE kind='completed'").fetchone()[0]
            return tuple(t)==("done",None,None) and tuple(r)==("done","completed",now) and events==1
        reset({"claim_expires":now-1})
        require(original(conn,"task",summary="fixture",expected_run_id=1) and closed(),"NATIVE_EXPIRED")
        print("OBSERVED_NATIVE_FULL_FUNCTION_EXPIRED_TASK_COMPLETION",flush=True)
        reset()
        require(patched(conn,"task",summary="fixture",expected_run_id=1,expected_claim_lock="lock-a") and closed(),"NOMINAL")
        before=snapshot()
        require(not patched(conn,"task",summary="fixture",expected_run_id=1,expected_claim_lock="lock-a") and snapshot()==before,"DUPLICATE")
        print("PASS_NATIVE_FUNCTION_STRICT_COMPLETION_AND_DUPLICATE",flush=True)
        cases=[
          ("explicit_none",{}, {}, {"expected_claim_lock":None}),
          ("blank_claim",{}, {}, {"expected_claim_lock":" "}),
          ("bool_run",{}, {}, {"expected_run_id":True}),
          ("missing_run",{}, {}, {"expected_run_id":None}),
          ("wrong_claim",{}, {}, {"expected_claim_lock":"wrong"}),
          ("task_expired",{"claim_expires":now-1},{},{}),
          ("run_expired",{},{"claim_expires":now-1},{}),
          ("foreign_run",{},{"task_id":"other"},{}),
          ("run_claim_divergent",{},{"claim_lock":"wrong"},{}),
          ("run_ended",{},{"ended_at":now-1},{}),
          ("blocked_stale_pointer",{"status":"blocked"},{},{}),
          ("pr_contract",{"completion_contract":"example/repo"},{},{}),
          ("metadata",{}, {}, {"metadata":{"published_pr":"fixture"}}),
          ("created_cards",{}, {}, {"created_cards":[]}),
          ("force",{}, {}, {"force":True}),
          ("no_summary",{}, {}, {"summary":"  "}),
        ]
        for label,td,rd,overrides in cases:
            reset(td,rd);before=snapshot();calls=dict(counters)
            args=dict(summary="fixture",expected_run_id=1,expected_claim_lock="lock-a");args.update(overrides)
            require(not patched(conn,"task",**args) and snapshot()==before and counters==calls,"REFUSAL:"+label)
            print("PASS_NATIVE_FUNCTION_REFUSAL",label,flush=True)
        reset()
        conn.execute("INSERT INTO tasks(id,title,status,created_at) VALUES ('parent','fixture','ready',?)",(now,))
        conn.execute("INSERT INTO task_links(parent_id,child_id) VALUES ('parent','task')")
        before=snapshot()
        require(not patched(conn,"task",summary="fixture",expected_run_id=1,expected_claim_lock="lock-a") and snapshot()==before,"PARENT")
        print("PASS_PARENT_GATE_PRESERVED",flush=True)
        reset()
        old_merge=g["_merge_completion_prose_artifacts"]
        def revoke(*args,**kw):
            with sqlite3.connect(path) as other:
                other.execute("UPDATE tasks SET claim_lock='revoked' WHERE id='task'")
            return old_merge(*args,**kw)
        g["_merge_completion_prose_artifacts"]=revoke
        require(not patched(conn,"task",summary="fixture",expected_run_id=1,expected_claim_lock="lock-a"),"REVOKE")
        require(conn.execute("SELECT status,claim_lock FROM tasks WHERE id='task'").fetchone()[:]==("running","revoked"),"REVOKE_STATE")
        require(conn.execute("SELECT count(*) FROM task_events").fetchone()[0]==0,"REVOKE_EVENT")
        g["_merge_completion_prose_artifacts"]=old_merge
        print("PASS_REVOKE_BETWEEN_PRECHECK_AND_TRANSACTION",flush=True)
        def manual_outcome():
            t=conn.execute("SELECT status,current_run_id,claim_lock FROM tasks WHERE id='task'").fetchone()
            r=conn.execute("SELECT status,outcome,summary,started_at,ended_at FROM task_runs WHERE task_id='task'").fetchone()
            e=conn.execute("SELECT count(*) FROM task_events WHERE kind='completed'").fetchone()[0]
            return tuple(t),tuple(r),e
        reset(manual=True)
        require(original(conn,"task",summary="operator fixture"),"NATIVE_MANUAL")
        manual_reference=manual_outcome()
        require(manual_reference==(("done",None,None),("completed","completed","operator fixture",now,now),1),"MANUAL_REFERENCE")
        reset(manual=True)
        require(patched(conn,"task",summary="operator fixture") and manual_outcome()==manual_reference,"LEGACY_MANUAL")
        require(counters["prepare"]==3 and counters["collect"]==0,"ACCEPTANCE_CALL_COUNT")
        print("PASS_MANUAL_LEGACY_AND_NO_EXTERNAL_ACCEPTANCE",flush=True)
        require(conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok","INTEGRITY")
        conn.close()
    require(not path.exists(),"SCRATCH")
    print("PASS_SQLITE_INTEGRITY_AND_CLEANUP",flush=True)
    print("PASS_SCOPE_M03_LOCAL_CLAIM_FENCE_NATIVE_FUNCTION_ADAPTERS_ONLY",flush=True)
    print("BEGIN_CANDIDATE_DIFF",flush=True)
    print("".join(difflib.unified_diff(parts["complete_task"].rstrip().splitlines(True),
        candidate.rstrip().splitlines(True),fromfile="a/hermes_cli/kanban_db.py",tofile="b/hermes_cli/kanban_db.py",n=3)),flush=True)
    print("END_CANDIDATE_DIFF",flush=True)

if __name__=="__main__":
    raw=[Path(p).read_bytes() for p in sys.argv[1:4]]
    schema,parts,txn,acceptance=extract(raw)
    original=raw[0].decode()
    fixed=once(original,parts["complete_task"],patch_complete(parts["complete_task"]))
    compile(fixed,"candidate-kanban-db","exec")
    if sys.argv[4:]==["--patch"]:
        print("".join(difflib.unified_diff(original.splitlines(True),fixed.splitlines(True),
              fromfile="a/hermes_cli/kanban_db.py",tofile="b/hermes_cli/kanban_db.py")),end="")
    elif not sys.argv[4:]:
        run(schema,parts,txn,acceptance)
    else:
        raise SystemExit("BLOCK_MODE")
