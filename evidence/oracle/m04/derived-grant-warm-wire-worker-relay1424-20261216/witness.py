"""DEV only: derived M03 grant + affinity-corrected callback + actual M04 verified cache.
Frozen before execution; synthetic local Git, registry fixture, no real credential/network.
Five checkpoints, not maintained suite or native qualification.
"""
import os, sys, pathlib, hashlib, json, threading, ast
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parent
TMP=(ROOT/"tmp").resolve()
assert pathlib.Path(os.environ["TMPDIR"]).resolve()==TMP
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
def blob(data): return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
pins={
"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
"jarvis/core.py":"d15f2904097cacf778d1f7acc77739e145cb089e",
"jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
"jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
"jarvis/supervisor.py":"463a3c73d102f26c35d958deac1e64f4b396d72e",
"jarvis/github_document.py":"2f217d42895268b0c5db85541fe0c1342349d387",
"jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a",
"jarvis/m04_controller.py":"b0c5134c6f6ba021173e894953e874b3056a29ab",
"tests/test_m04_github_reader.py":"2ef949d8ada1b226f8c357cbaad5feada4faac18",
"m03_fixture.py":"ddbf40d93cfe56c9cc89a59a81b10682e4604e7c",
}
print("ENV",os.uname().sysname,sys.version.split()[0],"WITNESS",blob(pathlib.Path(__file__).read_bytes()),flush=True)
for path,pin in pins.items():
    data=(ROOT/path).read_bytes()
    assert blob(data)==pin,(path,blob(data),pin)
    print("PIN",path,pin,len(data),flush=True)
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
counts={"fixture_git":0,"memory_git":0,"blocked":0}
def in_tmp(p): return p is not None and pathlib.Path(os.fsdecode(p)).resolve().is_relative_to(TMP)
def gate(event,args):
    if event=="subprocess.Popen":
        exe,argv,cwd,env=args
        if os.fsdecode(exe)=="git" and env and "GH_TOKEN" not in env and "GITHUB_TOKEN" not in env and env.get("GIT_CONFIG_GLOBAL")=="/dev/null":
            if in_tmp(cwd) and argv[:9]==["git","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c","user.email=fixture@local.invalid"] and len(argv)>9 and argv[9] in {"init","add","commit","rev-parse","ls-tree","cat-file","status"}:
                counts["fixture_git"]+=1; return
            if cwd is None and argv[:6]==["git","--no-replace-objects","-c","protocol.allow=never","-c","core.hooksPath=/dev/null"] and len(argv)>7 and argv[6].startswith("--git-dir=") and in_tmp(argv[6][10:]) and argv[7] in {"rev-parse","ls-tree","cat-file"}:
                counts["memory_git"]+=1; return
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY_OPERATION_REFUSED")
    if event.startswith("socket.") or event in ("os.system","os.posix_spawn","os.exec"):
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY_OPERATION_REFUSED")
sys.addaudithook(gate)
from test_m04_github_reader import GitHubReaderTests
from jarvis.core import Store, LeaseScope
from jarvis.memory import GitMemory, DocumentGrant, document_page, document_matches
from jarvis.supervisor import Supervisor
from jarvis.m04_controller import guarded_native_document_controller_from_claim
from jarvis.hermes_document import TOOL_NAME
# Reuse exact M03 registry fixture classes only, not its tests or LocalReader.
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace
tree=ast.parse((ROOT/"m03_fixture.py").read_text())
classes=[x for x in tree.body if isinstance(x,ast.ClassDef) and x.name in ("RegistryFixture","NativeFixture")]
assert [x.name for x in classes]==["RegistryFixture","NativeFixture"]
exec(compile(ast.Module(body=classes,type_ignores=[]),"m03_fixture.py","exec"),globals())
f=GitHubReaderTests("test_exact_membership_and_pagination")
try:
    f.setUp()
    # Existing fixture contains byte-identical root and nested paths.
    alias=f.path
    path="other.md"
    raw=f.raw
    sha=hashlib.sha256(raw).hexdigest()
    manifest={"project":"synthetic-p","tasks":[{"op":"sha256","name":path,"expected":sha,"source_sha":sha,"label":"derived grant warm wire","priority":1,"capability":"local"}]}
    (f.repo/"jarvis.json").write_text(json.dumps(manifest),encoding="utf-8")
    f.git("add","-A"); f.git("commit","-qm","derived grant fixture")
    commit=f.git("rev-parse","HEAD").decode().strip()
    oid=f.git("rev-parse","HEAD:"+path).decode().strip()
    assert oid==f.git("rev-parse","HEAD:"+alias).decode().strip()
    mem=GitMemory(f.root,"synthetic","synthetic-p")
    cache=f.root/"state-cache"; cache.mkdir(mode=0o700)
    store=Store(f.root/"state.sqlite",cache,create=True)
    try:
        sup=Supervisor(store,[mem])
        admitted=sup.admit_next()
        assert admitted["status"]=="ADMITTED"
        lease=store.claim("m04-derived-worker",seconds=60)
        assert lease["id"]==admitted["task_id"]
        with patch.object(store,"claim",side_effect=AssertionError("SECOND_CLAIM")):
            grant,claim=sup.document_scope_for_lease(lease)
            assert claim[0] is lease and type(claim[1].__self__) is LeaseScope
            assert grant==DocumentGrant("synthetic-p",commit,((path,oid),))
            doc=mem.read_document(grant,path)
            assert len(doc.segments)>1
            native=NativeFixture()
            entered=threading.Event(); release=threading.Event()
            state={"pause_at":None}
            owner_thread=threading.get_ident()
            workers=[]
            class LocalGet:
                def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout,is_running):
                    assert repo=="fixture/project" and token=="synthetic-only" and max_calls==15
                    self.running=is_running
                def __call__(self,endpoint):
                    assert self.running() is True
                    assert threading.get_ident()!=owner_thread
                    assert len(f.calls)<15
                    workers.append(threading.get_ident())
                    value=f.get(endpoint)
                    if len(f.calls)==state["pause_at"]:
                        assert endpoint==f.prefix+"ref/heads/main"
                        entered.set()
                        assert release.wait(5)
                    return value
            args={"commit":commit,"path":path}
            refused={"error":"DOCUMENT_READ_REFUSED"}
            before_events=store.status()["event_count"]
            with ThreadPoolExecutor(max_workers=1) as pool, patch("jarvis.m04_controller.GhReadOnlyGet",LocalGet):
                with guarded_native_document_controller_from_claim(sup,native,repo="fixture/project",grant=grant,claim=claim,gh="/synthetic/not-executed",home="/synthetic/not-used",token="synthetic-only",max_calls=15,wall_seconds=12.0,timeout=1.0) as (tool,running):
                    assert tool==TOOL_NAME and running() is True
                    scope=native.current_session_tool_scope()
                    scope_path=pathlib.Path(scope)
                    handler=native.registry.get_entry(tool).handler
                    def work(a): return pool.submit(copy_context().run,handler,a)
                    assert json.loads(pool.submit(handler,{**args,"index":0}).result(5))==refused and not f.calls
                    page=json.loads(work({**args,"index":0}).result(5))
                    assert page==document_page(doc,0) and len(f.calls)==5
                    assert store.status()["event_count"]==before_events
                    print("PASS_DERIVED_GRANT_COLD_WORKER_PAGE_5_GET",flush=True)
                    assert json.loads(work({"commit":commit,"path":alias,"index":0}).result(5))==refused and len(f.calls)==5
                    print("PASS_SAME_BLOB_UNGRANTED_ALIAS_REFUSED_ZERO_GET",flush=True)
                    row=json.loads(work({**args,"find":"BLOCK_LATE"}).result(5))
                    assert row["search"]==document_matches(doc,"BLOCK_LATE",3) and row["model_coverage"]=="EXCERPTS_ONLY"
                    assert len(f.calls)==7 and f.calls[-2:]==[f.prefix+"ref/heads/main"]*2
                    assert store.status()["event_count"]==before_events
                    print("PASS_WARM_WORKER_FIND_2_GET_EXACT_ORACLE",flush=True)
                    state["pause_at"]=len(f.calls)+2
                    future=work({**args,"find":"BLOCK_LATE"})
                    try:
                        assert entered.wait(5)
                        store.stop("synthetic-p",value=True)
                    finally:
                        release.set()
                    assert json.loads(future.result(5))==refused and len(f.calls)==9
                    task=store.status()["tasks"][0]
                    assert task["status"]=="BLOCK" and task["reason"]=="STOP_EFFECT_OUTCOME_UNKNOWN"
                    assert task["generation"]==lease["generation"]+1 and task["owner"] is None and task["lease_until"] is None
                    assert not claim[1]() and not running()
                    print("PASS_OWNER_THREAD_STOP_DURING_WORKER_WARM_HEAD_QUARANTINE",flush=True)
                    store.stop("synthetic-p",value=False)
                    assert json.loads(work({**args,"index":0}).result(5))==refused and len(f.calls)==9
                    assert store.status()["tasks"][0]==task and not store.status()["receipts"]
                    escaped=copy_context()
                assert not native.registry.entries and not scope_path.exists()
                assert json.loads(pool.submit(escaped.run,handler,{**args,"index":0}).result(5))==refused
                assert len(f.calls)==9 and len(set(workers))==1 and not store.status()["receipts"]
                assert sum(1 for x in f.calls if "/blobs/" in x)==1
                print("PASS_RESUME_ESCAPE_CLEANUP_SINGLE_LEASE_NO_RECEIPT",flush=True)
    finally:
        store.db.close()
finally:
    f.doCleanups()
assert counts["blocked"]==0 and counts["fixture_git"]>0 and counts["memory_git"]>0
print("AUDIT",json.dumps(counts,sort_keys=True),flush=True)
print("RESULT=PASS_SCOPE_M04_DERIVED_GRANT_WARM_WIRE_WORKER_5_OF_5",flush=True)
