"""New DEV composition: canonical empty-page sentinel vs zero searches vs missing evidence.
Frozen before execution. Three synthetic documents: empty, LF-only, one positive line.
Criteria: actual M04 checked page/search projections distinguish 0/0 source/segments
from 1/1 and positive source; every transport includes index 0 even for zero segments.
Actual M05 reports explicit ordered zero counts, not UNKNOWN, while absent/empty
batch is not accepted. Actual M06 refuses missing page evidence and refuses citation
on an empty or no-match document; positive control binds exact context, UNKNOWN,
authority false. No actual project, authority, native transport, runtime or model.
Prior empty-page M04/M06 fragment proof is reused conceptually, not replayed;
new seam is real M04->M05->M06 on the same wires and sentinel.
"""
import hashlib, json, os, pathlib, shutil, subprocess, sys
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
 "m05-document-summary.ts":"920e255b6fe025a6c6880050775bdf6d9957e330",
 "m05-consultation-core.ts":"b98e569f635597d8f5cf5a63660de4f85ee58592"
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
for p,h in pins.items():
    assert blob((root/p).read_bytes())==h,p
print("WITNESS",blob(pathlib.Path(__file__).read_bytes()),"PINS_BEFORE",len(pins),"PYTHON",sys.version.split()[0],"PID",os.getpid(),flush=True)
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"))
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, verify_document_pages
from jarvis.hermes_document import document_result, _checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt
q=["absent","preuve"]
rows=[]; fixtures=[]
for raw,counts,segments in [(b"",[0,0],0),(b"\n",[0,0],1),(b"preuve unique ici\n",[0,1],1)]:
    g=DocumentGrant("fixture","a"*40,(("fixture.txt",blob(raw)),))
    doc=pinned_document_from_bytes(g,"fixture.txt",blob(raw),raw)
    def project(args):
        a={"commit":g.commit,"path":"fixture.txt",**args}
        row=document_result(g,a,lambda grant,path:doc,lambda:True)
        return json.loads(_checked_projection(g,a,row))
    page=project({"index":0})
    assert page["segment_count"]==segments and page["index"]==0 and page["start"]==0
    assert page["end"]==len(raw) and page["text"].encode()==raw
    assert page["segment_sha256"]==hashlib.sha256(raw).hexdigest()
    assert verify_document_pages(g,"fixture.txt",[page])==doc
    row=project({"find_many":q})
    assert row["source_bytes"]==len(raw) and row["segment_count"]==segments
    assert row["source_blob"]==blob(raw) and row["source_sha256"]==hashlib.sha256(raw).hexdigest()
    assert [s["query"] for s in row["searches"]]==q
    oracle=[sum(query in line for line in raw.decode().split("\n")) for query in q]
    assert oracle==counts and [s["matching_lines"] for s in row["searches"]]==counts
    for s,n in zip(row["searches"],counts):
        assert s["shown"]==n and s["omitted"]==0 and len(s["matches"])==n
    rows.append(row); fixtures.append((g,page,row))
print("PASS_M04_SENTINEL_AND_ORDERED_ZERO_COUNTS",[(r["source_bytes"],r["segment_count"]) for r in rows],flush=True)
node=shutil.which("node")
assert node,"NODE_REQUIRED"
js="""import fs from 'node:fs';
import {summarizeProjection,canDiscloseProjection} from './m05-document-summary.ts';
const rows=JSON.parse(fs.readFileSync(0,'utf8'));
const expected=[[0,0,0,0],[1,1,0,0],[18,1,0,1]];
for(let i=0;i<rows.length;i++){
 const w=rows[i],v=summarizeProjection(w);
 if(v.kind!=='reported'||!canDiscloseProjection(w))throw Error('M05_REJECTED_VALID_PROJECTION_'+i);
 if(v.modelReceipt!=='UNKNOWN'||v.ownerReading!=='UNKNOWN'||v.businessVerdict!=='UNKNOWN')throw Error('M05_OVERCLAIM');
 const got=[v.sourceBytes,v.segmentCount,...v.searches.map(s=>s.matchingLines)];
 if(JSON.stringify(got)!==JSON.stringify(expected[i])||v.searches.map(s=>s.query).join(',')!=='absent,preuve')throw Error('M05_WRONG_COUNTS_'+JSON.stringify(got));
}
for(const bad of [{...rows[0],searches:[]},Object.fromEntries(Object.entries(rows[0]).filter(([k])=>k!=='searches'))]){
 if(summarizeProjection(bad).kind!=='unknown'||canDiscloseProjection(bad))throw Error('M05_MISSING_BATCH_TREATED_AS_ZERO');
}
console.log('PASS_M05_EMPTY_VS_MISSING_AND_NONEMPTY_ZERO',JSON.stringify(expected));
"""
p=subprocess.run([node,"--experimental-strip-types","--input-type=module","-e",js],input=json.dumps(rows),text=True,capture_output=True,cwd=root,timeout=10)
print("NODE_EXIT",p.returncode,"NODE_STDOUT",p.stdout,"NODE_STDERR",p.stderr,flush=True)
assert p.returncode==0
def verify(fixture,pages):
    g,page,row=fixture
    return verify_find_many_receipt(g,"fixture.txt",q,"preuve","preuve unique ici",pages,row,lambda grant,path:grant is g and path=="fixture.txt")
def refuse(f,pages,reason):
    try: verify(f,pages)
    except Refusal as e: assert str(e)==reason,(str(e),reason)
    else: raise AssertionError("EXPECTED_REFUSAL_"+reason)
refuse(fixtures[0],[],"DOCUMENT_COVERAGE_COUNT")
refuse(fixtures[0],[fixtures[0][1]],"QUOTE_NOT_IN_RETURNED_EXCERPTS")
refuse(fixtures[1],[fixtures[1][1]],"QUOTE_NOT_IN_RETURNED_EXCERPTS")
print("PASS_M06_MISSING_SENTINEL_AND_NO_MATCH_REFUSALS",flush=True)
r=verify(fixtures[2],[fixtures[2][1]])
assert r["scope"]=="BOUND_TEXT_ONLY" and r["claim_status"]=="UNKNOWN" and r["authority_granted"] is False
assert r["context"]=="preuve unique ici" and r["line"]==1 and r["verified_search_query"]=="preuve" and r["verified_batch_query_count"]==2
print("PASS_M06_POSITIVE_CONTROL",flush=True)
for p,h in pins.items(): assert blob((root/p).read_bytes())==h,p
print("RESULT=PASS_SCOPE_R07_EMPTY_SOURCE_CONSUMER_4_OF_4 PINS_AFTER=14",flush=True)
