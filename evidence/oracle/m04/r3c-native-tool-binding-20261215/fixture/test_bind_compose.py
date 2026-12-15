import json,sqlite3,tempfile,time,hashlib,sys
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parent))
import m03_guard as g
import jarvis.github_document as gd
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis.m04_controller import guarded_document_controller
from jarvis.hermes_document import bind_document_tool,TOOL_NAME

def need(ok,msg):
    if not ok: raise AssertionError(msg)
def git_blob(path):
    b=Path(path).read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
need(git_blob(Path(__file__).parent/"m03_guard.py")=="12f113cfd7aa3d6e563eb3f501aa8be093c040c9","M03_GUARD_PIN")
need(git_blob(Path(__file__).parent/"jarvis/m04_controller.py")=="044a820bccb84ff87db9744c21e6953feddf1538","M04_CONTROLLER_PIN")

class Registry:
    def __init__(self): self.entries={}
    def current_scope_key(self): return "/global"
    def get_entry(self,name,scope=None): return self.entries.get((name,scope))
    def get_tool_names_for_toolset(self,toolset): return []
    def register(self,**kw): self.entries[(kw["name"],kw["scope"])]=SimpleNamespace(**kw)
    def snapshot_registration(self,name,scope=None): return self.entries.get((name,scope))
    def deregister(self,name,scope=None): self.entries.pop((name,scope),None)
class Native:
    def __init__(self): self.registry=Registry(); self.scope=None
    def current_session_tool_scope(self): return self.scope
    @contextmanager
    def session_tool_scope(self,scope):
        old=self.scope; self.scope=scope
        try: yield
        finally: self.scope=old

with tempfile.TemporaryDirectory(prefix="m04-r3c-bind-") as td:
    dbp=Path(td)/"board.sqlite"
    board,task,run,claim="owned","task-fixture",7,"claim-fixture"
    worker_pid,owner_pid,submitter_pid=22222,11111,33333
    wf,sf="bootfixture:1|222","bootfixture:1|333"
    session,birth="session-fixture",1.25
    now=int(time.time()); expires=now+600
    req="kanban:"+json.dumps([board,task,run],separators=(",",":"))
    worker_payload=json.dumps({"pid":worker_pid,"claim_lock":claim,"started_at":wf})
    owner_payload=json.dumps({"db":str(dbp),"session_id":session,"request_id":req,"pid":owner_pid,"birth":birth})
    with sqlite3.connect(dbp) as db:
        db.executescript("""
        CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER,status TEXT,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,worker_started_at TEXT);
        CREATE TABLE task_runs(id INTEGER,task_id TEXT,status TEXT,ended_at INTEGER,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,worker_started_at TEXT);
        CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);
        """)
        db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?)",(task,run,"running",claim,expires,submitter_pid,sf))
        db.execute("INSERT INTO task_runs VALUES(?,?,?,?,?,?,?,?)",(run,task,"running",None,claim,expires,submitter_pid,sf))
        db.execute("INSERT INTO task_events(task_id,run_id,kind,payload) VALUES(?,?,?,?)",(task,run,"worker_bound",worker_payload))
        db.execute("INSERT INTO task_events(task_id,run_id,kind,payload) VALUES(?,?,?,?)",(task,run,"owner_admitted",owner_payload))
    fs=dbp.stat()
    authority=g.BoundAuthority(board,str(dbp),fs.st_dev,fs.st_ino,task,run,claim,worker_pid,wf,str(dbp),session,owner_pid,birth,submitter_pid,sf)
    pids={worker_pid,owner_pid,submitter_pid}; fps={worker_pid:wf,submitter_pid:sf}
    state={"stop":True,"reconciled":True,"receipt":True,"alive":True}
    def alive(pid): return state["alive"] and pid in pids
    def fingerprint(pid): return fps.get(pid)
    def receipt_matches(a): return state["receipt"] and a==authority
    def admitted():
        return g.strict_bound_read(authority,fingerprint=fingerprint,process_alive=alive,
            stop_clear=lambda:state["stop"],reconciled=lambda:state["reconciled"],
            owner_receipt_matches=receipt_matches)
    grant=DocumentGrant("JARVIS","a"*40,(("README.md","b"*40),))
    kwargs=dict(repo="fahimahmedb/JARVIS",grant=grant,gh="fixture-gh",home=td,token="SYNTHETIC_ONLY",
                max_calls=8,wall_seconds=20,is_running=admitted)
    native=Native(); scope=str((Path(td)/"session").resolve()); escaped=None
    with guarded_document_controller(**kwargs) as (read,running):
        with bind_document_tool(native,scope=scope,grant=grant,is_running=running,result_reader=read) as name:
            need(name==TOOL_NAME,"TOOL_NAME")
            entry=native.registry.snapshot_registration(TOOL_NAME,scope=scope)
            need(entry is not None and entry.handler is not None,"NATIVE_REGISTRATION")
            handler=entry.handler; escaped=handler
            args={"path":"README.md","commit":grant.commit,"index":0}
            nominal=json.loads(handler(args))
            need(nominal["path"]=="README.md" and nominal["commit"]==grant.commit,"NOMINAL_RESULT")
            need(len(gd.transport_calls)==1,"ONE_FIXTURE_GET")
            # Revoke while reader is in flight; actual bridge also rechecks allowed() after result_reader.
            gd.after_read=lambda:state.update(stop=False)
            refused=handler(args)
            need(refused=='{"error":"DOCUMENT_READ_REFUSED"}',"MID_READ_STOP_ERROR")
            need(len(gd.transport_calls)==2,"ONE_GET_DURING_REVOKED_READ")
            state["stop"]=True; gd.after_read=None
            refused_again=handler(args)
            need(refused_again=='{"error":"DOCUMENT_READ_REFUSED"}',"STICKY_REVOKE_ERROR")
            need(len(gd.transport_calls)==2,"NO_GET_AFTER_STICKY_REVOKE")
            # Session-scope mismatch is also a refusal before transport.
            native.scope="/wrong-session"
            before=len(gd.transport_calls)
            need(handler(args)=='{"error":"DOCUMENT_READ_REFUSED"}',"WRONG_SCOPE_ERROR")
            need(len(gd.transport_calls)==before,"WRONG_SCOPE_NO_GET")
            native.scope=scope
        need(native.registry.snapshot_registration(TOOL_NAME,scope=scope) is None,"DEREGISTERED_ON_EXIT")
        before=len(gd.transport_calls)
        need(escaped(args)=='{"error":"DOCUMENT_READ_REFUSED"}',"ESCAPED_HANDLER_CLOSED")
        need(len(gd.transport_calls)==before,"ESCAPED_NO_GET")
    before=len(gd.transport_calls)
    need(escaped(args)=='{"error":"DOCUMENT_READ_REFUSED"}',"POST_CONTROLLER_HANDLER_CLOSED")
    need(len(gd.transport_calls)==before,"POST_CONTROLLER_NO_GET")

print("PASS_SCOPE_M04_M03_R3C_NATIVE_TOOL_BINDING_FIXTURE_COMPOSITION")
print("CHECKS=14 nominal=PASS mid_read_stop=PASS sticky=PASS scope_mismatch=PASS deregistration=PASS escaped_handler=PASS")
print("PINS m03_guard=12f113cfd7aa3d6e563eb3f501aa8be093c040c9 m04_controller=044a820bccb84ff87db9744c21e6953feddf1538 bridge_source=e77afaed5b0722eb708af82a577d1851cda19d8b")
print("LIMITS=fake_registry synthetic_sqlite fake_process_ids stub_transport_reader_projection no_network no_real_stop no_credential no_native_hermes_registry no_T03_T04")
