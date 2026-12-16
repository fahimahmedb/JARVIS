"""Frozen M06 consumer seam on M04 selected candidate #7775190582.
Selection changes the producer _checked_projection, not the current M06 verifier.
Only one ordinary three-page synthetic UTF-8 document, no geometry mutations,
no historical runner, no actual lease or native registry. M04 94 methods reused.
Oracle fixed before execution: canonical cut B-2, second cut 2B-2;
literal Q on page 2 and three-word A 😀 Z across pages 0/1; both quotes independently
bound with UNKNOWN claim and no authority; wrong selected query refused.
No source, policy, rights, model, real project, network or activation changes.
"""
import hashlib, json, os, pathlib, sys
root=pathlib.Path(__file__).resolve().parent
pins={
 "jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
 "jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
 "jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
 "jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
 "jarvis/hermes_document.py":"0fb21b03a364f84774ef4c25f3697fefb11547b9",
 "tools/m06_l10_native_find_dev.py":"b378c99e4814f1982f9f681756fd27730f98653a",
 "tools/m06_l10_transferred_receipt_dev.py":"e494599e204e6dbd5f1a30ae8210a467f2412a6a",
 "tools/m06_l10_receipt_dev.py":"c6dad37397d7aa2853b3b05822baff6bb5d619f8",
 "tools/recovered_skill_guards.py":"33bf7ffaeac5e7147f5584022d64919c3bed4c21",
 "deploy/hermes/upstream-reference/MANIFEST.json":"f74b68036915ae1d359068860e4eebada03d9fe6",
 "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py":"e824ef56bb7b4092e82c80af9cac0c957abd2caf",
 "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py":"072f4680c4fdf8059ca68c7930f303023ee92411"
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
assert sys.flags.isolated and __debug__ and set(os.environ) <= {"LC_CTYPE", "__CF_USER_TEXT_ENCODING"}
print("WITNESS",blob(pathlib.Path(__file__).read_bytes()),"PINS",len(pins),"PYTHON",sys.version.split()[0],flush=True)
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"))
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, document_page, DOCUMENT_SEGMENT_BYTES as B
from jarvis.hermes_document import document_result, _checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt
q=["Q","A"]
cross="A 😀 Z"
assert len(cross.split())==3
after="Q second unique statement"
prefix=b"x"*(B-5)+b"\n"+cross.encode()+b"\n"
target=2*B-1
raw=prefix+b"x"*(target-len(prefix)-1)+b"\n"+after.encode()+b"\n"+b"x"*100
g=DocumentGrant("fixture","a"*40,(("fixture.txt",blob(raw)),))
doc=pinned_document_from_bytes(g,"fixture.txt",blob(raw),raw)
pages=[document_page(doc,i) for i in range(len(doc.segments))]
assert len(pages)==3 and [p["end"] for p in pages]==[B-2,2*B-2,len(raw)]
args={"commit":g.commit,"path":"fixture.txt","find_many":q}
row=document_result(g,args,lambda grant,path:doc,lambda:True)
wire=json.loads(_checked_projection(g,args,row))
assert wire==row and [s["query"] for s in wire["searches"]]==q
for search,quote,line,pg,lo in zip(wire["searches"],[after,cross],[4,2],[[2],[0,1]],[target,B-4]):
    assert (search["matching_lines"],search["shown"],search["omitted"])==(1,1,0)
    hit=search["matches"][0]
    assert (hit["line"],hit["column"],hit["excerpt"],hit["pages"],hit["start_byte"],hit["end_byte"])==(line,1,quote,pg,lo,lo+len(quote.encode()))
    assert raw[hit["start_byte"]:hit["end_byte"]].decode()==quote
print("PASS_1_SELECTED_PRODUCER_CANONICAL_BATCH",flush=True)
def current(grant,path):
    return grant is g and path=="fixture.txt"
def verify(query,quote):
    return verify_find_many_receipt(g,"fixture.txt",q,query,quote,pages,wire,current)
for query,quote,line in [("A",cross,2),("Q",after,4)]:
    receipt=verify(query,quote)
    assert receipt["verified_search_query"]==query and receipt["verified_batch_query_count"]==2
    assert receipt["line"]==line and receipt["context"]==quote
    assert receipt["blob"]==blob(raw) and receipt["commit"]==g.commit
    assert receipt["scope"]=="BOUND_TEXT_ONLY" and receipt["claim_status"]=="UNKNOWN" and receipt["authority_granted"] is False
    assert receipt["model_coverage"]=="EXCERPTS_ONLY" and receipt["quote_visible_in_verified_excerpt"] is True
    print("PASS_"+("2_CROSS_CUT_RECEIPT" if query=="A" else "3_ADJACENT_PAGE_RECEIPT"),flush=True)
try:
    verify("Q",cross)
except Refusal as e:
    assert str(e)=="QUOTE_NOT_IN_RETURNED_EXCERPTS",str(e)
else:
    raise AssertionError("UNEXPECTED_CITATION")
print("PASS_4_SELECTED_QUERY_BOUNDARY",flush=True)
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
print("RESULT=PASS_SCOPE_M06_SELECTED_M04_CITATION_SEAM_4_OF_4 PINS_AFTER="+str(len(pins)),flush=True)
