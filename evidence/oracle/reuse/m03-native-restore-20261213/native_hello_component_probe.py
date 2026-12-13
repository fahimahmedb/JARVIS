"""M03 DEV native dispatcher / local authenticated gateway / durable admission.
Loopback synthetic HTTP only, no real model, tool effect, credential or project.
"""
import ast,asyncio,contextlib,hashlib,importlib.util,json,os,socket,sqlite3,subprocess,sys,threading,time
from contextlib import closing,contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus
root=Path("/input/source");home=Path(os.environ["HERMES_HOME"])
def need(ok,label):
    if not ok:raise RuntimeError(label)
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
pins={"gateway/session_kanban.py":"a5c78442b6fc4629cd1fc801c4028bc1b3a75981","hermes_cli/kanban_db.py":"a2d337774b868f194f93f445f844ecc9c4b8d814","hermes_cli/kanban_db_dispatch.py":"64edb768af3e403e444caa3310f8c28ab117a197","hermes_cli/kanban_worker_client.py":"3632b00447a000438d6588613f327d4057a8d7b2","hermes_cli/process_identity.py":"7f1f8149210acce93d16c9fb16faccc73b68f18f","tests/gateway/fixtures/local_recovery_probe.py":"ddda02072f142e5fb13aa286ee6a3cac78acc233","tests/gateway/test_normal_runtime_boot.py":"9eb864dc9586e2a8ac03957c29d12c0fb16ab000","tests/gateway/fixtures/kanban_owner_probe.py":"17ca0150f4d94650719de7ab09dc9995414d122f"}
pins.update({"gateway/session_managed_worker.py":"247368dc78ec32d4993b301451efc3ebde2aa413","gateway/session_worker_reservation.py":"05e64f86ae68dc53f45a161bd1bf8a1ee5ebed30","agent/managed_worker.py":"1da476cbde7ba510c3e90d72967c6b24de4a1a0a","gateway/session_managed_worker_log.py":"7fe389e95de625696dc19059c9778f13a40ee5a3","agent/runtime_session_store.py":"96e23fc3132cca5475eb7253fa70f9636930125e"})
for p,s in pins.items():need(blob((root/p).read_bytes())==s,"PIN:"+p)
need((os.getuid(),os.getgid(),os.getgroups())==(994,987,[987]),"IDENTITY")
st=dict(x.split(":",1) for x in Path("/proc/self/status").read_text().splitlines() if ":" in x)
need(st["NoNewPrivs"].strip()=="1" and int(st["CapEff"].strip(),16)==0,"PRIVILEGES")
need({x.split(":",1)[0].strip() for x in Path("/proc/self/net/dev").read_text().splitlines() if ":" in x}=={"lo"},"NETWORK")
need(not Path("/var/lib/jarvis-qual").exists() and not Path("/home/user").exists(),"HOST_PATH")
need(os.statvfs(root).f_flag & os.ST_RDONLY and os.statvfs("/scratch/app").f_flag & os.ST_RDONLY,"RO")
need(subprocess.check_output(["/usr/bin/git","--no-optional-locks","-c","core.fsmonitor=false","-C",str(root),"rev-parse","HEAD"],text=True,timeout=10).strip()=="750c82d8c6ea29fe0d431cd71d4baef86692eb64","HEAD")
sys.path.insert(0,str(root))
import inspect,psutil,re
from hermes_cli.process_identity import worker_birth
from agent.managed_worker import hello
def safe_type(exc):
    name=type(exc).__name__
    return name if name in ("AccessDenied","NoSuchProcess","ZombieProcess","TypeError","AttributeError","FileNotFoundError","PermissionError","OSError","ValueError","RuntimeError","ImportError","ModuleNotFoundError","NotImplementedError") else "other"
def call(fn,check):
    try:
        value=fn()
        return {"ok":check(value) is True,"exception":None}
    except Exception as exc:
        return {"ok":False,"exception":safe_type(exc)}
def shape(value):
    return isinstance(value,dict) and set(value)=={"pid","birth","ancestors"} and type(value["pid"]) is int and type(value["birth"]) in (int,float) and isinstance(value["ancestors"],list) and all(type(p) is int for p in value["ancestors"])
def main():
    need(home==Path("/scratch/state") and not list(home.iterdir()),"FRESH_HOME")
    report={"scope":"NATIVE_HELLO_COMPONENT_DIAGNOSTIC_ONLY","psutil_version":psutil.__version__ if re.fullmatch(r"[0-9.]+",psutil.__version__) else "other","proc_stat_visible":Path("/proc/stat").exists(),"proc_self_stat_visible":Path("/proc/self/stat").exists(),"proc_pid1_visible":Path("/proc/1/stat").exists()}
    report["process"]=call(psutil.Process,lambda p:p.pid==os.getpid())
    report["monotonic_parameter"]=call(lambda:inspect.signature(psutil.Process()._proc.create_time),lambda sig:"monotonic" in sig.parameters)
    report["birth"]=call(lambda:worker_birth(psutil.Process()),lambda x:type(x) is float)
    report["parents"]=call(lambda:[p.pid for p in psutil.Process().parents()[:3]],lambda x:isinstance(x,list) and all(type(p) is int for p in x))
    report["hello"]=call(hello,shape)
    Path("/scratch/receipt.json").write_text(json.dumps(report,sort_keys=True))
    print("M03_HELLO_DIAG",json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
