"""R07 independent DEV composition. Frozen before execution.
New fixture: case-sensitive literal Unicode; NFC/NFD visually similar, distinct
query identities, no normalization, no prior long-line or context-limit replay.
Criteria: (1) M04 checked projection and independent exact line oracle agree
on counts, first codepoint column and UTF-8 start of each literal occurrence;
(2) actual M05 summary accepts the same ordered counts, no claimed reading,
truth or model receipt; (3) actual M06 binds two distinct literal quotes to
their respective selected query with exact context and UNKNOWN/false;
(4) selecting the decomposed query cannot cite the composed-only quote.
Four checkpoints, not four maintained tests. Synthetic doc, grant and current
callback; no actual authority, network, model, runtime or project.
"""
import hashlib, json, os, pathlib, shutil, subprocess, sys
root=pathlib.Path(__file__).resolve().parent
pins={
  "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
  "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
  "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
  "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
  "jarvis/hermes_document.py": "c23e7d688a330862a7617a2e52765e6b1a83c19a",
  "tools/m06_l10_native_find_dev.py": "b378c99e4814f1982f9f681756fd27730f98653a",
  "tools/m06_l10_transferred_receipt_dev.py": "e494599e204e6dbd5f1a30ae8210a467f2412a6a",
  "tools/m06_l10_receipt_dev.py": "c6dad37397d7aa2853b3b05822baff6bb5d619f8",
  "tools/recovered_skill_guards.py": "33bf7ffaeac5e7147f5584022d64919c3bed4c21",
  "deploy/hermes/upstream-reference/MANIFEST.json": "f74b68036915ae1d359068860e4eebada03d9fe6",
  "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py": "e824ef56bb7b4092e82c80af9cac0c957abd2caf",
  "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py": "072f4680c4fdf8059ca68c7930f303023ee92411",
  "m05-document-summary.ts": "920e255b6fe025a6c6880050775bdf6d9957e330",
  "m05-consultation-core.ts": "b98e569f635597d8f5cf5a63660de4f85ee58592"
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
print("WITNESS",blob(pathlib.Path(__file__).read_bytes()),"PINS",len(pins),"PYTHON",sys.version.split()[0],flush=True)
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"))
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, document_page
from jarvis.hermes_document import document_result, _checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt
q=["caf\u00e9","cafe\u0301","CAF\u00c9","\u00e9"]
lines=["caf\u00e9 exact preuve unique","cafe\u0301 distinct preuve","CAF\u00c9 majuscule preuve","pr\u00e9fixe caf\u00e9 autre ligne","emoji \U0001f642 sans accent"]
raw=("\n".join(lines)+"\n").encode()
g=DocumentGrant("fixture","a"*40,(("fixture.txt",blob(raw)),))
doc=pinned_document_from_bytes(g,"fixture.txt",blob(raw),raw)
pages=[document_page(doc,i) for i in range(len(doc.segments))]
args={"commit":g.commit,"path":"fixture.txt","find_many":q}
row=document_result(g,args,lambda grant,path:doc,lambda:True)
wire=json.loads(_checked_projection(g,args,row))
assert wire==row and [v["query"] for v in wire["searches"]]==q
expected=[]
for query,search in zip(q,wire["searches"]):
    hits=[(i+1,line.index(query)+1) for i,line in enumerate(lines) if query in line]
    expected.append(len(hits))
    assert search["matching_lines"]==len(hits)
    assert [(m["line"],m["column"]) for m in search["matches"]]==hits
    for m in search["matches"]:
        assert raw[m["start_byte"]:m["end_byte"]].decode()==m["excerpt"]
assert expected==[2,1,1,2],expected
print("PASS_M04_LITERAL_UTF8",expected,flush=True)
node=shutil.which("node")
assert node, "NODE_REQUIRED"
js="""import fs from 'node:fs';
import {summarizeProjection,canDiscloseProjection} from './m05-document-summary.ts';
const w=JSON.parse(fs.readFileSync(0,'utf8'));
const v=summarizeProjection(w);
if(v.kind!=='reported'||!canDiscloseProjection(w))throw Error('M05_REJECTED_VALID_PROJECTION');
if(v.modelReceipt!=='UNKNOWN'||v.ownerReading!=='UNKNOWN'||v.businessVerdict!=='UNKNOWN')throw Error('M05_OVERCLAIM');
console.log(JSON.stringify({queries:v.searches.map(s=>s.query),counts:v.searches.map(s=>s.matchingLines),model:v.modelReceipt,verdict:v.businessVerdict}));
"""
p=subprocess.run([node,"--experimental-strip-types","--input-type=module","-e",js],input=json.dumps(wire),text=True,capture_output=True,cwd=root,timeout=10)
print("NODE_EXIT",p.returncode,"NODE_STDERR",p.stderr,flush=True)
assert p.returncode==0,p.stdout
s=json.loads(p.stdout)
assert s["queries"]==q and s["counts"]==expected
print("PASS_M05_LITERAL_PROJECTION",s,flush=True)
def current(grant,path):
    return grant is g and path=="fixture.txt"
def verify(query,quote):
    return verify_find_many_receipt(g,"fixture.txt",q,query,quote,pages,wire,current)
for i,quote in enumerate(["caf\u00e9 exact preuve","cafe\u0301 distinct preuve"]):
    r=verify(q[i],quote)
    assert r["verified_search_query"]==q[i] and r["verified_batch_query_count"]==4
    assert r["line"]==i+1 and r["context"]==lines[i]
    assert r["scope"]=="BOUND_TEXT_ONLY" and r["claim_status"]=="UNKNOWN" and r["authority_granted"] is False
print("PASS_M06_DISTINCT_LITERAL_QUOTES",flush=True)
try:
    verify(q[1],"caf\u00e9 exact preuve")
except Refusal as e:
    assert str(e)=="QUOTE_NOT_IN_RETURNED_EXCERPTS",str(e)
else:
    raise AssertionError("CROSS_QUERY_QUOTE_ACCEPTED")
print("PASS_M06_CROSS_QUERY_QUOTE_REFUSAL",flush=True)
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
print("RESULT=PASS_SCOPE_R07_LITERAL_UNICODE_COMPOSITION_4_OF_4 PINS_AFTER=14",flush=True)
