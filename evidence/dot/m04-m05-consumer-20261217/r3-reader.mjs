/**
 * D04-v1, variation R3. Full selected reader and summary, synthetic input only.
 * No application of the overlay. No real fetch, browser, build or credentials.
 */
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import assert from 'node:assert/strict';

const {patch,archive}=process.argv.at(-1)==='--source-stdin'
  ? JSON.parse(readFileSync(0,'utf8'))
  : {patch:readFileSync(process.argv[2],'utf8'),archive:readFileSync(process.argv[3],'utf8')};
const sha=(raw,algo='sha256')=>createHash(algo).update(raw).digest('hex');
const git=raw=>sha('blob '+Buffer.byteLength(raw)+'\0'+raw,'sha1');
assert.equal(git(patch),'59778c3d3cb49ac29ff8e44cc5d911c836a53ea0');
assert.equal(sha(archive),'72bcbbd641f82dde6f9735da55ce3357a3c4c7d93ff92746deb33d7232e60e37');
const batch=JSON.parse(archive);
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
const scope=['fixture-m04','objectif-lecture','D04-v1'];
const status={source:'PINNED_CLOSED_DEV',scope,source_sha256:sha('fixture status, synthetic'),captured_at:1,
  observed_at:2,freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',
  raw_tasks:[],execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'};
const wrap=wire=>'{"document":'+wire+','+JSON.stringify({scope,status,document_sha256:sha(wire),
  environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN'}).slice(1);
let state={view:{kind:'unavailable'},openKey:null},next=0,bodyReads=0;
const signals=[],events=[],nominal=[];
const reader=createConsultationReader(async (uri,opts)=>{
  assert.deepEqual([uri,opts.method,opts.credentials,opts.cache,opts.redirect],
    ['/api/status','GET','same-origin','no-store','error']);
  const i=next;
  signals.push(opts.signal);
  return {status:i===3?401:200,json:async()=>{
    bodyReads++;
    assert.ok(i<3);
    return JSON.parse(wrap(batch.wires[i]));
  }};
},v=>{state=receiveConsultation(state,v);events.push(v.kind);});
try {
  const burst=[];
  let old;
  for(next=0;next<3;next++){
    const wire=batch.wires[next];
    assert.equal(sha(wire),batch.sha256[next]);
    const pending=reader.refresh('resume');
    assert.equal(state.view.kind,'loading');
    assert.equal(isProofOpen(state),false);
    // Three lifecycle signals for B during one pending synthetic read.
    if(next===1){
      burst.push(pending,reader.refresh('resume'),reader.refresh('resume'));
      assert.equal(signals.length,2);
      await Promise.all(burst);
    }else await pending;
    assert.equal(signals.length,next+1);
    assert.equal(state.view.kind,'ready');
    assert.equal(isProofOpen(state),false);
    if(old)assert.equal(toggleProof(state,old),state);
    const d=state.view.snapshot.document,summary=summarizeProjection(d);
    assert.deepEqual(d,JSON.parse(wire));
    assert.equal(state.view.documentFingerprint,sha(wire));
    assert.equal(summary.kind,'reported');
    assert.equal(summary.path,batch.fixture.paths[next]);
    assert.deepEqual(summary.searches.map(s=>s.query),batch.fixture.queries[next]);
    assert.deepEqual(summary.searches.map(s=>s.matchingLines),[1,0]);
    assert.equal(canDiscloseProjection(d),true);
    assert.deepEqual([summary.ownerReading,summary.modelReceipt,summary.businessVerdict,
      state.view.snapshot.execution,state.view.snapshot.verified_completion],Array(5).fill('UNKNOWN'));
    state=toggleProof(state,state.view);
    assert.equal(isProofOpen(state),true);
    old=state.view;
    nominal.push([summary.path,sha(wire)]);
  }
  assert.equal(next,3);
  await reader.refresh('explicit');
  assert.equal(signals.length,4);
  assert.equal(signals[3].aborted,true);
  assert.equal(bodyReads,3);
  assert.equal(state.view.kind,'signed-out');
  assert.equal(state.openKey,null);
  assert.equal(isProofOpen(state),false);
  assert.deepEqual(events,['loading','ready','loading','ready','loading','ready','loading','signed-out']);
  console.log(JSON.stringify({node:process.version,overlay:git(patch),archive:sha(archive),
    pins,nominal,events,resumeSignalsForB:burst.length,readsForB:1,syntheticReads:signals.length,
    bodyReads,rejected401Aborted:signals[3].aborted,disclosureAfter401:isProofOpen(state)},null,2));
}finally{reader.dispose();}
