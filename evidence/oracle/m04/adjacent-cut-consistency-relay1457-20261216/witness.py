"""Frozen adjacent canonical UTF-8 cut consistency discriminant.
Run on the unmodified candidate (RED diagnostic), then the minimal patch (GREEN).
An independently calculated maximum step proves the modified projection impossible.
Two valid producer results plus contradiction, not an authenticity claim.
"""
import copy, hashlib, json, os, pathlib, sys
root=pathlib.Path(__file__).resolve().parent
def blob(b): return hashlib.sha1(("blob "+str(len(b))+chr(0)).encode()+b).hexdigest()
pins={"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601","jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56","jarvis/hermes_document.py":sys.argv[2]}
def verify():
    for path,sha in pins.items(): assert blob((root/path).read_bytes())==sha,path
verify()
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
sys.path.insert(0,str(root))
def deny(event,args):
    if event.startswith("socket.") or event in ("subprocess.Popen","os.system","os.exec"):
        raise RuntimeError("LOCAL_ONLY")
sys.addaudithook(deny)
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant,pinned_document_from_bytes, DOCUMENT_SEGMENT_BYTES as B
from jarvis.hermes_document import document_result,_checked_projection
def make(q,backoff):
    ch={1:"é",2:"€",3:"😀"}[backoff]
    prefix=b"x"*(B-backoff-2)+b"\nA"+ch.encode()+b"Z\n"
    target=2*B-backoff+1
    data=prefix+b"x"*(target-len(prefix)-1)+b"\nQ\n"+b"x"*100
    oid=blob(data); g=DocumentGrant("fixture","1"*40,(("f.md",oid),))
    d=pinned_document_from_bytes(g,"f.md",oid,data)
    a={"path":"f.md","commit":g.commit,"find_many":q}
    row=document_result(g,a,lambda *_:d,lambda:True)
    h={s["query"]:s["matches"][0] for s in row["searches"]}
    assert d.segments[0].end==B-backoff
    assert h["A"]["pages"]==[0,1] and h["Q"]["pages"]==[2]
    assert h["Q"]["start_byte"]==target
    # A excerpt crosses page0/1, only one character boundary within its
    # canonical cut interval: after A, before the multibyte character.
    first=h["A"]["start_byte"]
    boundaries=[first+len(h["A"]["excerpt"][:i].encode()) for i in range(1,len(h["A"]["excerpt"]))]
    feasible=[p for p in boundaries if B-backoff<=p<=B]
    assert feasible==[B-backoff],feasible
    # Moving Q into page1 forces cut2 >= end(Q), exceeding cut1+B.
    assert h["Q"]["end_byte"]>feasible[0]+B
    assert json.loads(_checked_projection(g,a,row))==row
    bad=copy.deepcopy(row)
    next(s for s in bad["searches"] if s["query"]=="Q")["matches"][0]["pages"]=[1]
    return g,a,bad
mode=sys.argv[1]
assert mode in ("red","green")
count=0; observed=0
# Backoff 2/3 puts Q below 2B so both local page labels fit;
# backoff1 would put Q at 2B, already refused by old local bound.
for k in (2,3):
    for q in (["A","Q"],["Q","A"]):
        g,a,bad=make(q,k)
        try:
            _checked_projection(g,a,bad)
        except Refusal as e:
            assert str(e)=="DOCUMENT_PROJECTION_INVALID",str(e)
            refused=True
        else: refused=False
        print("CASE",k,q,"nominal=PASS","contradiction="+("REFUSED" if refused else "ACCEPTED"),flush=True)
        assert refused==(mode=="green")
        count+=1; observed+=not refused
verify()
print("PYTHON",sys.version.split()[0],os.uname().sysname,"PID",os.getpid(),"PINS",len(pins),"WITNESS",blob(pathlib.Path(__file__).read_bytes()))
print("RESULT",mode,"cases",count,"impossible_accepted",observed,flush=True)
