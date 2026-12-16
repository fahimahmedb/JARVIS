"""R07 synthetic source-slice composition. No native binder, no network/gh/credential.
Input payload supplied by the caller; all source bytes pinned before execution.
The new subject is M03 read-only SQLite callback + exact M04 strict adapter/latch.
No M03 standalone regression or historical non-admissible binder replay.
"""
import ast, hashlib, re, sqlite3, sys, tempfile, textwrap, threading, types, unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Event

PINS = {
    "bridge_core": "8d94f837c7c40f39e9478fda6715012883c5c6fe",
    "pr106_core": "4d34003bc6218bf993a6ebe2a93743733f6a1cf5",
    "scope_patch": "a389aeecdaad23733a5ddaa9943ddff1d6a85b2b",
    "bridge_supervisor": "1abc6f00e0433c47b7ce999c20a2a374989b14cb",
    "m04_controller": "b0c5134c6f6ba021173e894953e874b3056a29ab",
    "memory": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
}
def blob(s):
    b = s.encode("utf-8")
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def exact_node(src, name, parent=None):
    nodes=ast.parse(src).body
    if parent:
        nodes=next(n for n in nodes if isinstance(n,ast.ClassDef) and n.name==parent).body
    node=next(n for n in nodes if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name==name)
    start=min([node.lineno]+[d.lineno for d in node.decorator_list])
    return "".join(src.splitlines(keepends=True)[start-1:node.end_lineno])

def apply_patch(src, patch):
    hunks=re.split(r"(?m)^@@[^\n]*@@[^\n]*\n",patch)[1:]
    assert len(hunks)==8
    for h in hunks:
        rows=h.splitlines(keepends=True)
        assert all(x[0] in " +-" for x in rows)
        old="".join(x[1:] for x in rows if x[0] in " -")
        new="".join(x[1:] for x in rows if x[0] in " +")
        assert src.count(old)==1
        src=src.replace(old,new,1)
    return src

def module(name,source,ns=None):
    m=types.ModuleType(name)
    if ns: m.__dict__.update(ns)
    sys.modules[name]=m
    exec(compile(source,name,"exec"),m.__dict__)
    return m

print("PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,"THREADSAFETY",sqlite3.threadsafety,flush=True)
assert sqlite3.threadsafety==3
print("RUNNER",blob(payload["runner"]),flush=True)
assert blob(payload["runner"])==payload["runner_sha"]
src=payload["sources"]
assert set(src)==set(PINS)
for name,pin in PINS.items():
    assert blob(src[name])==pin,(name,blob(src[name]),pin)
    print("PIN",name,pin,flush=True)

old=exact_node(src["bridge_core"],"stop","Store")
new=exact_node(src["pr106_core"],"stop","Store")
assert src["bridge_core"].count(old)==1
combined=src["bridge_core"].replace(old,new,1)
assert blob(combined)=="c6aae2733e9ed87d83a8399b0289ae9362a8f5b2"
candidate=apply_patch(combined,src["scope_patch"])
assert blob(candidate)=="d15f2904097cacf778d1f7acc77739e145cb089e"
print("RECONSTRUCTED_CORE",blob(candidate),flush=True)

pkg=types.ModuleType("jarvis")
pkg.__path__=[]
sys.modules["jarvis"]=pkg
core=module("jarvis.core",candidate)
Refusal=core.Refusal
mem_slice=exact_node(src["memory"],"_document_path")+exact_node(src["memory"],"DocumentGrant")
memory=module("jarvis.memory",mem_slice,{"dataclass":dataclass,"SAFE_NAME":core.SAFE_NAME,
       "HEX40":re.compile(r"[0-9a-f]{40}\Z"),"Refusal":Refusal})
DocumentGrant=memory.DocumentGrant

# GitMemory is a type/metadata fixture; no real repository, Git or admission.
class GitMemory:
    def __init__(self,project): self.project=project

claim_source=textwrap.dedent(exact_node(src["bridge_supervisor"],"claim_document_scope","Supervisor"))
supervisor=module("jarvis.supervisor_slice",claim_source,
                  {"DocumentGrant":DocumentGrant,"GitMemory":GitMemory,"Refusal":Refusal})
class SupervisorFixture:
    claim_document_scope=supervisor.claim_document_scope
    def __init__(self,store):
        self.store=store
        self.memories=(GitMemory("alpha"),GitMemory("beta"))

# Explicit boundary doubles. No Hermes registry, native binder or real reader imported.
class TransportFixture:
    def __init__(self,*args,**kwargs):
        assert args==("synthetic","no-gh","no-home","no-token")
class ReaderFixture:
    counts={}
    def __init__(self,repo,project,transport,**kwargs):
        assert isinstance(transport,TransportFixture)
        self.project=project
    def read_document(self):
        self.counts[self.project]=self.counts.get(self.project,0)+1
        return {"result":"SYNTHETIC_READY","project":self.project}
def document_result(grant,args,read_document,running):
    assert args=={"index":0}
    return read_document()

class RegistryFixture:
    def __init__(self):
        self.handler=None
        self.entries=0
REFUSED={"result":"DOCUMENT_READ_REFUSED"}

@contextmanager
def registry_boundary(native,**kwargs):
    # This is deliberately not guarded_native_document_controller / native bind_document_tool.
    assert type(native) is RegistryFixture and native.handler is None
    with m04.guarded_document_controller(**kwargs) as (read,running):
        native.entries+=1
        grant=kwargs["grant"]
        def handler():
            try: return read(grant,{"index":0})
            except Refusal: return REFUSED
        native.handler=handler
        try: yield "synthetic_document",running
        finally: native.handler=None

m04_slice=exact_node(src["m04_controller"],"guarded_document_controller")+exact_node(src["m04_controller"],"guarded_native_document_controller_from_claim")
m04=module("jarvis.m04_controller_slice",m04_slice,
           {"contextmanager":contextmanager,"Event":Event,"Refusal":Refusal,
            "DocumentGrant":DocumentGrant,"GhReadOnlyGet":TransportFixture,
            "GitHubDocumentReader":ReaderFixture,"document_result":document_result,
            "guarded_native_document_controller":registry_boundary})
print("SLICES",blob(mem_slice),blob(claim_source),blob(m04_slice),flush=True)

# Acceptance frozen here: worker positive; one claim; no state writes by reader;
# identity mismatch before fixture entry; transient refusal sticky; project STOP isolated;
# cleanup denies escaped reader. No native or real-effect claims.
class Composition(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="r07-synth-worker-")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.assertEqual(self.root.stat().st_mode & 0o777,0o700)
        self.fixtures=self.root/"fixtures"; self.fixtures.mkdir()
        (self.fixtures/"a.txt").write_bytes(b"synthetic A")
        (self.fixtures/"b.txt").write_bytes(b"synthetic B")
        self.store=core.Store(self.root/"state.sqlite",self.fixtures,create=True)
        self.addCleanup(self.store.close)
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)
        self.supervisor=SupervisorFixture(self.store)
        ReaderFixture.counts={}
        self.owner_thread=threading.get_ident()
    def grant(self,project):
        return DocumentGrant(project,"a"*40,(("file.txt","b"*40),))
    def claim(self,project="alpha"):
        name="a.txt" if project=="alpha" else "b.txt"
        h=core.digest((self.fixtures/name).read_bytes())
        tid=self.store.submit(project,"sha256",name,h,h)["task_id"]
        grant=self.grant(project)
        claim=self.supervisor.claim_document_scope(grant,seconds=30)
        self.assertEqual(claim[0]["id"],tid)
        self.assertEqual(claim[0]["generation"],1)
        self.assertEqual(claim[0]["attempts"],1)
        self.assertIs(claim[1].__self__._store,self.store)
        return grant,claim
    def open(self,grant,claim,registry):
        return m04.guarded_native_document_controller_from_claim(
            self.supervisor,registry,repo="synthetic",grant=grant,claim=claim,
            gh="no-gh",home="no-home",token="no-token",max_calls=4,wall_seconds=4)
    def worker(self,fn):
        def run():
            self.assertNotEqual(threading.get_ident(),self.owner_thread)
            return fn()
        return self.pool.submit(run).result(timeout=3)
    def nclaim(self):
        return self.store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
    def test_worker_nominal_and_cleanup(self):
        grant,claim=self.claim()
        r=RegistryFixture(); before=self.store.status()
        with self.open(grant,claim,r) as (_,running):
            escaped=r.handler
            self.assertEqual(self.worker(escaped),{"result":"SYNTHETIC_READY","project":"alpha"})
            self.assertTrue(self.worker(running))
            self.assertEqual(self.store.status(),before)
            self.assertEqual(self.nclaim(),1)
            self.assertEqual(ReaderFixture.counts,{"alpha":1})
        self.assertIsNone(r.handler)
        self.assertEqual(self.worker(escaped),REFUSED)
        self.assertEqual(ReaderFixture.counts,{"alpha":1})
        self.assertEqual(r.entries,1)
    def test_mismatch_refused_before_registry(self):
        grant,claim=self.claim()
        r=RegistryFixture()
        with self.assertRaisesRegex(Refusal,"DOCUMENT_CONTROLLER_SCOPE_INVALID"):
            with self.open(self.grant("beta"),claim,r): self.fail("unexpected registry entry")
        self.assertEqual(r.entries,0)
        self.assertEqual(ReaderFixture.counts,{})
        self.assertEqual(self.nclaim(),1)
    def test_busy_refusal_is_sticky(self):
        grant,claim=self.claim()
        r=RegistryFixture()
        with self.open(grant,claim,r) as (_,running):
            self.assertEqual(self.worker(r.handler)["result"],"SYNTHETIC_READY")
            with self.store.tx():
                self.assertEqual(self.worker(r.handler),REFUSED)
            self.assertTrue(self.worker(claim[1]))
            self.assertFalse(self.worker(running))
            self.assertEqual(self.worker(r.handler),REFUSED)
            self.assertEqual(ReaderFixture.counts,{"alpha":1})
            self.assertEqual(self.nclaim(),1)
    def test_committed_project_stop_isolated(self):
        a,ca=self.claim("alpha"); b,cb=self.claim("beta")
        ra,rb=RegistryFixture(),RegistryFixture()
        with self.open(a,ca,ra),self.open(b,cb,rb):
            self.assertEqual(self.worker(ra.handler)["project"],"alpha")
            self.assertEqual(self.worker(rb.handler)["project"],"beta")
            self.store.stop("alpha")
            self.assertEqual(self.worker(ra.handler),REFUSED)
            self.assertEqual(self.worker(rb.handler)["project"],"beta")
            self.assertEqual(ReaderFixture.counts,{"alpha":1,"beta":2})
            row=next(x for x in self.store.status()["tasks"] if x["id"]==ca[0]["id"])
            self.assertEqual((row["status"],row["reason"]),("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN"))
            self.assertEqual(self.nclaim(),2)

result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Composition))
print("RESULT",result.testsRun,len(result.failures),len(result.errors),"PASS" if result.wasSuccessful() else "FAIL",flush=True)
sys.exit(0 if result.wasSuccessful() else 1)
