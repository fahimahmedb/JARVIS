import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash, webcrypto } from 'node:crypto';
import { createConsultationReader } from './m05-consultation-core.ts';
import { receiveConsultation, isProofOpen, toggleProof, summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts';
const pins = {
  'm05-consultation-core.ts':'b98e569f635597d8f5cf5a63660de4f85ee58592',
  'm05-consultation-summary.ts':'3731b4306767f8c4592f65c8c0a6f54d77aedb56',
  'fixture.json':'979100eaf07db4b9183ea510e83e01c0e26cbf1e'
};
for (const [file, pin] of Object.entries(pins)) {
  const b=readFileSync(new URL(file,import.meta.url));
  assert.equal(createHash('sha1').update(`blob ${b.length}\0`).update(b).digest('hex'),pin,file);
}
const fixture=JSON.parse(readFileSync(new URL('fixture.json',import.meta.url),'utf8'));
const unknown='UNKNOWN';
function envelope(document=structuredClone(fixture),scope=['synthetic','closed','dev'],documentSha='e'.repeat(64)) {
  return { scope, environment:'SYNTHETIC_DEV_ONLY', execution:unknown, verified_completion:unknown,
    status:{ source:'PINNED_CLOSED_DEV', scope:[...scope], source_sha256:'a'.repeat(64),
      captured_at:1, observed_at:1, freshness:unknown, fleet_sentinel:'ABSENT_OBSERVED',
      profile_sentinel:'ABSENT_OBSERVED', raw_tasks:[], execution:unknown, stop_barrier:unknown,
      quiescence:unknown, verified_completion:unknown }, document, document_sha256:documentSha };
}
const digest = doc => createHash('sha256').update(JSON.stringify(doc)).digest('hex');
function deferred(){let resolve;const promise=new Promise(r=>{resolve=r});return {promise,resolve};}
function harness(t, crypto=webcrypto) {
  const saved=new Map(), pending=new Map(), calls=[], history=[];
  let now=0, seq=0, state={view:{kind:'unavailable'},openKey:null};
  function replace(k,v){saved.set(k,Object.getOwnPropertyDescriptor(globalThis,k));Object.defineProperty(globalThis,k,{value:v,configurable:true,writable:true});}
  replace('crypto',crypto);replace('performance',{now:()=>now});
  replace('setTimeout',(fn,delay)=>{const id=++seq;pending.set(id,{fn,due:now+delay});return id;});
  replace('clearTimeout',id=>pending.delete(id));
  let published=deferred();
  const reader=createConsultationReader((url,options)=>{
    const response=deferred();calls.push({url,options,response});return response.promise;
  },v=>{
    state=receiveConsultation(state,v);history.push({kind:v.kind,open:isProofOpen(state)});
    if(v.kind!=='loading') {published.resolve();published=deferred();}
  });
  t.after(()=>{
    reader.dispose();
    for(const [k,d] of saved){if(d)Object.defineProperty(globalThis,k,d);else delete globalThis[k];}
    for(const c of calls){assert.equal(c.url,'/api/status');assert.equal(c.options.method,'GET');assert.equal(c.options.credentials,'same-origin');assert.equal(c.options.cache,'no-store');assert.equal(c.options.redirect,'error');}
  });
  return {reader,calls,history,pending,get state(){return state;},
    toggle(expected=state.view){state=toggleProof(state,expected);},
    open(){return isProofOpen(state);},
    async read(body,status=200){const i=calls.length;const done=reader.refresh();assert.equal(state.view.kind,'loading');assert.equal(isProofOpen(state),false);calls[i].response.resolve(new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}}));await done;},
    async auto(body,status=200){assert.equal(pending.size,1);const [id,timer]=[...pending][0];now=timer.due;pending.delete(id);const i=calls.length;const done=published.promise;timer.fn();assert.equal(state.view.kind,'loading');assert.equal(isProofOpen(state),false);calls[i].response.resolve(new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}}));await done;await Promise.resolve();}
  };
}
function assertReady(h,doc=fixture){
  assert.equal(h.state.view.kind,'ready');
  assert.equal(h.state.view.documentFingerprint,digest(doc));
  assert.equal(h.state.view.snapshot.verified_completion,'UNKNOWN');
  assert.equal(h.state.view.snapshot.status.quiescence,'UNKNOWN');
}
function open(h){assert.equal(h.open(),false);h.toggle();assert.equal(h.open(),true);}

test('real digest: same decoded content reopens only after fresh read; changed valid content closes with unchanged announced SHA',async t=>{
  const h=harness(t);await h.read(envelope());assertReady(h);open(h);const old=h.state.view;
  await h.read(envelope());assertReady(h);assert.equal(h.open(),true);
  h.toggle(old);assert.equal(h.open(),true);
  const changed=structuredClone(fixture);changed.searches[1].matches[0].excerpt='ALTER PASS_FIXTURE';
  assert.equal(canDiscloseProjection(changed),true);assert.notEqual(digest(changed),digest(fixture));
  await h.read(envelope(changed));assertReady(h,changed);assert.equal(h.open(),false);
  assert.equal(h.state.view.snapshot.document_sha256,'e'.repeat(64));
  assert.equal(h.state.view.snapshot.document.source_sha256,fixture.source_sha256);
  assert.equal(summarizeProjection(changed).businessVerdict,'UNKNOWN');
});

test('scheduled recheck reopens same content but 401 clears disclosure; recovery is closed',async t=>{
  const h=harness(t);await h.read(envelope());open(h);
  await h.auto(envelope());assertReady(h);assert.equal(h.open(),true);
  await h.auto({ignored:'synthetic'},401);assert.equal(h.state.view.kind,'signed-out');assert.equal(h.open(),false);assert.equal(h.state.openKey,null);
  assert.equal(h.pending.size,0);await h.read(envelope());assertReady(h);assert.equal(h.open(),false);
});

test('same bytes with changed scope or announced document identity cannot inherit previous disclosure',async t=>{
  const h=harness(t);await h.read(envelope());open(h);
  const changedScope=['synthetic','closed','other'];await h.read(envelope(structuredClone(fixture),changedScope));assertReady(h);assert.equal(h.open(),false);
  open(h);await h.read(envelope(structuredClone(fixture),changedScope,'f'.repeat(64)));assertReady(h);assert.equal(h.open(),false);
});

test('unknown document extension keeps summary but disallows disclosure and clears prior preference',async t=>{
  const h=harness(t);await h.read(envelope());open(h);
  const modified=structuredClone(fixture);modified.evaluator_only='SYNTHETIC_SENTINEL';
  await h.read(envelope(modified));assertReady(h,modified);
  assert.deepEqual(summarizeProjection(modified),summarizeProjection(fixture));
  assert.equal(canDiscloseProjection(modified),false);assert.equal(h.open(),false);assert.equal(h.state.openKey,null);
  h.toggle();assert.equal(h.open(),false);await h.read(envelope());assertReady(h);assert.equal(h.open(),false);
});

test('without crypto local manual disclosure is possible but never automatically reopened',async t=>{
  const h=harness(t,null);await h.read(envelope());assert.equal(h.state.view.kind,'ready');assert.equal(h.state.view.documentFingerprint,null);open(h);
  assert.equal(h.state.openKey,'LOCAL_VIEW_ONLY');await h.read(envelope());assert.equal(h.state.view.kind,'ready');assert.equal(h.open(),false);assert.equal(h.state.openKey,null);
});

test('suspend discards preference even with identical later content; old handler cannot reopen',async t=>{
  const h=harness(t);await h.read(envelope());open(h);const stale=h.state.view;
  h.reader.suspend();assert.equal(h.state.view.kind,'unavailable');assert.equal(h.state.openKey,null);assert.equal(h.open(),false);
  await h.read(envelope());assertReady(h);h.toggle(stale);assert.equal(h.open(),false);open(h);
  await h.read({},503);assert.equal(h.state.view.kind,'unavailable');assert.equal(h.state.openKey,null);assert.equal(h.open(),false);
});
