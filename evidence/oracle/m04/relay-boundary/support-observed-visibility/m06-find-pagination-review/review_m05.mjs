import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {test} from 'node:test';
import {summarizeProjection,canDiscloseProjection,receiveConsultation,toggleProof,isProofOpen} from './m05-consultation-summary.ts';
assert.equal(execFileSync('git',['hash-object','m05-consultation-summary.ts'],{encoding:'utf8'}).trim(),'67139ab9e999539966e4adc85fac31269c013f4f');
const d=JSON.parse(readFileSync('m05-corpus.json','utf8'));
function view(doc,fingerprint='a'.repeat(64)){return {kind:'ready',snapshot:{scope:['synthetic','p','t'],document_sha256:'b'.repeat(64),document:doc},documentFingerprint:fingerprint}}
function opened(v){return toggleProof({view:v,openKey:null},v)}
test('PR45 actual producer plus M05 exact helper',()=>{
 const s=summarizeProjection(d); assert.equal(s.kind,'reported'); assert.equal(s.segmentCount,3);
 assert.deepEqual(s.searches.map(x=>[x.matchingLines,x.shown,x.omitted]),[[5,3,2],[0,0,0]]);
 for(const field of ['modelReceipt','ownerReading','businessVerdict'])assert.equal(s[field],'UNKNOWN');
 assert.equal(canDiscloseProjection(d),true); assert.equal(isProofOpen(opened(view(d))),true);
});
test('overlapping byte intervals refused with valid lengths',()=>{
 const b=structuredClone(d),h=b.searches[0].matches; const n=h[1].end_byte-h[1].start_byte;
 h[1].start_byte=h[0].end_byte-1;h[1].end_byte=h[1].start_byte+n;
 assert.equal(summarizeProjection(b).kind,'unknown');assert.equal(canDiscloseProjection(b),false);
});
test('unknown nested extension cannot disclose and recovery remains closed',()=>{
 const b=structuredClone(d);b.searches[0].matches[1].private_marker='synthetic';
 assert.equal(summarizeProjection(b).kind,'reported');assert.equal(canDiscloseProjection(b),false);
 let state=opened(view(d));state=receiveConsultation(state,view(b));assert.equal(isProofOpen(state),false);
 state=receiveConsultation(state,view(d));assert.equal(isProofOpen(state),false);
});
test('same-length coordinate forgery illustrates presentation-only limit',()=>{
 const b=structuredClone(d),m=b.searches[0].matches[2];m.start_byte--;m.end_byte--;
 assert.equal(summarizeProjection(b).kind,'reported');assert.equal(canDiscloseProjection(b),true);
 let state=opened(view(d));state=receiveConsultation(state,view(b,'c'.repeat(64)));assert.equal(isProofOpen(state),false);
 assert.equal(summarizeProjection(b).businessVerdict,'UNKNOWN');
 console.log('LIMIT coherent false offset cannot be authenticated in summary; changed fingerprint closes detail');
});
