"""M06 independent functional DEV: last-three search excerpts versus globally unique citations.
Frozen six checkpoints: independent line oracle; retained unique quote;
early unique quote via other selected query; omitted quote refused in selected
query; duplicate across omitted and retained lines refused; repeated quote
on one line refused. No replay of Unicode or long-line fixtures. No native
runtime, model, credential, network, real project, or authority claim.
"""
import hashlib, json, os, pathlib, sys
root=pathlib.Path(__file__).resolve().parent
pins={
  "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
  "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
  "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
  "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
  "jarvis/hermes_document.py": "e77afaed5b0722eb708af82a577d1851cda19d8b",
  "tools/m06_l10_native_find_dev.py": "b378c99e4814f1982f9f681756fd27730f98653a",
  "tools/m06_l10_transferred_receipt_dev.py": "e494599e204e6dbd5f1a30ae8210a467f2412a6a",
  "tools/m06_l10_receipt_dev.py": "c6dad37397d7aa2853b3b05822baff6bb5d619f8",
  "tools/recovered_skill_guards.py": "33bf7ffaeac5e7147f5584022d64919c3bed4c21",
  "deploy/hermes/upstream-reference/MANIFEST.json": "f74b68036915ae1d359068860e4eebada03d9fe6",
  "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py": "e824ef56bb7b4092e82c80af9cac0c957abd2caf",
  "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py": "072f4680c4fdf8059ca68c7930f303023ee92411"
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
assert sys.flags.isolated and __debug__
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
print("WITNESS",blob(pathlib.Path(__file__).read_bytes()),"PINS",len(pins),"PYTHON",sys.version.split()[0],flush=True)
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"))
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, document_page
from jarvis.hermes_document import document_result, _checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt
q=["ANCHOR","SIDE"]
lines=["ANCHOR SIDE early unique statement; shared repeated statement",
       "SIDE only second line",
       "ANCHOR retained unique statement",
       "ANCHOR same phrase twice / same phrase twice",
       "ANCHOR final line; shared repeated statement"]
raw=("\n".join(lines)+"\n").encode()
g=DocumentGrant("fixture","a"*40,(("fixture.txt",blob(raw)),))
doc=pinned_document_from_bytes(g,"fixture.txt",blob(raw),raw)
pages=[document_page(doc,i) for i in range(len(doc.segments))]
args={"commit":g.commit,"path":"fixture.txt","find_many":q}
row=document_result(g,args,lambda grant,path:doc,lambda:True)
wire=json.loads(_checked_projection(g,args,row))
assert wire==row and [s["query"] for s in wire["searches"]]==q
for query,search in zip(q,wire["searches"]):
    hits=[(i+1,line.index(query)+1) for i,line in enumerate(lines) if query in line]
    assert search["matching_lines"]==len(hits)
    assert search["shown"]==min(3,len(hits)) and search["omitted"]==max(0,len(hits)-3)
    assert [(m["line"],m["column"]) for m in search["matches"]]==hits[-3:]
    assert all(raw[m["start_byte"]:m["end_byte"]].decode()==m["excerpt"] for m in search["matches"])
assert [m["line"] for m in wire["searches"][0]["matches"]]==[3,4,5]
assert [m["line"] for m in wire["searches"][1]["matches"]]==[1,2]
print("PASS_1_LAST_THREE_ORACLE",flush=True)
def current(grant,path):
    return grant is g and path=="fixture.txt"
def verify(query,quote):
    return verify_find_many_receipt(g,"fixture.txt",q,query,quote,pages,wire,current)
def positive(query,quote,line):
    r=verify(query,quote)
    assert r["verified_search_query"]==query and r["verified_batch_query_count"]==2
    assert r["line"]==line and r["context"]==lines[line-1]
    assert r["scope"]=="BOUND_TEXT_ONLY" and r["claim_status"]=="UNKNOWN" and r["authority_granted"] is False
def refused(query,quote,expected):
    try:
        verify(query,quote)
    except Refusal as e:
        assert str(e)==expected,(str(e),expected)
    else:
        raise AssertionError("UNEXPECTED_CITATION")
positive("ANCHOR","retained unique statement",3)
print("PASS_2_RETAINED_UNIQUE",flush=True)
positive("SIDE","early unique statement",1)
print("PASS_3_OTHER_QUERY_VISIBLE",flush=True)
refused("ANCHOR","early unique statement","QUOTE_NOT_IN_RETURNED_EXCERPTS")
print("PASS_4_OMITTED_SELECTED_QUERY",flush=True)
refused("ANCHOR","shared repeated statement","QUOTE_NOT_EXACT_OR_AMBIGUOUS")
print("PASS_5_GLOBAL_DUPLICATE",flush=True)
refused("ANCHOR","same phrase twice","QUOTE_NOT_EXACT_OR_AMBIGUOUS")
print("PASS_6_SAME_LINE_DUPLICATE",flush=True)
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
print("RESULT=PASS_SCOPE_M06_EXCERPT_SELECTION_AND_GLOBAL_UNIQUENESS_6_OF_6 PINS_AFTER="+str(len(pins)),flush=True)
