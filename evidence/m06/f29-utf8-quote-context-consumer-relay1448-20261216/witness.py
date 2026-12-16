"""M06 independent DEV consumer: M04 long UTF-8 excerpt vs M06 whole-line context.
Frozen criteria: exact 4096 UTF-8 bytes accepted; 4097 refused, ASCII and
multibyte, even with a fully verified document and visible quote across a page
cut. On a nominal accepted document, a missing zero-result search, missing
positive search, and reordered results must refuse against the trusted
ordered request; never infer business truth or authority. Seven checkpoints,
not an M04 test replay. Only synthetic fixture data, no actual grant.
"""
import copy, hashlib, json, os, pathlib, sys
root=pathlib.Path(__file__).resolve().parent
pins={
 "jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
 "jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
 "jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
 "jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
 "jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a",
 "tools/m06_l10_native_find_dev.py":"b378c99e4814f1982f9f681756fd27730f98653a",
 "tools/m06_l10_transferred_receipt_dev.py":"e494599e204e6dbd5f1a30ae8210a467f2412a6a",
 "tools/m06_l10_receipt_dev.py":"c6dad37397d7aa2853b3b05822baff6bb5d619f8",
 "tools/recovered_skill_guards.py":"33bf7ffaeac5e7147f5584022d64919c3bed4c21",
 "deploy/hermes/upstream-reference/MANIFEST.json":"f74b68036915ae1d359068860e4eebada03d9fe6",
 "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py":"e824ef56bb7b4092e82c80af9cac0c957abd2caf",
 "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py":"072f4680c4fdf8059ca68c7930f303023ee92411",
}
def blob(b):
    return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
def guard(event,args):
    if event=="subprocess.Popen" or event.startswith("socket.") or event in ("os.system","os.exec"):
        raise RuntimeError("NO_EXTERNAL_EFFECT")
sys.addaudithook(guard)
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"))
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, document_page
from jarvis.hermes_document import document_result, _checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt

QUOTE="ALPHA bound exact"
PATH="fixture.txt"
Q=["ALPHA","BETA","absent"]
def make(n,multi):
    tail_bytes=n-len((QUOTE+" ").encode())
    tail=("é"*(tail_bytes//2)+"z"*(tail_bytes%2)) if multi else "z"*tail_bytes
    line=QUOTE+" "+tail
    assert len(line.encode())==n
    if multi: assert len(line)<4096
    raw=("x"*16375+"\n"+line+"\nBETA other proof\n").encode()
    oid=blob(raw)
    grant=DocumentGrant("fixture","a"*40,((PATH,oid),))
    doc=pinned_document_from_bytes(grant,PATH,oid,raw)
    pages=[document_page(doc,i) for i in range(len(doc.segments))]
    args={"commit":grant.commit,"path":PATH,"find_many":list(Q)}
    row=document_result(grant,args,lambda g,p:doc,lambda:True)
    wire=json.loads(_checked_projection(grant,args,row))
    assert wire==row
    assert row["controller_coverage"]=="COMPLETE_VERIFIED"
    assert row["searches"][0]["matches"][0]["pages"]==[0,1]
    assert QUOTE in row["searches"][0]["matches"][0]["excerpt"]
    assert row["searches"][2]["matching_lines"]==0
    return grant,pages,wire,line
def invoke(g,p,w):
    return verify_find_many_receipt(g,PATH,list(Q),"ALPHA",QUOTE,p,w,
        lambda grant,path: grant is g and path==PATH)
def refusal(fn,expected):
    try: fn()
    except Refusal as e: assert str(e)==expected,(str(e),expected)
    else: raise AssertionError("unexpected acceptance: "+expected)
print("ENV",sys.version.split()[0],os.uname().sysname,"WITNESS_BLOB",blob(pathlib.Path(__file__).read_bytes()),"PINS",len(pins),flush=True)
for multi in (False,True):
    for n in (4096,4097):
        g,p,w,line=make(n,multi)
        if n==4096:
            got=invoke(g,p,w)
            assert got["scope"]=="BOUND_TEXT_ONLY" and got["claim_status"]=="UNKNOWN" and got["authority_granted"] is False
            assert got["context"]==line and got["line"]==2
            assert got["verified_search_query"]=="ALPHA" and got["verified_batch_query_count"]==3
            assert got["controller_coverage"]=="COMPLETE_VERIFIED" and got["model_coverage"]=="EXCERPTS_ONLY"
        else:
            refusal(lambda:invoke(g,p,w),"QUOTE_CONTEXT_NOT_BOUNDED")
        print("PASS_CONTEXT", "UTF8" if multi else "ASCII",n,"chars",len(line),"pages",len(p),flush=True)
g,p,w,line=make(4096,True)
for label,change in (
    ("MISSING_EXPLICIT_ZERO",lambda a:a[:-1]),
    ("MISSING_POSITIVE",lambda a:[a[0],a[2]]),
    ("REORDERED_RESULTS",lambda a:[a[1],a[0],a[2]])):
    variant=copy.deepcopy(w)
    variant["searches"]=change(variant["searches"])
    refusal(lambda:invoke(g,p,variant),"FIND_RESULT_MISMATCH")
    print("PASS_"+label,flush=True)
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
print("RESULT=PASS_SCOPE_M06_UTF8_CONTEXT_AND_ORDERED_REQUEST_7_OF_7; PINS_AFTER=12",flush=True)
