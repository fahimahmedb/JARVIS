"""M04 DEV synthetic: actual candidate cache + binder, positive FIND_MANY wire.
No worker, lease, native runtime, remote Git, credential, or real project.
"""
import os, sys, json, hashlib, pathlib, itertools
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parent
TMP=ROOT/"tmp"
PINS={
"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
"jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
"jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
"jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
"jarvis/github_document.py":"2f217d42895268b0c5db85541fe0c1342349d387",
"jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a",
"jarvis/m04_controller.py":"b0c5134c6f6ba021173e894953e874b3056a29ab",
"tests/test_m04_github_reader.py":"2ef949d8ada1b226f8c357cbaad5feada4faac18"}
def blob(data): return hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()
print("PYTHON",sys.version.split()[0],os.uname().sysname,"WITNESS",blob(pathlib.Path(__file__).read_bytes()),flush=True)
assert pathlib.Path(os.environ["TMPDIR"]).resolve()==TMP.resolve()
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
for p,h in PINS.items():
    d=(ROOT/p).read_bytes()
    assert blob(d)==h,(p,blob(d),h)
    print("PIN",p,h,len(d),flush=True)
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
counts={"local_git":0,"blocked":0}
def gate(event,args):
    if event=="subprocess.Popen":
        exe,argv,cwd,env=args
        if (os.fsdecode(exe)=="git" and env and env.get("GIT_CONFIG_GLOBAL")=="/dev/null"
            and cwd is not None and pathlib.Path(cwd).resolve().is_relative_to(TMP.resolve())
            and argv[:9]==["git","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c","user.email=fixture@local.invalid"]
            and len(argv)>9 and argv[9] in {"init","add","commit","rev-parse","ls-tree","cat-file","status"}):
            counts["local_git"]+=1
            return
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY")
    if event.startswith("socket.") or event in ("os.system","os.exec"):
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_ONLY")
sys.addaudithook(gate)
from test_m04_github_reader import GitHubReaderTests
from jarvis.memory import DocumentGrant
from jarvis.m04_controller import guarded_native_document_controller
from jarvis.hermes_document import TOOL_NAME
class RegistryDouble:
    def __init__(self): self.entries={}; self.native=None
    def current_scope_key(self): return None
    def get_entry(self,name,scope=None): return self.entries.get((scope or self.native.scope,name))
    def get_tool_names_for_toolset(self,toolset): return [k[1] for k,v in self.entries.items() if v.toolset==toolset]
    def register(self,*,name,toolset,schema,handler,scope,**kwargs):
        assert (scope,name) not in self.entries
        self.entries[scope,name]=SimpleNamespace(toolset=toolset,schema=schema,handler=handler)
    def snapshot_registration(self,name,scope=None): return self.entries.get((scope,name))
    def restore_registration(self,name,*,current,previous,scope):
        if self.entries.get((scope,name)) is not current: return False
        assert previous is None
        del self.entries[scope,name]
        return True
class NativeDouble:
    def __init__(self): self.scope=None; self.registry=RegistryDouble(); self.registry.native=self
    def current_session_tool_scope(self): return self.scope
    @contextmanager
    def session_tool_scope(self,scope):
        prev=self.scope; self.scope=scope
        try: yield
        finally: self.scope=prev
def oracle(text,query):
    raw=text.encode("utf-8")
    cuts=[0]
    while cuts[-1]<len(raw):
        b=min(cuts[-1]+16384,len(raw))
        while True:
            try: raw[cuts[-1]:b].decode("utf-8"); break
            except UnicodeDecodeError: b-=1
        cuts.append(b)
    rows=[]; offset=0
    for i,line in enumerate(text.split("\n"),1):
        col=line.find(query)
        if col!=-1:
            s=max(0,col-60); e=min(len(line),s+240)
            lo=offset+len(line[:s].encode("utf-8")); hi=offset+len(line[:e].encode("utf-8"))
            rows.append(dict(line=i,column=col+1,excerpt_start_column=s+1,excerpt=line[s:e],
                             excerpt_truncated=s>0 or e<len(line),start_byte=lo,end_byte=hi,
                             pages=[j for j,(a,b) in enumerate(zip(cuts,cuts[1:])) if max(a,lo)<min(b,hi)]))
        offset+=len(line.encode("utf-8"))+1
    return dict(query=query,matching_lines=len(rows),shown=min(3,len(rows)),omitted=max(0,len(rows)-3),
                selection="LAST_MATCHING_LINES_IN_FILE_ORDER",matches=rows[-3:])
f=GitHubReaderTests("test_exact_membership_and_pagination")
try:
    f.setUp()
    text="x"*16383+"€TAIL TAIL\né TAIL\nTAIL TAIL\ntail\n€TAIL\nTAIL\né\n"
    raw=text.encode("utf-8")
    (f.repo/f.path).write_bytes(raw)
    f.git("add","-A"); f.git("commit","-qm","find-many fixture")
    commit=f.git("rev-parse","HEAD").decode().strip()
    oid=f.git("rev-parse","HEAD:"+f.path).decode().strip()
    grant=DocumentGrant("synthetic-p",commit,((f.path,oid),))
    queries=("TAIL","€TAIL","é","ABSENT")
    expected={q:oracle(text,q) for q in queries}
    assert [expected[q]["matching_lines"] for q in queries]==[5,2,2,0]
    assert expected["€TAIL"]["matches"][0]["pages"]==[0,1]
    class LocalGet:
        def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout,is_running):
            assert repo=="fixture/project" and token=="fixture-not-a-credential" and max_calls==64
            self.running=is_running
        def __call__(self,endpoint):
            assert self.running() is True and len(f.calls)<64
            return f.get(endpoint)
    native=NativeDouble()
    args={"path":f.path,"commit":commit}
    with patch("jarvis.m04_controller.GhReadOnlyGet",LocalGet):
        with guarded_native_document_controller(native,repo="fixture/project",grant=grant,
                    gh="/synthetic/unused",home=str(f.root),token="fixture-not-a-credential",
                    max_calls=64,wall_seconds=60,is_running=lambda:True) as (name,running):
            assert name==TOOL_NAME and running()
            handler=native.registry.get_entry(name).handler
            for i,order in enumerate(itertools.permutations(queries)):
                before=len(f.calls)
                row=json.loads(handler(dict(args,find_many=list(order))))
                assert row.get("searches")==[expected[q] for q in order],(i,order,row)
                assert row["source_blob"]==oid and row["source_sha256"]==hashlib.sha256(raw).hexdigest()
                assert row["source_bytes"]==len(raw) and row["segment_count"]==2
                assert row["controller_coverage"]=="COMPLETE_VERIFIED" and row["model_coverage"]=="EXCERPTS_ONLY"
                assert len(f.calls)-before==(7 if i==0 else 2),(i,len(f.calls)-before)
            print("BATCH_PERMUTATIONS=24/24 COLD_GET=7 WARM_GET_EACH=2",flush=True)
            for q in queries:
                before=len(f.calls)
                row=json.loads(handler(dict(args,find=q)))
                assert row.get("search")==expected[q],(q,row)
                assert len(f.calls)-before==2
            print("SINGLE_ORACLE=4/4",flush=True)
            assert len(f.calls)==61
            assert len([x for x in f.calls if "/blobs/" in x])==1
            print("GET_TOTAL=61 BLOB_GET=1 BUDGET=64",flush=True)
        assert not native.registry.entries
    assert counts["blocked"]==0
    print("CLEANUP=PASS",counts,flush=True)
finally: f.doCleanups()
print("RESULT=PASS_SCOPE_FIND_MANY_POSITIVE_WIRE_24_PERMUTATIONS_4_SINGLES",flush=True)
