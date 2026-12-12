"""QA fixture: pinned native storage/entrypoints, with explicit outside-scope adapters."""
from __future__ import annotations
import ast,contextlib,importlib,importlib.util,json,logging,os,re,secrets,sqlite3,sys,time,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/"src"
sys.path.insert(0,str(SRC))
# Ensure all DB paths under scratch; no real project or Hermes home.
def scoped(path):
    if path is not None and not Path(path).resolve().is_relative_to(ROOT):
        raise AssertionError("OUTSIDE_SCRATCH")
def stub(name,**attrs):
    m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m
    if "." in name:
        parent,key=name.rsplit(".",1)
        if parent in sys.modules:setattr(sys.modules[parent],key,m)
    return m
def forbidden(*a,**kw):raise AssertionError("OUT_OF_SCOPE")
def noop(*a,**kw):pass
def fenced(path):scoped(path);return False
def canonical(name):
    if not isinstance(name,str) or not re.fullmatch(r"[a-z][a-z0-9-]*",name.strip().lower()):raise AssertionError("unexpected fixture profile")
    return name.strip().lower()
stub("hermes_cli",__path__=[str(SRC/"hermes_cli")])
stub("agent",__path__=[str(SRC/"agent")])
stub("agent.delegation_context",kanban_path_is_fenced=fenced)
stub("hermes_cli.profiles",normalize_profile_name=canonical)
db=stub("hermes_cli.kanban_db",_assert_not_delegated_child_mutation=scoped,_log=logging.getLogger("qa.fixture"),json=json,time=time,sqlite3=sqlite3,re=re,secrets=secrets,Path=Path,sys=sys,os=os)
def extract(target,path,names):
    t=ast.parse(path.read_text())
    selected=[]
    for n in t.body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names:selected.append(n)
        if isinstance(n,(ast.Assign,ast.AnnAssign)):
            targets=n.targets if isinstance(n,ast.Assign) else [n.target]
            if any(isinstance(k,ast.Name) and k.id in names for k in targets):selected.append(n)
    found={n.name for n in selected if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    found|={k.id for n in selected if isinstance(n,(ast.Assign,ast.AnnAssign)) for k in (n.targets if isinstance(n,ast.Assign) else [n.target]) if isinstance(k,ast.Name)}
    assert names<=found,names-found
    module=ast.Module(body=[ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0),*selected],type_ignores=[])
    exec(compile(ast.fix_missing_locations(module),str(path),"exec"),target.__dict__)
names={"_env_int","_IS_WINDOWS","SCHEMA_SQL","_UNSET","_REVIEW_APPROVED_NOTE","_TASK_ID_PROSE_RE","_json_or_null","_json_or","_json_dict","_row_get","_lossy_text","_append_event","_current_run_id","_end_run","_synthesize_ended_run","_parents_satisfied","complete_task","assign_task","_canonical_assignee","_link","_insert_comment","_new_task_id","_inherit_notify_subs","_gate_empty_completion","_gate_created_cards","_substantive_text","_first_line","_completed_event_payload","_cleaned_artifact_paths","_claim_is_live","_has_sticky_block","_resume_status_from_events","recompute_ready","_flag_phantom_prose_refs","_scan_prose_for_phantom_ids","_missing_task_ids"}
# _UNSET annotation references Any; future annotations retained.
extract(db,SRC/"hermes_cli/kanban_db.py",names)
kbc=importlib.import_module("hermes_cli.kanban_db_connect")
pr=importlib.import_module("hermes_cli.kanban_pr_acceptance")
store=importlib.import_module("hermes_cli.kanban_pr_acceptance_store")
graph=importlib.import_module("hermes_cli.kanban_db_graph")
schedule=importlib.import_module("hermes_cli.kanban_db_schedule")
db.__dict__.update(write_txn=kbc.write_txn,notify_task_updated=noop,
    _merge_completion_prose_artifacts=lambda c,t,m,**kw:m,
    _stage_completion_artifacts=noop,_clear_failure_counter=noop,_cleanup_workspace=noop,
    _fire_task_hook=noop,_worker_alive=forbidden,_verify_created_cards=forbidden,
    _reclaim_dangling_run=forbidden,_landing_status_after_parents=forbidden,
    wake_due_scheduled=schedule.wake_due_scheduled,DEFAULT_FAILURE_LIMIT=3,
    get_task=lambda c,t: (types.SimpleNamespace(**dict(r)) if (r:=c.execute("SELECT * FROM tasks WHERE id=?",(t,)).fetchone()) else None),
    kanban_db_path=lambda **kw:db.fixture_path)
# Fixture results contain no artifact declarations, no phantom IDs, no live worker.
# Permission/cleanup/notify/breaker are not qualified by these tests.
def native_connect(path):
    scoped(path)
    c=kbc.connect(Path(path))
    assert c.execute("PRAGMA journal_mode").fetchone()[0]=="delete"
    assert c.execute("PRAGMA synchronous").fetchone()[0]==2
    assert c.execute("PRAGMA foreign_keys").fetchone()[0]==1
    return c
def old_connect():
    p=ROOT/"legacy-src/hermes_cli/kanban_db_connect.py"
    spec=importlib.util.spec_from_file_location("qa_legacy_connect",p)
    m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m);return m
def row(c,t):
    r=c.execute("SELECT * FROM tasks WHERE id=?",(t,)).fetchone()
    return dict(r) if r else None
def records(c,t,kind=None):
    q="SELECT id,run_id,kind,payload FROM task_events WHERE task_id=?"
    return [dict(r) for r in c.execute(q+(" AND kind=?" if kind else "")+" ORDER BY id",(t,kind) if kind else (t,))]
def payload(event):return json.loads(event["payload"])
def integrity(c):assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
PR="https://github.com/fixture-owner/fixture-repo/pull/42"
REPO="fixture-owner/fixture-repo"
def receipt(owner,head="a"*40,ok=True):
    return {"ok":ok,"classification":"success" if ok else "missing","head_sha":head if ok else None,"recovery":"fixture","owner_from_collector":owner}
def insert(c,t,owner="qa",status="ready",contract=PR,body="fixture body"):
    c.execute("INSERT INTO tasks(id,title,body,created_at,status,completion_contract,assignee) VALUES(?,?,?,?,?,?,?)",(t,"fixture "+t,body,123,status,contract,owner))
def add_run(c,t,profile="qa",status="running"):
    rid=c.execute("INSERT INTO task_runs(task_id,profile,status,started_at) VALUES(?,?,?,?)",(t,profile,status,123)).lastrowid
    c.execute("UPDATE tasks SET current_run_id=? WHERE id=?",(rid,t))
    return rid
def complete(c,t,expected=None):
    return db.complete_task(c,t,result="fixture verified",metadata={"published_pr":PR},expected_run_id=expected,fire_lifecycle_hook=False)
def assert_closed(c,t,owner,head,pre_revision=None,negative=0):
    r=row(c,t)
    assert r["status"]=="done" and r["current_run_id"] is None,r
    p=records(c,t,"pr_acceptance");done=records(c,t,"completed")
    good=[payload(e) for e in p if payload(e)["ok"]]
    assert len(good)==1 and len(done)==1 and len(p)==1+negative,(p,done)
    assert good[0]["head_sha"]==head and good[0]["ownership"]["assignee"]==owner and good[0]["ownership"]["task_id"]==t,good
    if pre_revision is not None:assert good[0]["ownership"]["revision"]==pre_revision
    runs=list(c.execute("SELECT * FROM task_runs WHERE task_id=? AND outcome='completed' AND ended_at IS NOT NULL",(t,)))
    assert len(runs)==1 and done[0]["run_id"]==runs[0]["id"],(done,[dict(x) for x in runs])
    integrity(c)
    print("CLOSED",t,"owner",owner,"proofs",len(p),"completed",len(done),"ended_runs",len(runs),"head",head,flush=True)
