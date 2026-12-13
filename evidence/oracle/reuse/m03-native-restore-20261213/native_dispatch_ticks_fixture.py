"""Native dispatch_once / registry DEV fixture, no gateway, model or external effect.
Callbacks are synchronous in-process fixtures, not a worker or production scheduler.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,"/input/source")
from hermes_cli import kanban_db as kb, kanban_db_connect as kbc
from hermes_cli import kanban_db_dispatch as disp
from tools import kanban_tools
from tools.registry import registry
def need(ok,label):
    if not ok: raise RuntimeError(label)
def blob(path):
    b=Path(path).read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
for rel,pin in (
    ("hermes_cli/kanban_db_dispatch.py","64edb768af3e403e444caa3310f8c28ab117a197"),
    ("tools/kanban_tools.py","f82b0dafcfdf3a80fa512bf848e2dd0c2a46ade4"),
    ("tools/registry.py","cdb33762d9fdf370ddba65d7f7445e7403ab9d7f"),
    ("agent/delegation_context.py","6e94f8d3a931863cfaaba7c9a2e422630ef6345a"),
):
    need(blob("/input/source/"+rel)==pin,"SOURCE_"+rel)
print("PASS_NATIVE_DISPATCH_SOURCE_PINS",flush=True)
home=Path(os.environ["HERMES_HOME"])
need(home==Path("/scratch/hermes"),"FIXTURE_HOME")
config=home/"config.yaml"
with config.open("x") as stream:
    stream.write("kanban:\n  dispatch_profiles: [default]\n")
predicate=disp._profile_exists_fn()
need(predicate is not None and predicate("default") and not predicate("m03-unadmitted-profile"),"PROFILE_ADMISSION")
board="m03-dispatch-fixture"
kb.create_board(board)
dbpath=kb.kanban_db_path(board=board).resolve()
need(dbpath.is_relative_to(Path("/scratch")),"DB_BOUNDARY")
records=[]
with kbc.connect_closing(board=board) as conn:
    tasks=[kb.create_task(conn,title="fixture "+str(i),priority=10-i,assignee="default",workspace_kind="scratch",board=board) for i in range(4)]
    def callback(task,workspace,*,board=None):
        need(board=="m03-dispatch-fixture" and task.id in tasks,"CALLBACK_SCOPE")
        need(task.current_run_id is not None and task.claim_lock,"CLAIM_BINDING")
        need(Path(workspace).resolve().is_relative_to(Path("/scratch")),"WORKSPACE_SCOPE")
        need(task.id not in [r[0] for r in records],"DUPLICATE_CALLBACK")
        # No external action; one deterministic proof file in synthetic scratch.
        proof=Path("/scratch")/("proof-"+task.id)
        with proof.open("xb") as stream:stream.write(("fixture:"+task.id).encode())
        digest=hashlib.sha256(proof.read_bytes()).hexdigest()
        keys={"HERMES_KANBAN_TASK":task.id,"HERMES_KANBAN_RUN_ID":str(task.current_run_id),"HERMES_KANBAN_DB":str(dbpath),"HERMES_KANBAN_BOARD":board}
        previous={k:os.environ.get(k) for k in keys}
        try:
            os.environ.update(keys)
            raw=registry.dispatch("kanban_complete",{"summary":"sha256:"+digest,"result":"sha256:"+digest})
            result=json.loads(raw) if isinstance(raw,str) else raw
            need(result.get("ok") is True and result.get("task_id")==task.id and result.get("run_id")==task.current_run_id,"HANDLER_RECEIPT:"+str(result))
        finally:
            for k,v in previous.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v
        records.append((task.id,task.current_run_id,digest))
        return None  # explicitly no OS worker PID is claimed
    for i in range(4):
        result=disp.dispatch_once(conn,spawn_fn=callback,ttl_seconds=120,max_spawn=1,max_in_progress=1,board=board)
        need(len(result.spawned)==1 and len(records)==i+1 and records[-1][0]==tasks[i],"TICK_"+str(i)+":"+str(result))
        print("PASS_NATIVE_MANUAL_TICK",i+1,records[-1][0],records[-1][1],flush=True)
    idle=disp.dispatch_once(conn,spawn_fn=callback,ttl_seconds=120,max_spawn=1,max_in_progress=1,board=board)
    need(not idle.spawned and len(records)==4,"IDLE")
    print("PASS_NATIVE_MANUAL_IDLE",flush=True)
    for task,run,digest in records:
        row=conn.execute("SELECT status,result FROM tasks WHERE id=?",(task,)).fetchone()
        n=conn.execute("SELECT count(*) FROM task_events WHERE task_id=? AND kind='completed'",(task,)).fetchone()[0]
        need(tuple(row)==("done","sha256:"+digest) and n==1,"COMPLETION_PROOF")
    need(len({r[1] for r in records})==4 and conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok","UNIQUE_RUNS_OR_INTEGRITY")
    print("PASS_FOUR_UNIQUE_NATIVE_RECEIPTS",flush=True)
# Negative control isolated from real dispatch and effects: upstream callback adapter
# catches TypeError from the callback itself as well as signature introspection.
calls=[]
def faulty(task,workspace,board=None):
    calls.append("synthetic callback entered")
    raise TypeError("synthetic fixture exception")
try:
    disp._call_spawn_fn(faulty,None,"/scratch",board)
except TypeError:
    pass
else:
    raise RuntimeError("NEGATIVE_CONTROL_EXPECTED_TYPEERROR")
need(len(calls)==2,"CALLBACK_RETRY_BEHAVIOR_CHANGED")
print("RED_NATIVE_CALLBACK_TYPEERROR_REENTERS_CALLBACK",len(calls),flush=True)
print("PASS_SCOPE_M03_NATIVE_DISPATCH_MANUAL_TICKS_DEV_ONLY",flush=True)
