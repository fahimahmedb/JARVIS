/**
 * RESTORE-M05-v1. Exact selected R3 modules, isolated TS reader and pure presentation state.
 * Offline fixture responses; no actual restoration, authentication, browser, or mobile device.
 * Usage: node reader-races.mjs overlay-input.patch fixture.json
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
const {createConsultationReader}=await selected('m05-consultation-core.ts',165,'b98e569f635597d8f5cf5a63660de4f85ee58592');
const {receiveConsultation,toggleProof,isProofOpen,summarizeProjection,canDiscloseProjection}=
  await selected('m05-consultation-summary.ts',334,'920e255b6fe025a6c6880050775bdf6d9957e330');
assert.equal(sha(fixtureRaw), '39ebbdeeaccb46ff8fc8ccb9eebd16cec6200ce13911736cdc818e49890c5645');
const fixture=JSON.parse(fixtureRaw);
const {scope,query}=fixture;
function snapshot(s){
  const byteLen=Buffer.byteLength(s.text);
  const document={commit:s.commit,path:s.path,source_blob:git(s.text),source_sha256:sha(s.text),
    source_bytes:byteLen,segment_count:1,controller_coverage:'COMPLETE_VERIFIED',
    model_coverage:'EXCERPTS_ONLY',search_semantics:'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',
    searches:[{query,matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',
      matches:[{line:1,column:1,excerpt_start_column:1,excerpt:s.text,excerpt_truncated:false,
        start_byte:0,end_byte:byteLen,pages:[0]}]}]};
  return {scope,status:{source:'PINNED_CLOSED_DEV',scope,source_sha256:sha(s.observationId),
    captured_at:s.capturedAt,observed_at:s.observedAt,freshness:'UNKNOWN',
    fleet_sentinel:'ABSENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[fixture.rawTask],
    execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'},
    document,document_sha256:sha(JSON.stringify(document)),environment:'SYNTHETIC_DEV_ONLY',
    execution:'UNKNOWN',verified_completion:'UNKNOWN'};
}
const before=snapshot(fixture.snapshots.before),after=snapshot(fixture.snapshots.after);
assert.equal(before.status.raw_tasks[0][0],fixture.taskId);
assert.deepEqual(before.status.raw_tasks,after.status.raw_tasks);
for(const field of ['document_sha256','source_sha256']) assert.notEqual(
  field==='document_sha256'?before[field]:before.status[field],
  field==='document_sha256'?after[field]:after.status[field]);

function deferred(){
  let resolve;
  const promise=new Promise(r=>{resolve=r;});
  return {promise,resolve};
}
const old={},timers=new Map();
let now=0,timerId=0;
function replace(k,v){
  if(!(k in old))old[k]=Object.getOwnPropertyDescriptor(globalThis,k);
  Object.defineProperty(globalThis,k,{value:v,configurable:true,writable:true});
}
function restore(k){
  if(old[k])Object.defineProperty(globalThis,k,old[k]);
  else delete globalThis[k];
}
replace('performance',{now:()=>now});
replace('setTimeout',(fn,delay)=>{const id=++timerId;timers.set(id,{fn,due:now+delay});return id;});
replace('clearTimeout',id=>{timers.delete(id);});
function advance(ms,drain=true){
  assert.ok(Number.isInteger(ms)&&ms>=0);
  now+=ms;
  while(drain){
    const due=[...timers].filter(([,t])=>t.due<=now).sort((a,b)=>a[1].due-b[1].due||a[0]-b[0])[0];
    if(!due)break;
    timers.delete(due[0]);due[1].fn();
  }
}

function harness(){
  const network=[],events=[];
  let state={view:{kind:'unavailable'},openKey:null};
  const reader=createConsultationReader((url,opts)=>{
    assert.deepEqual([url,opts.method,opts.credentials,opts.cache,opts.redirect],
      ['/api/status','GET','same-origin','no-store','error']);
    assert.equal(opts.signal.aborted,false);
    const head=deferred(), body=deferred(), entered=deferred();
    const item={head,body,entered,bodyReads:0,signal:opts.signal};
    network.push(item);return head.promise;
  },v=>{
    state=receiveConsultation(state,v);
    events.push({kind:v.kind,proof:v.kind==='ready'?v.snapshot.document_sha256:null});
  });
  const kinds=()=>events.map(e=>e.kind);
  const get=()=>state;
  const last=()=>network.at(-1);
  function headers(c,status){
    c.head.resolve({status,json:()=>{
      c.bodyReads++;c.entered.resolve();
      return c.body.promise;
    }});
  }
  async function ready(s,reason='explicit'){
    const pending=reader.refresh(reason), c=last();
    assert.equal(state.view.kind,'loading');
    headers(c,200);c.body.resolve(structuredClone(s));
    await pending;
    assert.equal(state.view.kind,'ready');
    assert.equal(state.view.snapshot.document_sha256,s.document_sha256);
    return state.view;
  }
  function show(){
    state=toggleProof(state,state.view);
    assert.equal(isProofOpen(state),true);
  }
  return {reader,network,events,kinds,get,last,headers,ready,show};
}
const cases=[];
async function observe(label,fn){
  const h=harness();
  now=0;
  try {
    const details=await fn(h);
    cases.push({label,events:h.kinds(),requests:h.network.length,bodyReads:h.network.reduce((n,x)=>n+x.bodyReads,0),...details});
  }finally{h.reader.dispose();assert.equal(timers.size,0);}
}
try {
  await observe('late_body_after_disconnect_and_403',async h=>{
    await h.ready(before);h.show();
    const late=h.reader.refresh(), stale=h.last();
    assert.equal(h.get().view.kind,'loading');assert.equal(isProofOpen(h.get()),false);
    h.headers(stale,200);await stale.entered.promise;
    h.reader.suspend();
    assert.equal(stale.signal.aborted,true);assert.equal(h.get().view.kind,'unavailable');
    const check=h.reader.refresh('resume'), denial=h.last();
    h.headers(denial,403);await check;
    assert.equal(denial.bodyReads,0);assert.equal(denial.signal.aborted,true);
    const emitted=h.events.length;
    stale.body.resolve(structuredClone(before));await late;
    assert.equal(h.events.length,emitted);assert.equal(h.get().view.kind,'unavailable');
    assert.equal(h.get().openKey,null);
    advance(16000);
    assert.equal(h.network.length,3);assert.equal(timers.size,0);
    assert.deepEqual(h.kinds(),['loading','ready','loading','unavailable','loading','unavailable']);
    return {oldBodyIgnored:true,refusalStatus:403,refusalBodyRead:false,afterRefusalAutomaticReads:0};
  });
  await observe('late_success_headers_after_401',async h=>{
    await h.ready(before);h.show();
    const late=h.reader.refresh(),stale=h.last();
    const newer=h.reader.refresh(),revoked=h.last();
    assert.equal(stale.signal.aborted,true);
    h.headers(revoked,401);await newer;
    assert.equal(h.get().view.kind,'signed-out');assert.equal(h.get().openKey,null);
    assert.equal(revoked.signal.aborted,true);assert.equal(revoked.bodyReads,0);
    h.headers(stale,200);stale.body.resolve(structuredClone(before));await late;
    assert.equal(stale.bodyReads,0);assert.equal(h.get().view.kind,'signed-out');
    advance(16000);
    assert.deepEqual(h.kinds(),['loading','ready','loading','loading','signed-out']);
    assert.equal(h.network.length,3);assert.equal(timers.size,0);
    return {oldSuccessHeadersIgnored:true,refusalStatus:401,refusalBodyRead:false,afterRefusalAutomaticReads:0};
  });
  await observe('accepted_new_read_same_visible_task_id',async h=>{
    const vBefore=await h.ready(before);h.show();
    h.reader.suspend();assert.equal(h.get().view.kind,'unavailable');assert.equal(h.get().openKey,null);
    const vAfter=await h.ready(after,'explicit');
    assert.deepEqual(vBefore.snapshot.status.raw_tasks,vAfter.snapshot.status.raw_tasks);
    assert.notEqual(vBefore.snapshot.status.source_sha256,vAfter.snapshot.status.source_sha256);
    assert.notEqual(vBefore.documentFingerprint,vAfter.documentFingerprint);
    assert.equal(vAfter.documentFingerprint,after.document_sha256);
    assert.equal(h.get().openKey,null);assert.equal(isProofOpen(h.get()),false);
    assert.equal(toggleProof(h.get(),vBefore),h.get());
    const d=summarizeProjection(vAfter.snapshot.document);
    assert.equal(d.kind,'reported');assert.equal(canDiscloseProjection(vAfter.snapshot.document),true);
    assert.deepEqual([d.businessVerdict,d.modelReceipt,d.ownerReading,vAfter.snapshot.status.freshness,
      vAfter.snapshot.status.execution,vAfter.snapshot.status.stop_barrier,vAfter.snapshot.status.quiescence,
      vAfter.snapshot.verified_completion],Array(8).fill('UNKNOWN'));
    assert.deepEqual(h.kinds(),['loading','ready','unavailable','loading','ready']);
    return {sharedTaskId:fixture.taskId,newProofHidden:true,staleHandlerIgnored:true,unknownFields:8};
  });
  await observe('overdue_headers_even_if_timer_not_dispatched',async h=>{
    const pending=h.reader.refresh('resume'), stale=h.last();
    advance(7900,false);
    await h.reader.refresh('resume');await h.reader.refresh('resume');
    assert.equal(h.network.length,1);assert.equal(stale.signal.aborted,false);
    advance(101,false);
    h.headers(stale,200);stale.body.resolve(structuredClone(before));await pending;
    assert.equal(h.get().view.kind,'unavailable');assert.equal(stale.bodyReads,0);
    assert.equal(stale.signal.aborted,true);assert.equal(timers.size,0);
    assert.deepEqual(h.kinds(),['loading','unavailable']);
    return {resumeSignals:3,readLimitMs:8000,elapsedVirtualMs:now,normalTimerDispatch:false};
  });
  await observe('overdue_body_even_if_timer_not_dispatched',async h=>{
    const pending=h.reader.refresh(), stale=h.last();
    advance(7900,false);h.headers(stale,200);await stale.entered.promise;
    advance(101,false);stale.body.resolve(structuredClone(before));await pending;
    assert.equal(h.get().view.kind,'unavailable');assert.equal(stale.bodyReads,1);
    assert.equal(stale.signal.aborted,true);assert.equal(timers.size,0);
    assert.deepEqual(h.kinds(),['loading','unavailable']);
    return {readLimitMs:8000,elapsedVirtualMs:now,normalTimerDispatch:false};
  });
  await observe('overdue_fingerprint_degrades_to_view_only',async h=>{
    await h.ready(before);h.show();
    const digest=deferred(),started=deferred(),nativeCrypto=globalThis.crypto;
    replace('crypto',{subtle:{digest:(...args)=>{started.resolve(args);return digest.promise;}}});
    try{
      const pending=h.reader.refresh(), c=h.last();h.headers(c,200);
      c.body.resolve(structuredClone(before));
      const args=await started.promise;
      assert.deepEqual([...args[1]],[...Buffer.from(JSON.stringify(before.document),'utf8')]);
      advance(251,false);digest.resolve(await nativeCrypto.subtle.digest(...args));await pending;
      assert.equal(h.get().view.kind,'ready');assert.equal(h.get().view.documentFingerprint,null);
      assert.equal(isProofOpen(h.get()),false);assert.equal(h.get().openKey,null);
      h.show();
    }finally{restore('crypto');}
    await h.ready(before);
    assert.equal(h.get().view.documentFingerprint,before.document_sha256);
    assert.equal(h.get().openKey,null);assert.equal(isProofOpen(h.get()),false);
    return {fingerprintLimitMs:250,elapsedVirtualMs:now,normalTimerDispatch:false,
      readyWithoutAutomaticDetail:true,manualDetailViewOnly:true};
  });
  await observe('disposed_read_cannot_publish_or_restart',async h=>{
    await h.ready(before);h.show();
    const pending=h.reader.refresh(),stale=h.last();
    assert.equal(isProofOpen(h.get()),false);
    h.reader.dispose();assert.equal(stale.signal.aborted,true);
    const emitted=h.events.length;
    h.headers(stale,200);stale.body.resolve(structuredClone(before));await pending;
    assert.equal(stale.bodyReads,0);assert.equal(h.events.length,emitted);
    await h.reader.refresh('resume');advance(16000);
    assert.equal(h.network.length,2);assert.equal(timers.size,0);
    return {readAfterDispose:false,publishedAfterDispose:false};
  });
}finally{
  for(const key of Object.keys(old))restore(key);
}

assert.equal(cases.length,7);
console.log(JSON.stringify({fixture:fixture.fixture,fixtureSha256:sha(fixtureRaw),patch:git(patch),
  node:process.version,pins,before:before.document_sha256,after:after.document_sha256,cases},null,2));
