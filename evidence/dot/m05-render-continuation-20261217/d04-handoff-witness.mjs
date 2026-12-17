/**
 * M05 archive-to-view acceptance on exact newer M03/M04/M06 synthetic artifacts.
 * No permission, task finish, native renderer, actual network or multi-doc UI.
 * Pass overlay.patch and one JSON transport with the pinned input file strings:
 * { vector, gate, d04, citation, a, b, c, oldB }.
 */
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import assert from 'node:assert/strict';
const {patch,fixtureRaw}=process.argv.at(-1)==='--source-stdin'
  ? JSON.parse(readFileSync(0,'utf8'))
  : {patch:readFileSync(process.argv[2],'utf8'),fixtureRaw:readFileSync(process.argv[3],'utf8')};
const sha=(raw,algo='sha256')=>createHash(algo).update(raw).digest('hex');
const git=raw=>sha('blob '+Buffer.byteLength(raw)+'\0'+raw,'sha1');
assert.equal(git(patch),'59778c3d3cb49ac29ff8e44cc5d911c836a53ea0');
const pins={};
async function selected(file,n,pin){
  const path='apps/desktop/src/app/shell/'+file;
  const found=patch.split(/^diff --git /m).filter(s=>s.startsWith('a/'+path+' b/'+path+'\n'));
  assert.equal(found.length,1);
  const lines=found[0].split('\n');
  assert.deepEqual(lines.slice(1,6),[
    'new file mode 100644','index '+'0'.repeat(40)+'..'+pin,'--- /dev/null',
    '+++ b/'+path,'@@ -0,0 +1,'+n+' @@'
  ]);
  assert.equal(lines.pop(),'');
  const added=lines.slice(6);
  assert.equal(added.length,n);
  assert.ok(added.every(line=>line.startsWith('+')));
  const src=added.map(line=>line.slice(1)+'\n').join('');
  assert.equal(git(src),pin);
  pins[file]={blob:pin,sha256:sha(src),lines:n};
  return import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(src)).toString('base64'));
}
const PINS={
  "vector": "e805e5053e23449496055b76e8de6807c90b38ff",
  "gate": "c6324ba518b84d5b8e3da373a241eb8b86d5a536",
  "d04": "1510ec293333de369fe6f125620deff7c43b0e66",
  "citation": "a6067e01cdc4959e4afbf6f784b1040941d05fd7",
  "a": "394209d8bda65e9e4e9f60f0c2d0af9da1747eef",
  "b": "3302172287439a10ec41e829547df040cd24f32b",
  "c": "fc197c953d26d234ef43398837847c147dec731c",
  "oldB": "8b44490b4409dae40e108c97d3b7b4174611d2c6"
};
const files=JSON.parse(fixtureRaw);
assert.deepEqual(Object.keys(files).sort(),Object.keys(PINS).sort());
for(const [k,pin] of Object.entries(PINS))assert.equal(git(files[k]),pin,k);
const manifest=JSON.parse(files.vector);
const {envelope,binding_event:binding,request}=manifest;
const {scope}=manifest;
assert.equal(envelope.request_origin,'fixture-only');
assert.match(scope,/synthetic-only/);
const lines=files.d04.split('\n');
const packet=JSON.parse(lines.find(l=>l.startsWith('OUTPUT ')).slice(7));
const cited=JSON.parse(files.citation);
const rawOldB=files.oldB;
const oldB=JSON.parse(rawOldB);
const shaCanonical=value=>sha(JSON.stringify(sort(value)));
function sort(value){
  if(Array.isArray(value))return value.map(sort);
  if(value && typeof value==='object')return Object.fromEntries(
    Object.keys(value).sort().map(k=>[k,sort(value[k])]));
  return value;
}
const anchors=Object.freeze({
  project:envelope.project, task:envelope.task_id, commit:envelope.commit,
  request:envelope.request_digest, envelope:binding.envelope_sha256, fence:binding.fence_sha256,
  version:envelope.objective_version, owner:binding.owner, generation:binding.generation
});
assert.equal(shaCanonical(envelope),anchors.envelope);
assert.equal(shaCanonical(request),anchors.request);
assert.equal(git(JSON.stringify(sort(envelope.sources))),envelope.manifest_blob);
assert.equal(shaCanonical({project:anchors.project,id:anchors.task,owner:anchors.owner,
  generation:anchors.generation,envelope_sha256:anchors.envelope}),anchors.fence);
assert.deepEqual(request.manifest,envelope.sources);
assert.ok(lines.includes('PASS EMPTY_PLAN_PAGES_ONLY_DISTINCT_FROM_ZERO_RESULT'));
assert.ok(lines.includes('PASS NOMINAL_PINNED_1_LEASE_3_PATHS_5_PAGES_3_PROJECTIONS_0_RECEIPTS'));
assert.match(files.gate,/DOCUMENT_BUNDLE_CITATION_REQUIRED/);
assert.match(files.gate,/DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN/);
assert.equal(packet.citation,'SEPARATE_REVIEW_REQUIRED');

// Matches immutable test artifacts only. Never an authorization or live admission.
function pair(p,c){
  const k=[p.project,p.task_id,p.commit,p.request_digest,p.envelope_sha256,p.fence_sha256,p.objective_version];
  const v=[c.project,c.task_id,c.subject_commit,c.request_digest,c.envelope_sha256,c.fence_sha256,c.objective_version];
  try{
    assert.deepEqual(k,[anchors.project,anchors.task,anchors.commit,anchors.request,anchors.envelope,anchors.fence,anchors.version]);
    assert.deepEqual(v,k);
    assert.deepEqual([c.owner,c.generation],[anchors.owner,anchors.generation]);
    assert.deepEqual([p.clearance_granted,p.task_finish,c.authority_granted,c.task_finish,c.claim,c.live_fence],
      [false,'NOT_EXECUTED',false,'NOT_EXECUTED','UNKNOWN','NOT_OBSERVED']);
    assert.equal(p.effects,'READ_ONLY_FIXTURE');
    assert.equal(c.schema,'D04-M06-SYNTHETIC-EVIDENCE/1');
    assert.deepEqual(p.sources.map(x=>x.path),envelope.sources.map(x=>x.path));
    assert.deepEqual(c.paths.map(x=>x.path),envelope.sources.map(x=>x.path));
    return true;
  }catch{return false;}
}
assert.equal(pair(packet,cited),true);
function verifyOne(i,raw){
  try{
    const b=envelope.sources[i],x=packet.sources[i],c=cited.paths[i],z=JSON.parse(raw);
    assert.deepEqual([b.path,b.blob_oid,b.sha256],[x.path,x.blob,x.text_sha256]);
    assert.deepEqual([c.path,c.blob,c.source_sha256],[x.path,x.blob,x.text_sha256]);
    assert.deepEqual([z.path,z.source_blob,z.source_sha256,z.commit],[x.path,x.blob,x.text_sha256,anchors.commit]);
    assert.deepEqual(z.searches.map(s=>s.query),b.queries);
    assert.deepEqual(c.ordered_queries,b.queries);
    assert.equal(x.request_sha256,c.path_request_sha256);
    assert.equal(sha(raw),x.wire_sha256);assert.equal(x.wire_sha256,c.raw_wire_sha256);
    assert.equal(shaCanonical(z),c.wire_sha256);assert.equal(x.canonical_sha256,c.wire_sha256);
    assert.equal(packet.wires[b.path],raw);
    assert.match(c.citation_sha256,/^[a-f0-9]{64}$/);
    return z;
  }catch{return null;}
}

const docs=['a','b','c'].map((k,i)=>verifyOne(i,files[k]));
assert.ok(docs.every(Boolean));
assert.equal(docs[0].source_blob,docs[1].source_blob);
assert.equal(docs[0].source_sha256,docs[1].source_sha256);
assert.notEqual(cited.paths[0].citation_sha256,cited.paths[1].citation_sha256);
assert.equal(oldB.path,docs[1].path);
assert.equal(oldB.source_blob,docs[1].source_blob);
assert.equal(oldB.source_sha256,docs[1].source_sha256);
assert.deepEqual(oldB.searches,docs[1].searches);
assert.notEqual(oldB.commit,docs[1].commit);
assert.equal(verifyOne(1,rawOldB),null);
assert.equal(verifyOne(1,files.a),null);
assert.equal(pair(packet,{...cited,live_fence:'CONFIRMED'}),false);
assert.equal(pair(packet,{...cited,task_finish:'FINISHED'}),false);
assert.equal(pair(packet,{...cited,objective_version:cited.objective_version+1}),false);
assert.equal(pair(packet,{...cited,paths:[cited.paths[0],cited.paths[2]]}),false);
assert.equal(pair(packet,{...cited,paths:[cited.paths[1],cited.paths[0],cited.paths[2]]}),false);

const uiScope=[anchors.project,request.task,'evidence-only'];
const stage={source:'PINNED_CLOSED_DEV',scope:uiScope,captured_at:120,observed_at:121,
  // This is a digest of fixture evidence, not an actual status endpoint receipt.
  source_sha256:sha(files.gate),freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',
  profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[[anchors.task,'BLOCK',1,null,121]],
  execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'};
const snap=(doc,raw)=>({scope:uiScope,status:stage,document:doc,document_sha256:sha(raw),
  environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN'});
const {parseConsultation}=await selected('m05-consultation-core.ts',165,'b98e569f635597d8f5cf5a63660de4f85ee58592');
const {summarizeProjection,canDiscloseProjection,receiveConsultation,toggleProof,isProofOpen}=
  await selected('m05-consultation-summary.ts',334,'920e255b6fe025a6c6880050775bdf6d9957e330');

function view(doc,raw){
  const checked=parseConsultation(snap(doc,raw));
  assert.ok(checked);
  assert.deepEqual([checked.execution,checked.verified_completion,checked.status.verified_completion],
    Array(3).fill('UNKNOWN'));
  assert.equal(checked.status.raw_tasks[0][1],'BLOCK');
  return {kind:'ready',snapshot:checked,documentFingerprint:sha(JSON.stringify(doc))};
}
const oldBView=view(oldB,rawOldB);
assert.equal(summarizeProjection(oldB).kind,'reported'); // deliberately valid shape, wrong delivery
let presented=toggleProof({view:oldBView,openKey:null},oldBView);
assert.equal(isProofOpen(presented),true);
const currentBView=view(docs[1],files.b);
presented=receiveConsultation(presented,{kind:'loading'});
presented=receiveConsultation(presented,currentBView);
assert.equal(isProofOpen(presented),false);
assert.equal(toggleProof(presented,oldBView),presented);
const consumed=docs.map((d,i)=>{
  const raw=files[['a','b','c'][i]],shown=summarizeProjection(d);
  assert.equal(shown.kind,'reported');
  assert.equal(canDiscloseProjection(d),true);
  assert.deepEqual(shown.searches.map(x=>x.matchingLines),[1,0]);
  assert.deepEqual([shown.modelReceipt,shown.ownerReading,shown.businessVerdict],Array(3).fill('UNKNOWN'));
  const v=view(d,raw);return {path:shown.path,status:v.snapshot.status.raw_tasks[0][1],
    reportedMatches:shown.searches.map(q=>q.matchingLines),completion:v.snapshot.verified_completion};
});
assert.equal(parseConsultation(snap(docs,JSON.stringify(docs))),null);
assert.equal(parseConsultation(snap(packet,JSON.stringify(packet))),null);
const extra={...docs[1],proof_bundle:cited};
assert.equal(summarizeProjection(extra).kind,'reported');
assert.equal(canDiscloseProjection(extra),false); // schema is one raw document, never the M06 bundle
const noSearch={...docs[2],searches:[]};
assert.equal(summarizeProjection(noSearch).kind,'unknown');
assert.equal(canDiscloseProjection(noSearch),false);

console.log(JSON.stringify({fixture:'M05-D04-archived-handoff',node:process.version,sourcePins:PINS,
  modules:pins,subject:anchors.commit,m03Gate:'BLOCK cannot be promoted in this witness',
  observedEvidenceOnly:consumed,legacyBHasSamePathAndBlob:true,legacyBUiShapeAccepts:true,
  legacyBDeliveryRefused:true,legacyDetailClosed:true,
  wholeBundleNotAView:true,embeddedCitationRawDetailBlocked:true,
  notRequestedIsNotExplicitZero:true,negativeArchivedBinding:5,sameBlobWrongPathRefused:true,
  nativeRead:false,network:false,taskFinish:false,effortOrAuthorizationInferred:false},null,2));
