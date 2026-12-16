import base64, hashlib, json, os, sys, platform, importlib
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
pins=json.loads((ROOT/"pins.json").read_text())
for pin in pins:
    raw=base64.b64decode(pin["base64"])
    assert blob(raw)==pin["sha"],pin["path"]
    dest=ROOT/pin["path"]
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(raw)
    print("PIN",pin["path"],pin["sha"],flush=True)
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis import m04_controller as ctrl
from test_m04_github_reader import GitHubReaderTests
print("RUNTIME",platform.platform(),sys.version.split()[0],flush=True)
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
f=GitHubReaderTests("test_exact_membership_and_pagination")
f.setUp()
try:
    specs=(("MANDAT.md",9306),("ROADMAP.md",9702),("ETAT.md",651066),
        ("docs/oracle/reuse/CAPABILITES.md",13688),("docs/lot-06/03_SFD.md",1219),
        ("evidence/lot-06/DELIVERY.md",559),("evidence/lot-06/tests-focused.log",565))
    expected={}
    for i,(path,size) in enumerate(specs):
        raw=bytes([65+i])*size
        p=f.repo/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        expected[path]=raw
    f.git("add","-A");f.git("commit","-qm","controller cache fixture")
    commit=f.git("rev-parse","HEAD").decode().strip()
    grant=DocumentGrant("synthetic-p",commit,tuple(sorted((p,blob(v)) for p,v in expected.items())))
    requests=[(p,i,v[i*16384:(i+1)*16384]) for p,v in expected.items()
              for i in range((len(v)+16383)//16384)]
    assert len(requests)==46
    head=f.prefix+"ref/heads/main"
    class BudgetGet:
        def __init__(self,*args,max_calls,wall_seconds,timeout,is_running):
            assert max_calls==128
            self.running=is_running;self.calls=[];self.cache={};self.drift_on=None;self.head_count=0;self.denied=0
            transports.append(self)
        def __call__(self,endpoint):
            if self.running() is not True: raise Refusal("DOCUMENT_REVOKED")
            if len(self.calls)>=128:
                self.denied+=1;raise Refusal("FIXTURE_GET_BUDGET")
            self.calls.append(endpoint)
            if endpoint==head:
                self.head_count+=1
                if self.head_count==self.drift_on:
                    return {"ref":"refs/heads/main","object":{"type":"commit","sha":"0"*40}}
            if endpoint not in self.cache:self.cache[endpoint]=f.get(endpoint)
            return self.cache[endpoint]
    transports=[]
    state=[True]
    opts=dict(repo="fixture/project",grant=grant,gh=None,home=None,token="synthetic-only",
              max_calls=128,wall_seconds=120,is_running=lambda:state[0])
    def walk():
        count=0;refusal=None
        with ctrl.guarded_document_controller(**opts) as (read,running):
            t=transports[-1]
            for p,i,chunk in requests:
                try: row=read(grant,{"path":p,"commit":commit,"index":i})
                except Refusal as exc: refusal=str(exc);break
                assert row["text"].encode()==chunk
                assert row["index"]==i and row["start"]==i*16384
                assert row["end"]==i*16384+len(chunk) and row["source_blob"]==blob(expected[p])
                assert row["source_sha256"]==hashlib.sha256(expected[p]).hexdigest()
                count+=1
        return count,refusal,t
    with patch.object(ctrl,"GhReadOnlyGet",BudgetGet):
        count,refusal,t=walk()
        assert count<46 and refusal=="FIXTURE_GET_BUDGET" and len(t.calls)==128 and t.denied==1
        print("RED_ORIGINAL_CONTROLLER",count,"/46",len(t.calls),"GET",t.denied,"refused",flush=True)
    path=ROOT/"jarvis/m04_controller.py"
    original=path.read_bytes()
    old=b"cache_verified_trees=True)"
    new=b"cache_verified_trees=True,\n                                      cache_verified_documents=True)"
    assert original.count(old)==1
    corrected=original.replace(old,new)
    path.write_bytes(corrected)
    print("ONE_LINE_COMPOSITION",blob(original),blob(corrected),flush=True)
    importlib.invalidate_caches()
    ctrl=importlib.reload(ctrl)
    with patch.object(ctrl,"GhReadOnlyGet",BudgetGet):
        count,refusal,t=walk()
        assert count==46 and refusal is None and len(t.calls)==113 and t.denied==0
        counts=[sum("/"+k+"/" in x for x in t.calls) for k in ("ref","commits","blobs","trees")]
        assert counts==[92,7,7,7],counts
        print("GREEN_COMPOSED_CONTROLLER",count,"/46",len(t.calls),"GET",counts,flush=True)
        args={"path":requests[0][0],"commit":commit,"index":0}
        with ctrl.guarded_document_controller(**opts) as (read,running):
            t=transports[-1];read(grant,args)
            before=len(t.calls);t.drift_on=t.head_count+2
            try:read(grant,args)
            except Refusal as exc:assert str(exc)=="CANONICAL_HEAD_DRIFT"
            else:raise AssertionError("cache drift accepted")
            assert len(t.calls)==before+2 and not running()
            t.drift_on=None
            try:read(grant,args)
            except Refusal as exc:assert str(exc)=="DOCUMENT_REVOKED"
            else:raise AssertionError("drift silently readmitted")
            assert len(t.calls)==before+2
            print("PASS_WARM_CACHE_DRIFT_LATCH",flush=True)
        with ctrl.guarded_document_controller(**opts) as (read,running):
            t=transports[-1];read(grant,args);before=len(t.calls)
            state[0]=False
            try:read(grant,args)
            except Refusal as exc:assert str(exc)=="DOCUMENT_REVOKED"
            else:raise AssertionError("STOP ignored")
            state[0]=True
            assert not running() and len(t.calls)==before
        try:read(grant,args)
        except Refusal as exc:assert str(exc)=="DOCUMENT_REVOKED"
        else:raise AssertionError("escaped callback")
        assert len(t.calls)==before
        print("PASS_WARM_STOP_AND_ESCAPE_NO_GET",flush=True)
    assert f.git("status","--porcelain")==b""
    print("PASS_SCOPE_M04_CACHE_CONTROLLER_COMPOSITION",flush=True)
finally:
    f.doCleanups()
