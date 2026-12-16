"""M04 projection: synthetic long-line disjoint/overlap UTF-8, no registry/runtime/GET."""
import hashlib, itertools, json, os, pathlib, sys
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.hermes_document import document_result, _checked_projection
PINS={"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601","jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56","jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a"}
def git_blob(b):
    return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
root=pathlib.Path(__file__).resolve().parent
for p,h in PINS.items():
    assert git_blob((root/p).read_bytes())==h,p
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
def guard(event,args):
    if event=="subprocess.Popen" or event.startswith("socket.") or event in ("os.system","os.exec"):
        raise RuntimeError("NO_EXTERNAL_EFFECT")
sys.addaudithook(guard)
print("ENV",sys.version.split()[0],os.uname().sysname,"WITNESS_BLOB",git_blob(pathlib.Path(__file__).read_bytes()),"PINS",len(PINS),flush=True)
# Long UTF-8 lines with nonoverlapping windows, overlapping windows, repeated
# literals, a short final window with hidden prefix and an actual LF boundary.
qs=("ALPHA","BETA","GAMMA","DELTA")
lines=[
    "é"*8100+"ALPHA"+"😀"*40+"BETA"+"z"*550+"GAMMA"+"é"*300+"DELTA",
    "😀"*3830+"BETA"+"x"*260+"ALPHA"+"é"*40+"GAMMA"+"z"*220+"DELTA",
    "p"*240+"GAMMA"+"é"*400+"ALPHA"+"😀"*60+"DELTA"+"z"*300+"BETA",
    "é"*100+"DELTA"+"z"*300+"GAMMA"+"😀"*50+"ALPHA"+"x"*300+"BETA"
]
data="\n".join(lines).encode()
oid=git_blob(data); grant=DocumentGrant("fixture","a"*40,(("long.txt",oid),))
doc=pinned_document_from_bytes(grant,"long.txt",oid,data)
# Independent expected coordinates: derive UTF-8 cut positions by scanning bytes,
# not by reading candidate segments, and search all LF lines before selecting last 3.
cuts=[0]
while cuts[-1]<len(data):
    e=min(len(data),cuts[-1]+16384)
    while e<len(data) and data[e]&192==128:e-=1
    cuts.append(e)
def expected(q):
    matched=[]; offset=0
    for i,line in enumerate(lines,1):
        col=line.find(q)
        if col>=0:
            s=max(0,col-60); e=min(len(line),s+240)
            lo=offset+len(line[:s].encode()); hi=offset+len(line[:e].encode())
            matched.append(dict(line=i,column=col+1,excerpt_start_column=s+1,excerpt=line[s:e],
                excerpt_truncated=s>0 or e<len(line),start_byte=lo,end_byte=hi,
                pages=[j for j,(a,b) in enumerate(zip(cuts,cuts[1:])) if a<hi and b>lo]))
        offset+=len(line.encode())+1
    return dict(query=q,matching_lines=len(matched),shown=min(3,len(matched)),omitted=max(0,len(matched)-3),
        selection="LAST_MATCHING_LINES_IN_FILE_ORDER",matches=matched[-3:])
oracle={q:expected(q) for q in qs}
assert any(len(h["pages"])==2 for v in oracle.values() for h in v["matches"])
assert any(h["excerpt_start_column"]>1 and len(h["excerpt"])<240 for v in oracle.values() for h in v["matches"])
# Four cyclic rotations, not repetition of prior short-line permutations.
for i in range(4):
    order=list(qs[i:]+qs[:i]); args=dict(path="long.txt",commit=grant.commit,find_many=order)
    row=document_result(grant,args,lambda g,p:doc,lambda:True)
    assert row["searches"]==[oracle[q] for q in order]
    assert json.loads(_checked_projection(grant,args,row))==row
    print("PASS_ROTATION",i,flush=True)
# Negative control: alter one visible excerpt coordinate while retaining its
# query, UTF-8 byte length and page numbers; same-line ordering must refuse.
args=dict(path="long.txt",commit=grant.commit,find_many=list(qs))
row=document_result(grant,args,lambda g,p:doc,lambda:True)
hit=row["searches"][0]["matches"][0]
hit["start_byte"]+=1;hit["end_byte"]+=1
try:
    _checked_projection(grant,args,row)
except Refusal:
    print("PASS_CONTRADICTORY_BYTE_COORDINATE_REFUSED",flush=True)
else:
    raise AssertionError("contradictory byte coordinate accepted")
print("RESULT=PASS_SCOPE_LONG_LINE_UTF8_PROJECTION_5_OF_5",flush=True)
