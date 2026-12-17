/**
 * D04-v1. Offline M05 evidence only; not a new viewer or authorization layer.
 * Pass pinned PR94 checkout and producer output, or --source-stdin for JSON
 * {sources: {filename:[blob_sha1, exact_utf8_source]}, batch:producer_output}.
 */
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
const PINS={
  "m05-consultation-summary.ts": "3731b4306767f8c4592f65c8c0a6f54d77aedb56",
  "m05-consultation-core.ts": "3199bb1029367c2a2d446aaf3c827e304f358c06"
};
const DIR='evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/';
function obtainData(){
  if(process.argv.at(-1)==='--source-stdin')return JSON.parse(readFileSync(0,'utf8'));
  if(process.argv.length!==4)throw new Error('consumer.mjs <pr94-checkout> <producer-output.json>');
  return {
    sources:Object.fromEntries(Object.entries(PINS).map(([name,pin])=>[
      name,[pin,readFileSync(join(process.argv[2],DIR,name),'utf8')]])),
    batch:JSON.parse(readFileSync(process.argv[3],'utf8'))
  };
}
const DATA=obtainData();
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
const {sources, batch}=DATA;
const hash=(raw,algo='sha256')=>createHash(algo).update(raw).digest('hex');
const git=raw=>hash(Buffer.concat([Buffer.from('blob '+Buffer.byteLength(raw)+'\0'),Buffer.from(raw)]),'sha1');
async function loadTS(name){
  const [pin,raw]=sources[name];
  assert.equal(git(raw),pin);assert.equal(pin,PINS[name]);
  const compiled=stripTypeScriptTypes(raw);
  return import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'));
}
const {summarizeProjection,canDiscloseProjection,receiveConsultation,toggleProof,isProofOpen}=await loadTS('m05-consultation-summary.ts');
const {parseConsultation,createConsultationReader}=await loadTS('m05-consultation-core.ts');
const scope=['fixture-m04','objectif-lecture','D04-v1'];
const fixture={
  "project": "fixture-m04",
  "commit": "1111111111111111111111111111111111111111",
  "paths": [
    "docs/a.txt",
    "evidence/b.txt",
    "brief.txt"
  ],
  "queries": [
    [
      "alpha",
      "ABSENT_A"
    ],
    [
      "alpha",
      "ABSENT_B"
    ],
    [
      "gamma",
      "ABSENT_C"
    ]
  ]
};
assert.deepEqual(batch.fixture,fixture);
assert.deepEqual(batch.sha256,[
  "5c6fad84e11384dc839cede8ce67d651ff856a22ac376e2bab2e2f5777b34185",
  "bbb367d676dc2c42d0d19d0cb87b9b066cbd457db5185b7a7f75cf6a6e17c01d",
  "3de7f711bf3e91aa0dfe69cf7a2ca6e4d1d9bd280918af23287b337410c6256e"
]);
assert.deepEqual(batch.sizes,[792,796,788]);
assert.equal(batch.wires.length,3);
assert.equal(batch.variations.length,2);
assert.deepEqual(batch.m04_negative,Array(2).fill("DOCUMENT_PROJECTION_INVALID"));
assert.equal(batch.binder_rejections,2);
assert.equal(batch.stop,"REFUSED_NO_ADDITIONAL_READ");
assert.equal(batch.cleanup,true);
assert.equal(batch.reads,8);assert.equal(batch.pages,5);
const {paths,commit,queries}=fixture;
assert.deepEqual(batch.variations[0],{...JSON.parse(batch.wires[0]),path:paths[1]});
const inverse=JSON.parse(batch.wires[1]);inverse.searches.reverse();
assert.deepEqual(batch.variations[1],inverse);
const expected=paths.map((path,i)=>{
  const raw=i<2?'alpha shared proof\n'+'x'.repeat(16981):'gamma unique proof\n'+'y'.repeat(61);
  return {path,commit,project:scope[0],source_blob:git(raw),source_sha256:hash(raw),size:Buffer.byteLength(raw),q:queries[i]};
});
// Synthetic oracle, external to the PR94 parser; not a production authority.
const bind=(row,req,scope0)=>scope0===req.project &&
  row.path===req.path && row.commit===req.commit && row.source_blob===req.source_blob &&
  row.source_sha256===req.source_sha256 && row.source_bytes===req.size &&
  Array.isArray(row.searches)&&row.searches.length===req.q.length&&row.searches.every((q,i)=>q.query===req.q[i])&&
  canDiscloseProjection(row);
const status={source:'PINNED_CLOSED_DEV',scope,source_sha256:hash('fixture status, synthetic'),captured_at:1,observed_at:2,
  freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],
  execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'};
const envelope=(wire,scope1=scope)=>'{"document":'+wire+','+JSON.stringify({scope:scope1,status,
  document_sha256:hash(wire),environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN'}).slice(1);
const result={node:process.version,pins:Object.fromEntries(Object.entries(sources).map(([k,v])=>[k,v[0]])),nominal:[],negatives:[],checks:[]};
let view={view:{kind:'unavailable'},openKey:null};
let reply,requests=0;
const events=[];
const reader=createConsultationReader(async (uri,opts)=>{
  assert.deepEqual([uri,opts.method,opts.credentials,opts.cache,opts.redirect],['/api/status','GET','same-origin','no-store','error']);
  requests++;
  assert.equal(opts.signal.aborted,false);
  const actual=reply;
  return {status:actual.status,json:async()=>JSON.parse(actual.body)};
},next=>{view=receiveConsultation(view,next);events.push(next.kind);});
try {
  let prev=null;
  for (const [i,wire] of batch.wires.entries()){
    assert.equal(hash(wire),batch.sha256[i]);assert.equal(Buffer.byteLength(wire),batch.sizes[i]);
    const d=JSON.parse(wire),req=expected[i],s=summarizeProjection(d);
    assert.equal(s.kind,'reported');assert.equal(s.path,req.path);
    assert.deepEqual([s.modelReceipt,s.businessVerdict,s.ownerReading],Array(3).fill('UNKNOWN'));
    assert.equal(s.modelCoverage,'EXCERPTS_ONLY');assert.equal(s.controllerCoverage,'COMPLETE_VERIFIED');
    assert.deepEqual(s.searches.map(q=>[q.query,q.matchingLines,q.shown,q.omitted,q.truncated]),
      [[req.q[0],1,1,0,0],[req.q[1],0,0,0,0]]);
    assert.equal(canDiscloseProjection(d),true);assert.equal(bind(d,req,scope[0]),true);
    assert.equal(bind(d,req,'other-project'),false);
    reply={status:200,body:envelope(wire)};
    await reader.refresh();assert.equal(view.view.kind,'ready');
    assert.deepEqual(view.view.snapshot.document,d);
    assert.equal(view.view.documentFingerprint,hash(wire));
    assert.equal(view.view.snapshot.document_sha256,batch.sha256[i]);
    assert.equal(view.view.snapshot.execution,'UNKNOWN');
    assert.equal(view.view.snapshot.verified_completion,'UNKNOWN');
    assert.equal(isProofOpen(view),false);
    if(prev)assert.equal(toggleProof(view,prev),view);
    view=toggleProof(view,view.view);assert.equal(isProofOpen(view),true);
    result.nominal.push([req.path,hash(wire),s.searches.map(q=>q.query),view.view.documentFingerprint===hash(wire)]);
    prev=view.view;
  }
  for(const [i,d] of batch.variations.entries()){
    const parsed=parseConsultation(JSON.parse(envelope(JSON.stringify(d))));
    assert.ok(parsed);
    assert.equal(summarizeProjection(d).kind,'reported');assert.equal(canDiscloseProjection(d),true);
    assert.equal(bind(d,expected[1],scope[0]),false);
    result.negatives.push([i===0?'A_on_B':'B_reordered',d.searches.map(q=>q.query),'shape_accepted','request_bound_refused']);
  }
  const doc=JSON.parse(batch.wires[1]);
  // Request identity by itself is not evidence of the count. The original verified
  // source is available on the producer side only, never passed to the viewer.
  const zero=structuredClone(doc);
  Object.assign(zero.searches[0],{matching_lines:0,shown:0,omitted:0,matches:[]});
  assert.deepEqual(batch.false_zero,zero);
  assert.equal(summarizeProjection(zero).kind,'reported');
  assert.equal(bind(zero,expected[1],scope[0]),true);
  assert.deepEqual(batch.page_comparison,{nominal:3,false_zero:'RESULT_VS_PAGES'});
  result.negatives.push(['false_zero','shape_and_request_match','producer_page_comparison_refused']);
  const ext={...doc,unknown_field:'SYNTHETIC_ONLY'};
  assert.equal(canDiscloseProjection(ext),false);
  assert.equal(summarizeProjection(ext).kind,'reported');
  reply={status:200,body:envelope(JSON.stringify(ext))};
  await reader.refresh();assert.equal(view.view.kind,'ready');assert.equal(isProofOpen(view),false);
  assert.equal(isProofOpen(toggleProof(view,view.view)),false);
  result.checks.push('extension_raw_detail_refused');
  const malformed=structuredClone(doc);malformed.searches[0].matches[0].end_byte--;
  assert.equal(summarizeProjection(malformed).kind,'unknown');
  assert.equal(canDiscloseProjection(malformed),false);result.checks.push('inconsistent_geometry_raw_detail_refused');
  reply={status:200,body:envelope(batch.wires[0],['other',scope[1],scope[2]])};
  await reader.refresh();assert.equal(view.view.kind,'unavailable');
  assert.equal(isProofOpen(view),false);result.checks.push('status_scope_mismatch_unavailable');
  reply={status:200,body:envelope(batch.wires[0])};await reader.refresh();
  view=toggleProof(view,view.view);assert.equal(isProofOpen(view),true);
  reply={status:401,body:null};await reader.refresh();
  assert.equal(view.view.kind,'signed-out');assert.equal(isProofOpen(view),false);assert.equal(view.openKey,null);
  result.checks.push('response_401_clears_detail');
  reply={status:200,body:envelope('{"error":"DOCUMENT_READ_REFUSED"}')};await reader.refresh();
  assert.equal(view.view.kind,'unavailable');assert.equal(isProofOpen(view),false);
  result.checks.push('document_refused_unavailable');
  assert.equal(requests,8);assert.ok(events.every((e,i)=>i%2===1||e==='loading'));
  result.fakeRequests=requests;result.events=events;
}finally{reader.dispose();}
console.log(JSON.stringify(result,null,2));
