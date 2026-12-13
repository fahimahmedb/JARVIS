"""DEV only: pinned native admission policy on actual native-schema SQLite.
The policy builder, profile/path resolution and worker context are fixture adapters.
No gateway owner session, registry, worker launch, model, network or real permission.
"""
from __future__ import annotations
import ast, hashlib, json, os, re, sqlite3, sys, tempfile, types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

PINS={
    "session_kanban.py":"a5c78442b6fc4629cd1fc801c4028bc1b3a75981",
    "kanban_db.py":"a2d337774b868f194f93f445f844ecc9c4b8d814",
    "errors.py":"b5ec8faf42ddcec9b911e778174d07a05c917ca0",
}


def need(ok,label):
    if not ok:
        raise AssertionError(label)


def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def module(name):
    value=types.ModuleType(name)
    value.__path__=[]
    sys.modules[name]=value
    if "." in name:
        parent,child=name.rsplit(".",1)
        if parent not in sys.modules:
            module(parent)
        setattr(sys.modules[parent],child,value)
    return value


def extract(source,names,mod,extra):
    nodes=[]
    found=set()
    for node in ast.parse(source).body:
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in names:
            nodes.append(node)
            found.add(node.name)
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t,ast.Name) and t.id in names:
                    nodes.append(node)
                    found.add(t.id)
    need(found==names,"AST_SELECT:"+str(names-found))
    mod.__dict__.update(extra)
    future=ast.parse("from __future__ import annotations").body[0]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[future,*nodes],type_ignores=[])),mod.__name__,"exec"),mod.__dict__)


@dataclass
class FixturePolicy:
    request_json:str="{}"
    source:str="cli"
    platform:str="cli"
    toolsets:tuple=("terminal",)
    kanban_json:str=""


def main(root):
    root=Path(root)
    src={}
    for name,pin in PINS.items():
        data=(root/name).read_bytes()
        need(blob(data)==pin,"SOURCE_MISMATCH:"+name+":"+blob(data))
        src[name]=data.decode()
        print("SOURCE_BLOB",name,pin,flush=True)
    err=module("persistence.core.errors")
    extract(src["errors.py"],{"PersistenceError","AuthorityRefusal","_one_line"},err,{})
    kb=module("hermes_cli.kanban_db")
    names={"_lossy_text","_row_get","_json_or","_json_dict","_to_epoch","_BOARD_SLUG_RE","_normalize_board_slug","_require_slug","Task","_TASK_REQUIRED_COLUMNS","_TASK_EPOCH_COLUMNS","_TASK_OPTIONAL_COLUMNS","_TASK_EMPTY_IS_NULL_COLUMNS","SCHEMA_SQL","get_task","_latest_event","_retry_status_for_run"}
    extract(src["kanban_db.py"],names,kb,{"dataclass":dataclass,"sqlite3":sqlite3,"json":json,"re":re,"Any":Any,"Optional":Optional})
    profiles=module("hermes_cli.profiles")
    gw=module("gateway.session_kanban")
    exec(compile(src["session_kanban.py"],"pinned-session-kanban","exec"),gw.__dict__)
    with tempfile.TemporaryDirectory(prefix="board-",dir=root) as tmp:
        base=Path(tmp)
        profile=base/"profile"
        workspace=base/"workspace"
        profile.mkdir()
        workspace.mkdir()
        db=base/"board.db"
        with sqlite3.connect(db) as c:
            c.executescript(kb.SCHEMA_SQL)
            c.execute("INSERT INTO tasks(id,title,assignee,status,created_at,workspace_kind,workspace_path,claim_lock,current_run_id,max_runtime_seconds,skills,goal_mode,goal_max_turns) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",("t_A","synthetic task","fixture","running",1,"scratch",str(workspace),"lock-A",1,30,'["fixture-skill"]',1,2))
            c.execute("INSERT INTO task_runs(id,task_id,profile,status,claim_lock,started_at) VALUES(?,?,?,?,?,?)",(1,"t_A","fixture","running","lock-A",1))
            c.execute("INSERT INTO task_events(task_id,run_id,kind,payload,created_at) VALUES(?,?,?,?,?)",("t_A",1,"claimed",'{"source_status":"review"}',1))
        profiles.resolve_profile_env=lambda name:str(profile if name=="fixture" else base/"foreign")
        kb.kanban_db_path=lambda board:db
        kb.workspaces_root=lambda board:workspace
        kb.build_worker_context=lambda c,tid:{"fixture_task":tid}
        calls=[]
        def fixture_policy(task,cwd,config,private):
            calls.append(task.id)
            return FixturePolicy()
        gw.kanban_launch_policy=fixture_policy
        def connection(native=True,cap=True,actor_profile=None):
            return types.SimpleNamespace(native_owner=native,authority=types.SimpleNamespace(profile_id=str(profile)),actor=types.SimpleNamespace(profile_id=str(actor_profile or profile),capabilities={"session:create"} if cap else set()))
        args={"board":"fixture","task_id":"t_A","run_id":1,"claim_lock":"lock-A","db":str(db)}
        def accept(label,params=args):
            before=hashlib.sha256(Path(params.get("db",db)).read_bytes()).digest()
            policy,private=gw.build_kanban_policy(connection(),params,{})
            ctx=json.loads(policy.kanban_json)
            need(policy.source=="kanban" and "kanban" in policy.toolsets and private=={},"POLICY_SHAPE")
            need(ctx["task_id"]=="t_A" and ctx["run_id"]==1 and ctx["claim_lock"]=="lock-A","BINDING")
            need(ctx["skills"]==["fixture-skill","sdlc-review"] and ctx["goal_max_turns"]==2 and ctx["max_runtime_seconds"]==30,"CONTRACT")
            need(hashlib.sha256(Path(params.get("db",db)).read_bytes()).digest()==before,"READONLY_CHANGED")
            print("ACCEPT",label,flush=True)
            return ctx
        def refuse(label,params=args,conn=None,reason="invalid_kanban_claim",cause=None):
            before=hashlib.sha256(db.read_bytes()).digest()
            count=len(calls)
            try:
                gw.build_kanban_policy(conn or connection(),params,{})
            except err.AuthorityRefusal as exc:
                need(exc.reason==reason,label+":"+exc.reason)
                if cause:
                    need(isinstance(exc.__cause__,err.AuthorityRefusal) and exc.__cause__.reason==cause,label+":cause")
                need(len(calls)==count and hashlib.sha256(db.read_bytes()).digest()==before,label+":SIDE_EFFECT")
                print("REFUSE",label,exc.reason,flush=True)
            else:
                raise AssertionError(label+":ACCEPTED")
        def update(sql,params=()):
            with sqlite3.connect(db) as c:
                c.execute(sql,params)
        accept("bound_owner")
        refuse("not_native_owner",conn=connection(native=False),reason="permission_denied")
        refuse("no_create_capability",conn=connection(cap=False),reason="permission_denied")
        refuse("actor_profile_mismatch",conn=connection(actor_profile=base/"foreign"),reason="profile_mismatch")
        refuse("boolean_run_id",{**args,"run_id":True},reason="invalid_params")
        refuse("unknown_param",{**args,"extra":"x"},reason="invalid_params")
        refuse("wrong_claim_lock",{**args,"claim_lock":"foreign"},cause="stale_kanban_claim")
        refuse("wrong_run_id",{**args,"run_id":2},cause="stale_kanban_claim")
        update("UPDATE tasks SET status='blocked' WHERE id='t_A'")
        refuse("blocked_task",cause="stale_kanban_claim")
        update("UPDATE tasks SET status='running' WHERE id='t_A'")
        update("UPDATE task_runs SET status='done' WHERE id=1")
        refuse("terminal_run",cause="stale_kanban_claim")
        update("UPDATE task_runs SET status='running' WHERE id=1")
        update("UPDATE task_runs SET claim_lock='foreign' WHERE id=1")
        refuse("run_claim_mismatch",cause="stale_kanban_claim")
        update("UPDATE task_runs SET claim_lock='lock-A' WHERE id=1")
        update("UPDATE tasks SET assignee='foreign' WHERE id='t_A'")
        refuse("task_profile_mismatch",cause="profile_mismatch")
        update("UPDATE tasks SET assignee='fixture' WHERE id='t_A'")
        update("INSERT INTO task_events(task_id,run_id,kind,payload,created_at) VALUES(?,?,?,?,?)",("t_A",1,"owner_admitted",'{"request_id":"foreign"}',2))
        refuse("foreign_admission_marker",cause="stale_kanban_claim")
        update("DELETE FROM task_events WHERE kind='owner_admitted'")
        accept("canonical_no_explicit_db",{k:v for k,v in args.items() if k!="db"})
        # The native-owner path may intentionally provide another DB; it is not a worker permission.
        # Negative control: a byte-identical copied DB and different board are accepted at policy
        # construction with a declared native-owner actor, so identity/path provenance must be trusted.
        copied=base/"copy.db"
        copied.write_bytes(db.read_bytes())
        ctx=accept("trusted_owner_explicit_copied_db",{**args,"board":"other","db":str(copied)})
        need(ctx["db"]==str(copied.resolve()) and ctx["board"]=="other","EXPLICIT_PATH_NEGATIVE_CONTROL")
        print("OBSERVED_NATIVE_OWNER_EXPLICIT_DB_PATH_NOT_CANONICALLY_BOUND",flush=True)
        need(len(calls)==3,"POLICY_CALLS")
    need(not base.exists(),"SCRATCH_CLEANUP")
    print("PASS_SCOPE_M03_NATIVE_ADMISSION_POLICY_SQLITE_DEV_ONLY",flush=True)


if __name__=="__main__":
    main(sys.argv[1])
