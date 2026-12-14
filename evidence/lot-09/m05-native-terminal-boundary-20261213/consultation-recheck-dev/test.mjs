import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createConsultationReader } from './subject.ts'

// A fresh synthetic body for the exact existing parser; no network or server.
const U='UNKNOWN'
const sample={scope:['owned','p1','t1'],environment:'SYNTHETIC_DEV_ONLY',execution:U,verified_completion:U,
  document_sha256:'b'.repeat(64),document:{controller_coverage:'COMPLETE_VERIFIED',model_coverage:'EXCERPTS_ONLY',source_sha256:'c'.repeat(64),path:'fixture',source_blob:'blob',commit:'commit',searches:[]},
  status:{source:'PINNED_CLOSED_DEV',scope:['owned','p1','t1'],source_sha256:'a'.repeat(64),captured_at:1760000000,observed_at:1760000001,freshness:U,fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:U,stop_barrier:U,quiescence:U,verified_completion:U}}
const reply=(status=200)=>({status,json:async()=>structuredClone(sample)})
const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve()}
function harness(t,fetcher){
  t.mock.timers.enable({apis:['setTimeout']})
  const views=[],calls=[]
  const reader=createConsultationReader((url,opts)=>{
    calls.push({url,opts});assert.equal(url,'/api/status');assert.equal(opts.method,'GET');assert.equal(opts.credentials,'same-origin');assert.equal(opts.cache,'no-store');assert.equal(opts.redirect,'error')
    return fetcher(calls.length)
  },v=>views.push(v))
  t.after(()=>reader.dispose())
  return {reader,views,calls,kind:()=>views.at(-1)?.kind,tick:async(ms)=>{t.mock.timers.tick(ms);await flush()}}
}
test('visible tab with no browser event loses old data when endpoint disappears',async t=>{
  const h=harness(t,async n=>{if(n===1)return reply();throw Error('closed')})
  await h.reader.refresh();assert.equal(h.kind(),'ready')
  await h.tick(7999);assert.equal(h.calls.length,1)
  await h.tick(1);assert.equal(h.calls.length,2);assert.equal(h.kind(),'unavailable')
  assert.equal(h.views.at(-2).kind,'loading');await h.tick(24000);assert.equal(h.calls.length,2)
})
test('revoked session discovered without browser events; no retry',async t=>{
  const h=harness(t,async n=>reply(n===1?200:401));await h.reader.refresh();await h.tick(8000)
  assert.equal(h.kind(),'signed-out');await h.tick(24000);assert.equal(h.calls.length,2)
})
test('healthy reading uses one new fixed GET each interval, never marks source live',async t=>{
  const h=harness(t,async()=>reply());await h.reader.refresh()
  await h.tick(8000);assert.equal(h.calls.length,2);assert.equal(h.kind(),'ready');assert.equal(h.views.at(-1).snapshot.status.freshness,U)
  await h.tick(8000);assert.equal(h.calls.length,3);assert.equal(h.kind(),'ready')
})
test('manual refresh cancels old scheduled recheck',async t=>{
  const h=harness(t,async()=>reply());await h.reader.refresh();await h.tick(4000);await h.reader.refresh()
  await h.tick(4000);assert.equal(h.calls.length,2);await h.tick(4000);assert.equal(h.calls.length,3)
})
test('suspend and dispose cancel future reads',async t=>{
  const h=harness(t,async()=>reply());await h.reader.refresh();h.reader.suspend();await h.tick(16000)
  assert.equal(h.kind(),'unavailable');assert.equal(h.calls.length,1);await h.reader.refresh();h.reader.dispose();await h.tick(16000);assert.equal(h.calls.length,2)
})
test('hanging recheck clears old data immediately and times out without retry or late publication',async t=>{
  let resolve;const h=harness(t,n=>n===1?Promise.resolve(reply()):new Promise(r=>resolve=r));await h.reader.refresh();await h.tick(8000)
  assert.equal(h.kind(),'loading');await h.tick(8000);assert.equal(h.kind(),'unavailable');assert.equal(h.calls[1].opts.signal.aborted,true)
  resolve(reply());await flush();assert.equal(h.kind(),'unavailable');await h.tick(16000);assert.equal(h.calls.length,2)
})
test('503 does not create background retries',async t=>{
  const h=harness(t,async n=>reply(n===1?200:503));await h.reader.refresh();await h.tick(8000);assert.equal(h.kind(),'unavailable');await h.tick(24000);assert.equal(h.calls.length,2)
})
