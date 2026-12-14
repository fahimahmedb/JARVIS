import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {createConsultationReader} from './m05-consultation-core.ts'
import {receiveConsultation, toggleProof, isProofOpen} from './m05-consultation-summary.ts'
const exact=JSON.parse(readFileSync(new URL('./fixture.json',import.meta.url),'utf8'))
const U='UNKNOWN'
const body={scope:['owned','p1','t1'],environment:'SYNTHETIC_DEV_ONLY',execution:U,verified_completion:U,document:exact,document_sha256:'f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61',status:{source:'PINNED_CLOSED_DEV',scope:['owned','p1','t1'],source_sha256:'a'.repeat(64),captured_at:1760000000,observed_at:1760000001,freshness:U,fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:U,stop_barrier:U,quiescence:U,verified_completion:U}}
const reply=(status=200,b=body)=>({status,json:async()=>structuredClone(b)})
const changed=f=>{const b=structuredClone(body);f(b);return reply(200,b)}
const deferred=()=>{let resolve,reject;const promise=new Promise((r,j)=>{resolve=r;reject=j});return {promise,resolve,reject}}
const digest=(algorithm,bytes)=>{assert.equal(algorithm,'SHA-256');return Uint8Array.from(createHash('sha256').update(bytes).digest()).buffer}
const flush=async()=>{for(let i=0;i<24;i++)await Promise.resolve()}
function harness(t,operations,inputs){
 t.mock.timers.enable({apis:['setTimeout']})
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto'),calls=[],hashes=[],views=[]
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest(algorithm,bytes){hashes.push(bytes.length);assert.ok(operations.length,'unexpected digest');return operations.shift()(algorithm,bytes)}}}})
 t.after(()=>Object.defineProperty(globalThis,'crypto',descriptor))
 let state={view:{kind:'unavailable'},openKey:null}
 const reader=createConsultationReader(async (url,options)=>{calls.push({url,options});assert.equal(url,'/api/status');assert.equal(options.method,'GET');assert.equal(options.cache,'no-store');assert.ok(inputs.length,'unexpected GET');return inputs.shift()},view=>{views.push(view.kind);state=receiveConsultation(state,view)})
 t.after(()=>reader.dispose())
 return {reader,calls,hashes,views,state:()=>state,toggle:()=>{state=toggleProof(state,state.view)},open:()=>isProofOpen(state),tick:async n=>{t.mock.timers.tick(n);await flush()}}
}
test('optional digest that never settles does not prevent ready consultation after bounded wait',async t=>{
 const p=deferred(),h=harness(t,[()=>p.promise],[reply()]);const pending=h.reader.refresh();await flush();assert.equal(h.hashes.length,1);assert.equal(h.state().view.kind,'loading');await h.tick(249);assert.equal(h.state().view.kind,'loading');await h.tick(1);assert.equal(h.state().view.kind,'ready');await pending;assert.equal(h.state().view.documentFingerprint,null);h.toggle();assert.equal(h.open(),true);p.resolve(new Uint8Array(32).buffer);await flush();assert.equal(h.state().view.documentFingerprint,null);assert.equal(h.views.filter(x=>x==='ready').length,1);assert.equal(h.calls.length,1)
})
test('periodic recheck after fallback is one GET, new proof starts closed and 503 stops cadence',async t=>{
 const p=deferred(),h=harness(t,[()=>p.promise,digest],[reply(),reply(),reply(503)]);const initial=h.reader.refresh();await flush();await h.tick(250);await initial;h.toggle();assert.equal(h.open(),true);await h.tick(7999);assert.equal(h.calls.length,1);await h.tick(1);assert.equal(h.calls.length,2);assert.equal(h.state().view.kind,'ready');assert.equal(h.open(),false);assert.equal(h.state().view.documentFingerprint,body.document_sha256);await h.tick(8000);assert.equal(h.calls.length,3);assert.equal(h.state().view.kind,'unavailable');await h.tick(16000);assert.equal(h.calls.length,3);p.resolve(new Uint8Array(32).buffer);await flush();assert.equal(h.state().view.kind,'unavailable')
})
test('suspend aborts optional wait without publishing received but late result',async t=>{
 const p=deferred(),h=harness(t,[()=>p.promise],[reply()]);const pending=h.reader.refresh();await flush();assert.equal(h.hashes.length,1);h.reader.suspend();await pending;assert.equal(h.state().view.kind,'unavailable');assert.equal(h.state().openKey,null);p.resolve(new Uint8Array(32).buffer);await flush();await h.tick(16000);assert.equal(h.calls.length,1);assert.deepEqual(h.views,['loading','unavailable'])
})
test('new 401 while previous digest pending wins and old result cannot reappear',async t=>{
 const p=deferred(),h=harness(t,[()=>p.promise],[reply(),reply(401)]);const first=h.reader.refresh();await flush();await h.reader.refresh();await first;assert.equal(h.state().view.kind,'signed-out');p.resolve(new Uint8Array(32).buffer);await flush();await h.tick(16000);assert.equal(h.calls.length,2);assert.equal(h.state().view.kind,'signed-out')
})
test('rejected or oversize digest degrades only the open preference',async t=>{
 const h=harness(t,[()=>Promise.reject(Error('crypto rejected'))],[reply(),changed(b=>b.document.searches[0].matches[0].excerpt='x'.repeat(1048577))]);await h.reader.refresh();assert.equal(h.state().view.kind,'ready');assert.equal(h.state().view.documentFingerprint,null);h.toggle();assert.equal(h.open(),true);await h.reader.refresh();assert.equal(h.hashes.length,1);assert.equal(h.state().view.kind,'ready');assert.equal(h.state().view.documentFingerprint,null);assert.equal(h.open(),false);h.toggle();assert.equal(h.open(),true)
})
test('dispose during digest aborts optional wait and prevents scheduled reads',async t=>{
 const p=deferred(),h=harness(t,[()=>p.promise],[reply()]);const first=h.reader.refresh();await flush();h.reader.dispose();await first;p.resolve(new Uint8Array(32).buffer);await flush();await h.tick(16000);assert.deepEqual(h.views,['loading']);assert.equal(h.calls.length,1)
})
test('pending HTTP still expires at existing eight-second bound, no fingerprint attempted',async t=>{
 const p=deferred(),h=harness(t,[],[p.promise]);const first=h.reader.refresh();await flush();await h.tick(7999);assert.equal(h.state().view.kind,'loading');await h.tick(1);assert.equal(h.state().view.kind,'unavailable');assert.equal(h.calls[0].options.signal.aborted,true);p.resolve(reply());await first;assert.equal(h.hashes.length,0);await h.tick(16000);assert.equal(h.calls.length,1)
})
