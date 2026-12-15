import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {parseConsultation,createConsultationReader} from './m05-consultation-core.ts';
import {summarizeProjection,canDiscloseProjection,receiveConsultation,toggleProof,isProofOpen} from './m05-consultation-presentation.ts';
const sha = x => createHash('sha256').update(x).digest('hex');
const blob = x => createHash('sha1').update(`blob ${x.length}\0`).update(x).digest('hex');
const source = name => readFileSync(new URL(name,import.meta.url));
const pins = {'m05-consultation-core.ts':'b98e569f635597d8f5cf5a63660de4f85ee58592','m05-consultation-presentation.ts':'ac71fdb6545df6647233258a8d4a83c2afa3d488','bundle.json':'ff4d7ca31a8ab9d8eeaae08954d52b0942061149'};
function pinCheck(){for(const [name,want] of Object.entries(pins))assert.equal(blob(source(name)),want,name);}
pinCheck();
const original = JSON.parse(source('bundle.json'));
assert.equal(original.get_count,31);assert.equal(original.native_pages,4);
const doc=original.nominal,receipt=original.receipt;
assert.equal(receipt.authority_granted,false);assert.equal(receipt.claim_status,'UNKNOWN');
assert.equal(receipt.commit,doc.commit);assert.equal(receipt.blob,doc.source_blob);assert.equal(receipt.text_sha256,doc.source_sha256);assert.equal(receipt.verified_batch_query_count,4);
const scope=['r07-archive-fixture','m05-dev','synthetic-p'];
const envelope = (document,extra={}) => ({scope,status:{source:'PINNED_CLOSED_DEV',scope,source_sha256:sha('synthetic status fixture'),captured_at:100,observed_at:101,freshness:'UNKNOWN',fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'},document,document_sha256:sha(JSON.stringify(doc)),environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN',...extra});
const expectedSearches=[{query:'X',matchingLines:1,shown:1,omitted:0,truncated:0},{query:'Z',matchingLines:1,shown:1,omitted:0,truncated:0},{query:'é',matchingLines:1,shown:1,omitted:0,truncated:0},{query:'absent',matchingLines:0,shown:0,omitted:0,truncated:0}];
function reported(input){const s=summarizeProjection(input);assert.equal(s.kind,'reported');for(const k of ['modelReceipt','ownerReading','businessVerdict'])assert.equal(s[k],'UNKNOWN');assert.equal(s.controllerCoverage,'COMPLETE_VERIFIED');assert.equal(s.modelCoverage,'EXCERPTS_ONLY');return s;}
let total=0;
function pass(name,observed){total++;console.log(JSON.stringify({name,...observed}));}
const nominal=reported(doc);assert.deepEqual(nominal.searches,expectedSearches);assert.equal(nominal.sourceBytes,49266);assert.equal(nominal.segmentCount,4);assert.equal(canDiscloseProjection(doc),true);
assert.ok(parseConsultation(envelope(doc)));pass('archive_nominal',{queries:4,sourceBytes:49266,segments:4,disclosure:true,modelReceipt:nominal.modelReceipt,ownerReading:nominal.ownerReading,businessVerdict:nominal.businessVerdict});
for(const [label,input] of [['receipt_as_projection',receipt],['bundle_as_projection',original]]){assert.equal(parseConsultation(envelope(input)),null);assert.deepEqual(summarizeProjection(input),{kind:'unknown'});assert.equal(canDiscloseProjection(input),false);pass(label,{parse:false,disclosure:false});}
const augmented={...doc,receipt,authority_granted:true};
assert.ok(parseConsultation(envelope(augmented)));reported(augmented);assert.equal(canDiscloseProjection(augmented),false);pass('foreign_receipt_and_forged_authority_extension',{parse:true,reported:true,disclosure:false,authorityNotPromoted:true});
const impossible=structuredClone(doc);impossible.searches[0].matches[0].pages=[1,2];
assert.ok(parseConsultation(envelope(impossible)));assert.deepEqual(summarizeProjection(impossible),{kind:'unknown'});assert.equal(canDiscloseProjection(impossible),false);pass('archived_shared_cut_contradiction_at_consumer',{parse:true,reported:false,disclosure:false});
const fakeHash={...doc,source_sha256:'a'.repeat(64)};
assert.notEqual(fakeHash.source_sha256,receipt.text_sha256);assert.ok(parseConsultation(envelope(fakeHash)));reported(fakeHash);assert.equal(canDiscloseProjection(fakeHash),true);pass('well_shaped_but_unverified_hash',{reported:true,disclosure:true,authenticity:'NOT_ESTABLISHED',modelReceipt:'UNKNOWN',ownerReading:'UNKNOWN',businessVerdict:'UNKNOWN'});
let state={view:{kind:'loading'},openKey:null},responses=[],requests=[],trace=[];
const reader=createConsultationReader(async (path,opts)=>{assert.equal(path,'/api/status');assert.equal(opts.method,'GET');assert.equal(opts.cache,'no-store');assert.equal(opts.redirect,'error');assert.equal(opts.credentials,'same-origin');assert.ok(opts.signal instanceof AbortSignal);requests.push(opts);assert.ok(responses.length,'unexpected fetch');const x=responses.shift();return typeof x==='function'?x():x;},next=>{state=receiveConsultation(state,next);trace.push([next.kind,isProofOpen(state)]);});
const json = d => new Response(JSON.stringify(envelope(d)),{status:200,headers:{'Content-Type':'application/json'}});
async function read(d){responses.push(json(d));await reader.refresh();assert.equal(state.view.kind,'ready');return state.view;}
try{
 const one=await read(doc);assert.equal(one.documentFingerprint,sha(JSON.stringify(doc)));assert.equal(isProofOpen(state),false);state=toggleProof(state,one);assert.equal(isProofOpen(state),true);
 const two=await read(doc);assert.equal(two.documentFingerprint,one.documentFingerprint);assert.equal(isProofOpen(state),true);assert.equal(toggleProof(state,one),state);pass('exact_projection_refresh',{fingerprint:two.documentFingerprint,reopenSame:true,staleHandlerNoop:true});
 const three=await read(fakeHash);assert.equal(three.snapshot.document_sha256,two.snapshot.document_sha256);assert.notEqual(three.documentFingerprint,two.documentFingerprint);assert.equal(isProofOpen(state),false);reported(three.snapshot.document);pass('changed_content_same_envelope_digest',{sameAdvertisedDigest:true,fingerprintChanged:true,reopen:false,authenticity:'NOT_ESTABLISHED'});
 const four=await read(doc);state=toggleProof(state,four);assert.equal(isProofOpen(state),true);const five=await read(augmented);assert.equal(isProofOpen(state),false);assert.equal(toggleProof(state,five),state);pass('foreign_receipt_cannot_open_raw_detail',{reopen:false,toggleNoop:true});
 const six=await read(doc);state=toggleProof(state,six);assert.equal(isProofOpen(state),true);responses.push(new Response('denied',{status:401}));await reader.refresh();assert.equal(state.view.kind,'signed-out');assert.equal(state.openKey,null);assert.equal(isProofOpen(state),false);assert.equal(toggleProof(state,six),state);assert.equal(requests.at(-1).signal.aborted,true);pass('401_after_real_archived_projection',{signedOut:true,openKey:null,aborted:true,staleHandlerNoop:true});
 assert.equal(responses.length,0);assert.equal(requests.length,7);assert.equal(trace.filter(([k])=>k==='ready').length,6);
 console.log(JSON.stringify({trace,requests:requests.length}));
} finally {reader.dispose();}
pinCheck();assert.equal(total,10);console.log(JSON.stringify({terminal:'PASS_SCOPE_R07_ARCHIVED_DOCUMENT_TO_M05_DEV_ONLY',methods:total,pins:'3/3 pre/post',node:process.version,pid:process.pid,network:'fake fetch only',bundle: pins['bundle.json']}));
