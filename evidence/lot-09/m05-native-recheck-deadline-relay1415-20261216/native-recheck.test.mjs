import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { createConsultationReader } from './native.ts';

const source = readFileSync(new URL('./native.ts', import.meta.url));
assert.equal(createHash('sha1').update(`blob ${source.length}\0`).update(source).digest('hex'),
  'b98e569f635597d8f5cf5a63660de4f85ee58592');

function fixture(tag) {
  const scope = ['synthetic','closed','dev'];
  const unknown = 'UNKNOWN';
  return { scope, environment:'SYNTHETIC_DEV_ONLY', execution:unknown, verified_completion:unknown,
    status:{ source:'PINNED_CLOSED_DEV', scope:[...scope], source_sha256:'a'.repeat(64),
      captured_at:1, observed_at:1, freshness:unknown, fleet_sentinel:'ABSENT_OBSERVED',
      profile_sentinel:'ABSENT_OBSERVED', raw_tasks:[], execution:unknown, stop_barrier:unknown,
      quiescence:unknown, verified_completion:unknown },
    document:{ controller_coverage:'COMPLETE_VERIFIED', model_coverage:'EXCERPTS_ONLY',
      source_sha256:'b'.repeat(64), path:'synthetic.txt', source_blob:'c'.repeat(40),
      commit:'d'.repeat(40), searches:[], tag }, document_sha256:'e'.repeat(64) };
}
function deferred() { let resolve; const promise = new Promise(r=>{resolve=r}); return {promise,resolve}; }
async function flush() { for (let i=0;i<16;i++) await Promise.resolve(); }

function harness(t, crypto) {
  const saved = new Map();
  function replace(k,v) {
    saved.set(k,Object.getOwnPropertyDescriptor(globalThis,k));
    Object.defineProperty(globalThis,k,{value:v,configurable:true,writable:true});
  }
  let now=0, seq=0;
  const pending=new Map(), calls=[], views=[];
  replace('performance',{now:()=>now});
  replace('crypto',crypto);
  replace('setTimeout',(fn,delay)=>{const id=++seq;pending.set(id,{fn,due:now+delay});return id;});
  replace('clearTimeout',id=>pending.delete(id));
  const reader=createConsultationReader((url,options)=>{
    const response=deferred();calls.push({url,options,response});return response.promise;
  },v=>views.push(v));
  t.after(()=>{
    reader.dispose();
    for (const [k,d] of saved) { if(d)Object.defineProperty(globalThis,k,d);else delete globalThis[k]; }
    for (const c of calls) {
      assert.equal(c.url,'/api/status'); assert.equal(c.options.method,'GET');
      assert.equal(c.options.credentials,'same-origin'); assert.equal(c.options.cache,'no-store');
      assert.equal(c.options.redirect,'error'); assert.ok(c.options.signal instanceof AbortSignal);
    }
  });
  return {reader,calls,views,pending,
    setNow(value){assert.ok(value>=now);now=value;},
    onlyTimer(){assert.equal(pending.size,1);const [id,v]=[...pending][0];return {id,...v};},
    fire(timer){assert.ok(now>=timer.due);assert.ok(pending.delete(timer.id));timer.fn();},
    respond(i,status,tag){let reads=0;calls[i].response.resolve({status,json:async()=>{reads++;return fixture(tag);}});return ()=>reads;},
    kind(){return views.at(-1)?.kind;}
  };
}

test('native scheduled recheck clears old view, 401 aborts unread body, no auto retry; explicit new read is separate',async t=>{
  const h=harness(t,undefined);
  const first=h.reader.refresh();h.respond(0,200,'A');await first;
  assert.equal(h.kind(),'ready');assert.equal(h.views.at(-1).snapshot.document.tag,'A');
  const recheck=h.onlyTimer();assert.equal(recheck.due,8000);
  h.setNow(8000);h.fire(recheck);assert.equal(h.kind(),'loading');assert.equal(h.calls.length,2);
  const reads=h.respond(1,401,'SHOULD_NOT_READ');await flush();
  assert.equal(h.kind(),'signed-out');assert.equal(reads(),0);assert.equal(h.calls[1].options.signal.aborted,true);
  assert.equal(h.pending.size,0);h.setNow(32000);await flush();assert.equal(h.calls.length,2);
  const next=h.reader.refresh();h.respond(2,200,'B');await next;
  assert.equal(h.kind(),'ready');assert.equal(h.views.at(-1).snapshot.document.tag,'B');
  assert.deepEqual(h.views.map(x=>x.kind),['loading','ready','loading','signed-out','loading','ready']);
});

test('suspend removes scheduled recheck; already-queued old callback cannot read after resume',async t=>{
  const h=harness(t,undefined);
  const first=h.reader.refresh();h.respond(0,200,'A');await first;
  const stale=h.onlyTimer();h.reader.suspend();assert.equal(h.kind(),'unavailable');assert.equal(h.pending.size,0);
  h.setNow(8000);stale.fn();assert.equal(h.calls.length,1);assert.equal(h.kind(),'unavailable');
  const next=h.reader.refresh('resume');h.respond(1,200,'B');await next;
  const fresh=h.onlyTimer();stale.fn();assert.equal(h.calls.length,2);assert.equal(h.kind(),'ready');
  assert.equal(h.views.at(-1).snapshot.document.tag,'B');assert.equal(h.onlyTimer().id,fresh.id);
});

test('explicit refresh supersedes scheduled recheck; queued old callback cannot abort or replace new read',async t=>{
  const h=harness(t,undefined);
  const first=h.reader.refresh();h.respond(0,200,'A');await first;
  const stale=h.onlyTimer();h.setNow(7999);const next=h.reader.refresh();
  assert.equal(h.kind(),'loading');assert.equal(h.calls.length,2);assert.equal(h.pending.has(stale.id),false);
  h.setNow(8000);stale.fn();assert.equal(h.calls.length,2);assert.equal(h.calls[1].options.signal.aborted,false);
  h.respond(1,200,'B');await next;assert.equal(h.kind(),'ready');assert.equal(h.views.at(-1).snapshot.document.tag,'B');
  assert.equal(h.onlyTimer().due,16000);
});

test('request deadline dominates digest wait even when request timer callback was delayed',async t=>{
  const digest=deferred();let count=0;
  const h=harness(t,{subtle:{digest(){count++;return digest.promise;}}});
  const first=h.reader.refresh();h.setNow(7900);h.respond(0,200,'late');await flush();
  assert.equal(count,1);assert.equal(h.kind(),'loading');assert.equal(h.pending.size,2);
  h.setNow(8000);digest.resolve(new ArrayBuffer(32));await first;
  assert.equal(h.kind(),'unavailable');assert.equal(h.calls[0].options.signal.aborted,true);
  assert.equal(h.views.some(x=>x.kind==='ready'),false);assert.equal(h.pending.size,0);
});

test('digest before request deadline publishes once; delayed old request timer is inert after next epoch',async t=>{
  const digest=deferred();let count=0;
  const h=harness(t,{subtle:{digest(){count++;return digest.promise;}}});
  const first=h.reader.refresh();const oldDeadline=h.onlyTimer();
  h.setNow(7900);h.respond(0,200,'timely');await flush();assert.equal(count,1);
  h.setNow(7999);digest.resolve(new Uint8Array(32).fill(7).buffer);await first;
  assert.equal(h.kind(),'ready');assert.equal(h.views.at(-1).documentFingerprint,'07'.repeat(32));
  assert.equal(h.onlyTimer().due,15999);
  h.setNow(8000);const next=h.reader.refresh();oldDeadline.fn();
  assert.equal(h.kind(),'loading');assert.equal(h.calls[1].options.signal.aborted,false);
  h.respond(1,503,'no');await next;assert.equal(h.kind(),'unavailable');assert.equal(h.pending.size,0);
});
