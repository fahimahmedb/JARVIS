"""DEV candidate: actual native policy/binding/registry/DB, no model.
Actor and explicit controller revocation are fixture identities, not real gateway/OS admission.
"""
import os,sys,json,hashlib,subprocess
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,"/input/source")
from hermes_cli import kanban_db as kb, kanban_db_connect as kbc
from hermes_cli.profiles import resolve_profile_env
from persistence.core.errors import AuthorityRefusal
from gateway import session_kanban as native
from agent import delegation_context as dc

def need(ok,label):
    if not ok: raise RuntimeError(label)
def blob(path):
    data=Path(path).read_bytes()
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
pins={
    "gateway/session_kanban.py":"a5c78442b6fc4629cd1fc801c4028bc1b3a75981",
    "gateway/session_policy.py":"355d2a88fc6b4f5e0d5ba5189c983a523c7b32b4",
    "hermes_cli/profiles.py":"2f4e57200fb90c1c10c0ab2387a142b3e686c004",
    "tools/kanban_tools.py":"f82b0dafcfdf3a80fa512bf848e2dd0c2a46ade4",
    "tools/registry.py":"cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
    "agent/delegation_context.py":"6e94f8d3a931863cfaaba7c9a2e422630ef6345a",
    "persistence/core/errors.py":"b5ec8faf42ddcec9b911e778174d07a05c917ca0",
}
for path,sha in pins.items():
    need(blob(Path("/input/source")/path)==sha,"PIN:"+path)
print("PASS_HANDLER_SOURCE_PINS",len(pins),flush=True)

board="m03-handler-dev"
original=kb.get_current_board()
owner_env=dict(os.environ)
marker=kb.current_board_path()
def marker_state():
    return (marker.exists(),marker.read_bytes() if marker.exists() else None)
initial_marker=marker_state()
kb.create_board(board)
workspace=Path("/scratch/m03-handler-workspace")
workspace.mkdir()
need(not os.environ.get("HERMES_KANBAN_TASK"),"AMBIENT_WORKER_ID")
with kbc.connect_closing(board=board) as c:
    a=kb.create_task(c,title="synthetic bound result",assignee="default",workspace_kind="dir",workspace_path=str(workspace),board=board)
    b=kb.create_task(c,title="synthetic revoked result",assignee="default",workspace_kind="dir",workspace_path=str(workspace),board=board)
    child=kb.create_task(c,title="synthetic dependent",parents=[a],workspace_kind="scratch",board=board)
    need(kb.claim_task(c,a,claimer="m03-handler-fixture-a",ttl_seconds=120) is not None,"CLAIM_A")
    need(kb.claim_task(c,b,claimer="m03-handler-fixture-b",ttl_seconds=120) is not None,"CLAIM_B")
    a_task=kb.get_task(c,a)
    b_task=kb.get_task(c,b)
profile=str(Path(resolve_profile_env("default")).resolve())
connection=SimpleNamespace(native_owner=True,authority=SimpleNamespace(profile_id=profile),actor=SimpleNamespace(profile_id=profile,capabilities={"session:create"}))
config={"model":{"default":"fixture-model","provider":"custom","base_url":"http://127.0.0.1:9/v1"},"platform_toolsets":{"cli":["terminal"]}}
def params(task):
    return {"board":board,"task_id":task.id,"run_id":task.current_run_id,"claim_lock":task.claim_lock,"db":str(kb.kanban_db_path(board=board).resolve())}
def frame(task):
    policy,private=native.build_kanban_policy(connection,params(task),config)
    need(policy.source=="kanban" and "kanban" in policy.toolsets and not private,"NATIVE_POLICY")
    return {"policy":{"source":"kanban","kanban_json":policy.kanban_json}}
af=frame(a_task)
bf=frame(b_task)
bad=json.loads(af["policy"]["kanban_json"])
bad["claim_lock"]="wrong-fixture-claim"
try:
    native.bind_worker_context({"policy":{"source":"kanban","kanban_json":json.dumps(bad)}})
except AuthorityRefusal as exc:
    need(exc.reason=="stale_kanban_claim","BAD_CLAIM_REASON")
else:
    raise RuntimeError("STALE_BIND_ACCEPTED")
need(not os.environ.get("HERMES_KANBAN_TASK"),"BAD_BIND_ENV")
print("PASS_NATIVE_POLICY_AND_STALE_BIND_REFUSAL",flush=True)

def state(tid):
    with kbc.connect_closing(board=board) as c:
        t=kb.get_task(c,tid)
        return (t.status,t.current_run_id,t.claim_lock,t.result)
def bound_event(tid,run):
    with kbc.connect_closing(board=board) as c:
        row=c.execute("SELECT payload FROM task_events WHERE task_id=? AND run_id=? AND kind='worker_bound' ORDER BY id DESC LIMIT 1",(tid,run)).fetchone()
        need(row is not None,"NO_BOUND_EVENT")
        return json.loads(row[0])

try:
    native.bind_worker_context(af)
    event=bound_event(a,a_task.current_run_id)
    need(event["pid"]==os.getpid() and event["claim_lock"]==a_task.claim_lock,"BIND_EVENT")
    need(os.environ.get("HERMES_KANBAN_TASK")==a and os.environ.get("HERMES_KANBAN_RUN_ID")==str(a_task.current_run_id) and os.environ.get("HERMES_KANBAN_CLAIM_LOCK")==a_task.claim_lock,"BIND_ENV")
    # Imports after the native binder, as in the actual worker bootstrap.
    from tools import kanban_tools
    from tools.registry import registry
    def dispatch(args):
        result=registry.dispatch("kanban_complete",args)
        return json.loads(result) if isinstance(result,str) else result
    def refuse(label,args):
        before=(state(a),state(b),state(child))
        result=dispatch(args)
        need(isinstance(result,dict) and bool(result.get("error")),"NOT_REFUSED:"+label)
        need((state(a),state(b),state(child))==before,"REFUSAL_MUTATION:"+label)
        print("PASS_REGISTRY_REFUSAL",label,flush=True)
    summary={"summary":"synthetic verified receipt"}
    original_run=os.environ["HERMES_KANBAN_RUN_ID"]
    del os.environ["HERMES_KANBAN_RUN_ID"]
    refuse("missing_run",summary)
    os.environ["HERMES_KANBAN_RUN_ID"]="malformed"
    refuse("malformed_run",summary)
    os.environ["HERMES_KANBAN_RUN_ID"]=str(a_task.current_run_id+1000)
    refuse("stale_run",summary)
    os.environ["HERMES_KANBAN_RUN_ID"]=original_run
    refuse("sibling",{**summary,"task_id":b})
    os.environ[dc.DELEGATED_CHILD_ENV_MARKER]="1"
    refuse("delegate",summary)
    del os.environ[dc.DELEGATED_CHILD_ENV_MARKER]
    with dc.non_dispatcher_owned_context():
        refuse("inherited_non_owner",{**summary,"task_id":a})
    outcome=dispatch(summary)
    need(outcome.get("ok") is True and outcome.get("task_id")==a and outcome.get("run_id")==a_task.current_run_id,"BOUND_COMPLETION:"+str(outcome))
    need(state(a)[0]=="done" and state(child)[0]=="ready" and state(b)[0]=="running","COMPLETION_EFFECT")
    refuse("duplicate",summary)
    print("PASS_NATIVE_REGISTRY_HANDLER_BOUND_COMPLETION",flush=True)
    native.bind_worker_context(bf)
    event=bound_event(b,b_task.current_run_id)
    need(event["pid"]==os.getpid() and event["claim_lock"]==b_task.claim_lock,"BIND_B")
    # Test controller action via the native primitive in this fixture only.
    with kbc.connect_closing(board=board) as c:
        need(kb.block_task(c,b,kind="needs_input",reason="synthetic controller revocation",expected_run_id=b_task.current_run_id),"REVOKE_B")
    refuse("revoked_after_binding",summary)
    need(state(b)[0]=="blocked" and state(b)[1] is None,"REVOKE_EFFECT")
    print("PASS_NATIVE_REGISTRY_REFUSES_AFTER_REVOCATION",flush=True)
    # Worker resolution is intentionally pinned by bind_worker_context;
    # persistent owner selection must remain unchanged, not the worker's view.
    need(kb.get_current_board()==board,"WORKER_BOARD_NOT_PINNED")
    need(marker_state()==initial_marker,"PERSISTED_ACTIVE_BOARD_CHANGED")
    owner_probe=subprocess.run([sys.executable,"-I","-B","-c",
        'import sys;sys.path.insert(0,"/input/source");from hermes_cli import kanban_db as kb;print(kb.get_current_board())'],
        env=owner_env,cwd="/scratch",stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=10)
    need(owner_probe.returncode==0 and owner_probe.stdout.strip()==original,"OWNER_BOARD_CHANGED:"+owner_probe.stdout)
    print("PASS_WORKER_PIN_AND_OWNER_BOARD_UNCHANGED",board,original,flush=True)
    print("PASS_SCOPE_M03_NATIVE_HANDLER_REGISTRY_DEV_ONLY",flush=True)
finally:
    native._TURNS_DONE.set()
