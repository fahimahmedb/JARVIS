"""DEV integration fixture: native registry and DB, no model or network.
The caller-side gate is a synthetic test boundary, not a deployed policy.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,"/input/source")

from hermes_cli import kanban_db as kb, kanban_db_connect as kbc
from tools import kanban_tools
from tools.registry import registry
from agent.delegation_context import non_dispatcher_owned_context

def need(ok,label):
    if not ok:
        raise RuntimeError(label)
def passed(label):
    print("PASS",label,flush=True)
def blob(path):
    b=Path(path).read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

for rel,pin in (
    ("tools/kanban_tools.py","f82b0dafcfdf3a80fa512bf848e2dd0c2a46ade4"),
    ("tools/registry.py","cdb33762d9fdf370ddba65d7f7445e7403ab9d7f"),
    ("agent/delegation_context.py","6e94f8d3a931863cfaaba7c9a2e422630ef6345a"),
):
    need(blob("/input/source/"+rel)==pin,"SOURCE_"+rel)
passed("NATIVE_HANDLER_REGISTRY_CONTEXT_PINS")
need(registry.get_entry("kanban_complete") is not None,"REGISTRY_ENTRY")
board="m03-handler-fixture"
kb.create_board(board)
dbpath=kb.kanban_db_path(board=board).resolve()
need(dbpath.is_relative_to(Path("/scratch")),"DB_BOUNDARY")
with kbc.connect_closing(board=board) as c:
    task=kb.create_task(c,title="synthetic receipt handoff",workspace_kind="scratch",board=board)
    sibling=kb.create_task(c,title="independent synthetic sibling",workspace_kind="scratch",board=board)
    need(kb.claim_task(c,task,claimer="fixture-dispatcher",ttl_seconds=120) is not None,"CLAIM")
    row=c.execute("SELECT status,current_run_id,claim_lock FROM tasks WHERE id=?",(task,)).fetchone()
    run=int(row[1]); claim=row[2]
    need(row[0]=="running" and claim and run>0,"RUN")
os.environ["HERMES_KANBAN_DB"]=str(dbpath)
os.environ["HERMES_KANBAN_BOARD"]=board
os.environ["HERMES_KANBAN_TASK"]=task
os.environ["HERMES_KANBAN_RUN_ID"]=str(run)
# A fixture receipt is deliberately bound by the caller, not by the model.
effect=Path("/scratch/m03-handler-proof.txt")
with effect.open("xb") as out:
    out.write(b"synthetic comparison handoff\n")
digest=hashlib.sha256(effect.read_bytes()).hexdigest()
trusted={"board":board,"task":task,"run":run,"claim":claim,"sha256":digest}
def state(id):
    with kbc.connect_closing(db_path=dbpath) as c:
        return tuple(c.execute("SELECT status,current_run_id,claim_lock,result FROM tasks WHERE id=?",(id,)).fetchone())
def dispatch(args):
    raw=registry.dispatch("kanban_complete",args)
    return json.loads(raw) if isinstance(raw,str) else raw
def guarded(receipt, stopped=False):
    # Synthetic caller-side precondition only: no durable STOP or atomic revocation claimed.
    from agent.delegation_context import owned_kanban_task
    if stopped or receipt!=trusted or owned_kanban_task()!=task:
        return {"error":"FIXTURE_AUTHORITY_REFUSED"}
    if os.environ.get("HERMES_KANBAN_RUN_ID")!=str(run) or os.environ.get("HERMES_KANBAN_DB")!=str(dbpath):
        return {"error":"FIXTURE_BINDING_REFUSED"}
    if state(task)[:3]!=("running",run,claim) or hashlib.sha256(effect.read_bytes()).hexdigest()!=digest:
        return {"error":"FIXTURE_CLAIM_OR_PROOF_REFUSED"}
    return dispatch({"summary":"sha256:"+digest,"result":"sha256:"+digest})
initial=state(task); other=state(sibling)
def refused(result,label):
    need(isinstance(result,dict) and bool(result.get("error")),"NOT_REFUSED_"+label)
    need(state(task)==initial and state(sibling)==other,"UNEXPECTED_MUTATION_"+label)
    passed(label)
refused(dispatch({"task_id":sibling,"summary":"not this task"}),"REGISTRY_REFUSES_SIBLING")
os.environ.pop("HERMES_KANBAN_RUN_ID")
refused(dispatch({"summary":"missing run"}),"REGISTRY_REFUSES_MISSING_RUN")
os.environ["HERMES_KANBAN_RUN_ID"]=str(run+10000)
refused(dispatch({"summary":"stale run"}),"REGISTRY_DB_REFUSE_STALE_RUN")
os.environ["HERMES_KANBAN_RUN_ID"]=str(run)
refused(guarded({**trusted,"sha256":"0"*64}),"FIXTURE_REFUSES_WRONG_PROOF")
refused(guarded(trusted,stopped=True),"FIXTURE_REFUSES_STOPPED")
with non_dispatcher_owned_context():
    refused(guarded(trusted),"FIXTURE_REFUSES_NONOWNER")
# Same real registry and database; successful caller bound invocation.
result=guarded(trusted)
need(result.get("ok") is True,"NATIVE_COMPLETION_"+str(result))
need(result.get("task_id")==task and result.get("run_id")==run,"NATIVE_RECEIPT_ID")
done=state(task)
need(done[0]=="done" and done[3]=="sha256:"+digest and state(sibling)==other,"NATIVE_DONE")
passed("NATIVE_REGISTRY_DB_BOUND_COMPLETION")
again=guarded(trusted)
need(bool(again.get("error")) and state(task)==done and state(sibling)==other,"DUPLICATE")
with kbc.connect_closing(db_path=dbpath) as c:
    n=c.execute("SELECT count(*) FROM task_events WHERE task_id=? AND kind='completed'",(task,)).fetchone()[0]
    need(n==1 and c.execute("PRAGMA integrity_check").fetchone()[0]=="ok","UNIQUE_EVENT_OR_INTEGRITY")
passed("DUPLICATE_REFUSED_ONE_COMPLETED_EVENT")
print("PASS_SCOPE_M03_NATIVE_REGISTRY_DB_FIXTURE_9_OF_9",flush=True)
