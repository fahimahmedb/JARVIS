"""R07 DEV seam: exact M04 producer + archived M04/M06 wire -> M05 candidate.
Run in fresh isolated scratch with source and bundle pins from receipt. No model,
real project, registry, server, credentials or network. Reader and running guard
are explicit in-memory fixture doubles. Expected criteria fixed before execution.
"""
import hashlib, json, os, pathlib, platform, subprocess, sys
from jarvis.memory import DocumentGrant, TextSegment, PinnedDocument, pinned_document_from_bytes
from jarvis.hermes_document import document_result, _checked_projection

B=16384
N=33000
rows=[]
def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()

for a in ["Z","é","€","😀"]:
    for b in ["Z","é","€","😀"]:
        n1,n2=len(a.encode()),len(b.encode())
        c1=B-n1+1
        c2=c1+B-n2+1
        start1,start2=c1-1,c2-1
        first,second="A"+a,"B"+b
        text=("x"*(start1-1)+"\n"+first+"\n"+
              "x"*(start2-start1-len(first.encode())-2)+"\n"+second+"\n"+
              "x"*(N-start2-len(second.encode())-1))
        data=text.encode()
        assert len(data)==N
        oid=blob(data)
        grant=DocumentGrant("synthetic-p","a"*40,(("synthetic.txt",oid),))
        doc=pinned_document_from_bytes(grant,"synthetic.txt",oid,data)
        assert [s.end for s in doc.segments]==[c1,c2,N]
        args={"path":"synthetic.txt","commit":grant.commit,"find_many":["A","B","absent"]}
        result=document_result(grant,args,lambda g,p:doc,lambda:True)
        _checked_projection(grant,args,result)
        assert result["source_blob"]==oid
        assert result["source_sha256"]==hashlib.sha256(data).hexdigest()
        assert result["source_bytes"]==N and result["segment_count"]==3
        assert [q["matching_lines"] for q in result["searches"]]==[1,1,0]
        assert [q["matches"][0]["pages"] for q in result["searches"][:2]]==[[0,1],[1,2]]
        for q,start,word in zip(result["searches"][:2],[start1,start2],[first,second]):
            m=q["matches"][0]
            assert m["excerpt"]==word and m["start_byte"]==start
            assert data[m["start_byte"]:m["end_byte"]].decode()==word
        rows.append({"label":f"actual-cut-{n1}-{n2}","projection":result})
        if (n1,n2)==(4,4):
            # Real verifier accepts complete valid bytes in a non-greedy partition;
            # document_result must normalize before projection. Split on ASCII.
            seg=doc.segments[0]
            assert seg.text[99]=="x"
            split=TextSegment(0,100,seg.text[:100]),TextSegment(100,seg.end,seg.text[100:])
            nongreedy=PinnedDocument(doc.project,doc.commit,doc.path,doc.blob,doc.sha256,doc.size,split+doc.segments[1:])
            normalized=document_result(grant,args,lambda g,p:nongreedy,lambda:True)
            assert normalized==result
            rows.append({"label":"actual-nongreedy-reader-normalized","projection":normalized})
assert len(rows)==17
pathlib.Path("actual-projections.json").write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")
print("PYTHON",platform.python_version(),"ACTUAL_PRODUCER_CHECKPOINTS=17","BYTES=33000",flush=True)
node=r"""
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {summarizeProjection,canDiscloseProjection,receiveConsultation,toggleProof,isProofOpen} from './m05-consultation-summary.ts'
import {parseConsultation} from './m05-consultation-core.ts'
const rows=JSON.parse(readFileSync('actual-projections.json','utf8'))
const bundle=JSON.parse(readFileSync('batch-receipt-bundle.json','utf8'))
const exact=JSON.parse(bundle.wire)
const sha=v=>createHash('sha256').update(v).digest('hex')
function view(d, serialized=JSON.stringify(d)){
 const scope=['fixture-fleet','synthetic-p','fixture-profile'];
 const snap=parseConsultation({scope,status:{source:'PINNED_CLOSED_DEV',scope,source_sha256:'b'.repeat(64),captured_at:1,observed_at:2,freshness:'UNKNOWN',fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'PRESENT_OBSERVED',raw_tasks:[],execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'},document:d,document_sha256:sha(serialized),environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN'})
 assert.ok(snap)
 return {kind:'ready',snapshot:snap,documentFingerprint:sha(JSON.stringify(d))}
}
function check(d,label,serialized){
 const s=summarizeProjection(d)
 assert.equal(s.kind,'reported',label)
 assert.deepEqual(s.searches.map(q=>[q.query,q.matchingLines,q.shown,q.omitted]),d.searches.map(q=>[q.query,q.matching_lines,q.shown,q.omitted]),label)
 assert.deepEqual([s.modelReceipt,s.ownerReading,s.businessVerdict],['UNKNOWN','UNKNOWN','UNKNOWN'],label)
 assert.equal(s.sourceBlob,d.source_blob,label)
 assert.equal(canDiscloseProjection(d),true,label)
 const v=view(d,serialized); const c=receiveConsultation({view:{kind:'loading'},openKey:null},v)
 assert.equal(isProofOpen(c),false,label)
 assert.equal(isProofOpen(toggleProof(c,v)),true,label)
 console.log('PASS',label)
}
for(const {projection,label} of rows)check(projection,label)
check(exact,'archived-exact-M04-wire',bundle.wire)
assert.deepEqual(bundle.queries,exact.searches.map(s=>s.query))
assert.equal(bundle.receipts.length,4)
for(const receipt of bundle.receipts){
 const s=exact.searches.find(q=>q.query===receipt.verified_search_query)
 assert.ok(s?.matches.some(m=>m.line===receipt.line&&m.excerpt===receipt.context&&m.excerpt.includes(receipt.quote)))
 assert.equal(receipt.blob,exact.source_blob)
 assert.equal(receipt.text_sha256,exact.source_sha256)
 assert.deepEqual([receipt.scope,receipt.claim_status,receipt.authority_granted],['BOUND_TEXT_ONLY','UNKNOWN',false])
}
assert.equal(exact.searches.find(s=>s.query==='absent').matching_lines,0)
console.log('PASS archived-M06-receipt-alignment 4 receipts, no reexecution')
const prior=view(exact,bundle.wire)
const opened=toggleProof(receiveConsultation({view:{kind:'loading'},openKey:null},prior),prior)
assert.equal(isProofOpen(opened),true)
const extended={...exact,receipts:bundle.receipts}
assert.equal(canDiscloseProjection(extended),false)
const next=view(extended)
const current=receiveConsultation(opened,next)
assert.equal(isProofOpen(current),false)
assert.equal(isProofOpen(toggleProof(current,prior)),false)
assert.equal(isProofOpen(toggleProof(current,next)),false)
console.log('PASS archived-wire-extra-receipts-no-raw-disclosure-or-stale-open')
console.log('NODE',process.version,'CHECKPOINTS=20')
"""
pathlib.Path("consumer.mjs").write_text(node,encoding="utf-8")
subprocess.run(["/usr/local/bin/node","--experimental-strip-types","consumer.mjs"],check=True,timeout=30)
print("RESULT=PASS_SCOPE_R07_ACTUAL_PRODUCER_M05_CANDIDATE_COMPOSITION")
