"""Frozen M04 targeted DEV test: original request vs projected subset.
No native registry or external requests. Prior reorder test not repeated.
Six checks: original request incl explicit zero accepted, missing zero refused,
missing positive refused, duplicate query refused, substituted query refused,
and same subset valid only under its own narrower request.
"""
import copy, hashlib, json, os, pathlib, sys
PINS={"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601","jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56","jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a"}
root=pathlib.Path(__file__).resolve().parent
def blob(data):
    return hashlib.sha1(("blob "+str(len(data))+chr(0)).encode()+data).hexdigest()
def pins():
    for path,sha in PINS.items():
        assert blob((root/path).read_bytes())==sha,path
pins()
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
sys.path.insert(0,str(root))
def deny(event,args):
    if event.startswith("socket.") or event in ("subprocess.Popen","os.system","os.exec"):
        raise RuntimeError("LOCAL_ONLY")
sys.addaudithook(deny)
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant,pinned_document_from_bytes
from jarvis.hermes_document import document_result,_checked_projection
data="alpha bêta\ngamma alpha\n".encode()
oid=blob(data)
grant=DocumentGrant("fixture","1"*40,(("f.md",oid),))
doc=pinned_document_from_bytes(grant,"f.md",oid,data)
def req(q): return {"path":"f.md","commit":grant.commit,"find_many":q}
original=req(["alpha","absent","gamma"])
row=document_result(grant,original,lambda *_:doc,lambda:True)
def accepted(args,r):
    assert json.loads(_checked_projection(grant,args,r))==r
def refused(args,r):
    try:
        _checked_projection(grant,args,r)
    except Refusal as e:
        assert str(e)=="DOCUMENT_PROJECTION_INVALID",str(e)
    else:
        raise AssertionError("unexpected accepted projection")
def mark(x): print("PASS",x,flush=True)
accepted(original,row)
assert [(s["query"],s["matching_lines"]) for s in row["searches"]]==[("alpha",2),("absent",0),("gamma",1)]
mark("explicit_zero_original_request")
subset=copy.deepcopy(row); del subset["searches"][1]
refused(original,subset); mark("missing_zero_refused")
missing=copy.deepcopy(row); del missing["searches"][2]
refused(original,missing); mark("missing_positive_refused")
dup=copy.deepcopy(row); dup["searches"][1]=copy.deepcopy(dup["searches"][0])
refused(original,dup); mark("duplicate_refused")
other=document_result(grant,req(["alpha","bêta","gamma"]),lambda *_:doc,lambda:True)
refused(original,other); mark("substituted_query_refused")
accepted(req(["alpha","gamma"]),subset); mark("subset_valid_only_for_own_request")
pins()
print("PYTHON",sys.version.split()[0],os.uname().sysname,"PID",os.getpid(),"PINS",len(PINS),"WITNESS",blob(pathlib.Path(__file__).read_bytes()))
print("RESULT=PASS_SCOPE_M04_ORIGINAL_REQUEST_BINDING_6_OF_6")
