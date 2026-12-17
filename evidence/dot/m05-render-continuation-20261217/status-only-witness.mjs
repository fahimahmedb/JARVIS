/**
 * M05 status-only DEV proposal witness, Babel with TSX and event doubles.
 * Test doubles for JSX, React hooks, Button, DOM root, window and fetch.
 * No React renderer, browser, network service, cache, real account or policy.
 * Usage: node status-only-witness.mjs overlay.patch proposal.patch.txt fixture.json red|green.
 */
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {dirname,join} from 'node:path';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const inputs=process.argv.at(-1)==='--source-stdin'
  ? JSON.parse(readFileSync(0,'utf8'))
  : {patch:readFileSync(process.argv[2],'utf8'),fixtureRaw:JSON.stringify({
      proposal:readFileSync(process.argv[3],'utf8'),fixture:readFileSync(process.argv[4],'utf8'),mode:process.argv[5],
      archive:process.argv[6]?JSON.parse(readFileSync(process.argv[6],'utf8')):null
    })};
const {patch}=inputs;
const {proposal,fixture:fixtureRaw,mode,archive}=JSON.parse(inputs.fixtureRaw);
assert.ok(mode==='red'||mode==='green'||mode==='profiled');
const sha=(raw,algo='sha256')=>createHash(algo).update(raw).digest('hex');
const git=raw=>sha('blob '+Buffer.byteLength(raw)+'\0'+raw,'sha1');
assert.equal(git(patch),'59778c3d3cb49ac29ff8e44cc5d911c836a53ea0');
const pins={};
function selected(file,n,pin){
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
  return src;
}

assert.equal(sha(fixtureRaw),'346431da744bb1f58b056002aad8233c69e7de1d7626a1846a54a71307c5ec37');
const spec=JSON.parse(fixtureRaw);
const require=createRequire(import.meta.url);
const pw=require.resolve('playwright/package.json',{paths:[join(dirname(process.execPath),'..')]});
const babelFile=join(dirname(pw),'lib/transform/babelBundle.js');
const {babelTransform}=require(babelFile);
const tool={playwrightPackage:JSON.parse(readFileSync(pw,'utf8')).version,babelSha256:sha(readFileSync(babelFile))};
assert.ok(globalThis.crypto?.subtle);
const src={
  core:selected('m05-consultation-core.ts',165,'b98e569f635597d8f5cf5a63660de4f85ee58592'),
  summary:selected('m05-consultation-summary.ts',334,'920e255b6fe025a6c6880050775bdf6d9957e330'),
  view:selected('m05-consultation-view.tsx',186,'2db8a0ebb6fe8040cc662cf380ca320f43b5fa4c')
};
const srcNames={core:'m05-consultation-core.ts',summary:'m05-consultation-summary.ts',view:'m05-consultation-view.tsx'};
assert.equal(git(proposal),'262b772a569f93200af7d250679a31d6da953aeb');
function inMemoryApply(source,section){
  const [header,index,before,after,...hunks]=section.trimEnd().split('\n');
  const indexMatch=/^index ([a-f0-9]{40})\.\.([a-f0-9]{40}) 100644$/.exec(index);
  assert.ok(indexMatch);assert.equal(git(source),indexMatch[1]);
  assert.ok(header.includes('m05-consultation-'));
  assert.ok(before.startsWith('--- a/')&&after.startsWith('+++ b/'));
  const original=source.slice(0,-1).split('\n');assert.ok(source.endsWith('\n'));
  let p=0,j=0;
  const out=[];
  while(j<hunks.length){
    const m=/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?$/.exec(hunks[j++]);
    assert.ok(m,'hunk header');
    const start=+m[1]-1,end=+m[3]-1,oldCount=+(m[2]??'1'),newCount=+(m[4]??'1');
    assert.ok(start>=p);
    while(p<start)out.push(original[p++]);
    assert.equal(out.length,end);
    let consumed=0,produced=0;
    while(j<hunks.length&&!hunks[j].startsWith('@@ ')){
      const line=hunks[j++],prefix=line[0],value=line.slice(1);
      assert.ok([' ','-','+'].includes(prefix));
      if(prefix!=='+' ){assert.equal(original[p++],value);consumed++;}
      if(prefix!=='-'){out.push(value);produced++;}
    }
    assert.equal(consumed,oldCount);assert.equal(produced,newCount);
  }
  out.push(...original.slice(p));
  const result=out.join('\n')+'\n';
  assert.equal(git(result),indexMatch[2]);
  return result;
}
const entries=proposal.split(/^diff --git /m).slice(1);
assert.equal(entries.length,2);
const checkNext={};
for(const section of entries){
  const m=/^a\/apps\/desktop\/src\/app\/shell\/(m05-consultation-(core|view)\.tsx?) b\/apps\/desktop\/src\/app\/shell\/\1\n/.exec(section);
  assert.ok(m);assert.ok(!Object.hasOwn(checkNext,m[2]));
  checkNext[m[2]]=inMemoryApply(src[m[2]],section);
}
assert.deepEqual(Object.keys(checkNext).sort(),['core','view']);
assert.equal(git(checkNext.core),'ad781a048db40b3964ae8443d3ffdc5aaa622ec4');
assert.equal(git(checkNext.view),'c4c2a6246f4cdbf16d722986e328632b43a4a02e');
if(mode!=='red')Object.assign(src,checkNext);
const executedPins=Object.fromEntries(Object.entries(src).map(([k,v])=>[k,{git:git(v),sha256:sha(v)}]));


let rawFetches=[],mockReplies=[],rootNode={},effects=[],cleanup=[],renderRoot,tree,dirty=false,hookPos=0;
const usedHook=[],reads=[],listeners={window:0,document:0};
function jsx(type,props){return {type,props};}
const fragment=Symbol('fragment');
function useState(initial){
  const k=hookPos++;
  if(!usedHook[k])usedHook[k]={kind:'state',v:initial};
  const cell=usedHook[k];
  assert.equal(cell.kind,'state');
  return [cell.v,update=>{
    const v=typeof update==='function'?update(cell.v):update;
    if(v!==cell.v){cell.v=v;dirty=true;}
  }];
}
function useRef(initial){
  const k=hookPos++;
  if(!usedHook[k])usedHook[k]={kind:'ref',current:initial};
  const cell=usedHook[k];
  assert.equal(cell.kind,'ref');return cell;
}
function useEffect(callback,deps){
  assert.equal(deps.length,0);
  const k=hookPos++;
  if(!usedHook[k]){effects.push(callback);usedHook[k]={kind:'effect'};}
}
function expand(el){
  if(el===null||el===undefined||typeof el==='boolean')return null;
  if(typeof el==='string'||typeof el==='number')return el;
  if(Array.isArray(el))return [...el].map(expand).filter(e=>e!==null);
  if(el.type===fragment)return expand(el.props.children);
  if(typeof el.type==='function')return expand(el.type(el.props));
  assert.equal(typeof el.type,'string');
  return {...el,props:{...el.props,children:expand(el.props.children)}};
}
function flush(){
  let count=0;
  while(dirty){
    assert.ok(++count<10);
    dirty=false;hookPos=0;tree=expand(renderRoot);
    for(const f of effects.splice(0)){
      const release=f();if(release)cleanup.push(release);
    }
  }
}
function createRoot(node){
  assert.equal(node,rootNode);
  return {render(el){renderRoot=el;dirty=true;flush();}};
}
function *all(el) {
  if(Array.isArray(el)){for(const n of el)yield *all(n);}
  else if(el&&typeof el==='object'){yield el;yield *all(el.props.children);}
}
function txt(el){
  if(typeof el==='string'||typeof el==='number')return String(el);
  if(Array.isArray(el))return el.map(txt).join('');
  return el?txt(el.props.children):'';
}
function orNull(pred){return [...all(tree)].find(pred)??null;}
function find(pred){const x=orNull(pred);assert.ok(x,'expected component element');return x;}
function label(name){return find(e=>e.props['aria-label']===name);}
function button(name){return find(e=>e.type==='button'&&txt(e)===name);}
function activator(name){const b=button(name);assert.equal(b.props.type,'button');b.props.onClick();flush();}
function statusText(){return txt(find(e=>e.props.role==='status'));}
function projectionVisible(){return !!orNull(e=>e.props['aria-label']==='Projection complète reçue');}
function signals(n){assert.equal(rawFetches.length,n);}
function emit(tgt,event){tgt.dispatchEvent(new Event(event));flush();}
function target(name){
  const t=new EventTarget();
  return Object.assign(t,{
    addEventListener(ev,fn){listeners[name]++;EventTarget.prototype.addEventListener.call(t,ev,fn);},
    removeEventListener(ev,fn){listeners[name]--;EventTarget.prototype.removeEventListener.call(t,ev,fn);}
  });
}
function enqueue(snapshot,status=200,hold=false){
  let ready;
  const gate=hold?new Promise(r=>{ready=r;}):Promise.resolve();
  mockReplies.push({snapshot,status,gate});
  return ()=>{assert.ok(hold);ready();};
}
async function waitFor(fn){
  for(let i=0;i<5000;i++){
    flush();if(fn())return;
    await new Promise(resolve=>setImmediate(resolve));
  }
  assert.fail('asynchronous component state not reached');
}
async function settle(){
  for(let i=0;i<4;i++){await new Promise(r=>setImmediate(r));flush();}
}
const window=target('window'),document=target('document'),navigator={onLine:true};
document.getElementById=id=>{assert.equal(id,'root');return rootNode;};
document.visibilityState='visible';
window.fetch=async (url,opts)=>{
  assert.deepEqual([url,opts.method,opts.credentials,opts.cache,opts.redirect],
    ['/api/status','GET','same-origin','no-store','error']);
  const r=mockReplies.shift();
  assert.ok(r,'no expected response');
  rawFetches.push({url,opts,status:r.status});
  await r.gate;
  return {status:r.status,json:async()=>{
    reads.push(r.status);assert.equal(r.status,200);
    return structuredClone(r.snapshot);
  }};
};
const pendingTimers=new Map();
function later(fn,ms){const id=setTimeout(()=>{pendingTimers.delete(id);fn();},ms);pendingTimers.set(id,ms);return id;}
function cancel(id){pendingTimers.delete(id);clearTimeout(id);}
const dependencies={
  'react/jsx-runtime':{jsx,jsxs:jsx,Fragment:fragment},
  'react':{useEffect,useRef,useState},
  'react-dom/client':{createRoot},
  '../../components/ui/button':{Button:props=>jsx('button',props)},
  '../../styles.css':{},
  '../redesign/tokens/index.css':{}
};
const transformed={};
function run(name){
  const filename=srcNames[name];
  const compiled=babelTransform(src[name],filename,false,[],[],undefined).code;
  transformed[name]=sha(compiled);
  const exports={};
  const context=vm.createContext({exports,require:id=>{
    assert.ok(Object.hasOwn(dependencies,id),'unexpected module '+id);return dependencies[id];
  },window,document,navigator,globalThis:undefined,console,AbortController,TextEncoder,
  setTimeout:later,clearTimeout:cancel,crypto:globalThis.crypto,performance});
  // Let globalThis point to the sandbox itself, not the Node host.
  delete context.globalThis;
  new vm.Script(compiled,{filename}).runInContext(context,{timeout:1000});
  return exports;
}
dependencies['./m05-consultation-core']=run('core');
dependencies['./m05-consultation-summary']=run('summary');
const {mountConsultation}=run('view');

const checks=[];
const line=spec.source.split('\n')[1];
const start=Buffer.byteLength(spec.source.split('\n')[0]+'\n');
const col=Array.from(line.slice(0,line.indexOf(spec.query))).length+1;
const doc={commit:'5'.repeat(40),path:spec.path,source_blob:git(spec.source),source_sha256:sha(spec.source),
  source_bytes:Buffer.byteLength(spec.source),segment_count:1,controller_coverage:'COMPLETE_VERIFIED',
  model_coverage:'EXCERPTS_ONLY',search_semantics:'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',
  searches:[{query:spec.query,matching_lines:1,shown:1,omitted:0,
    selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[{line:2,column:col,excerpt_start_column:1,
      excerpt:line,excerpt_truncated:false,start_byte:start,end_byte:start+Buffer.byteLength(line),pages:[0]}]}]};
const status={source:'PINNED_CLOSED_DEV',scope:spec.scope,source_sha256:sha('fixture-only-m05-status-only'),
  captured_at:150,observed_at:151,freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',
  raw_tasks:[spec.rawTask],execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'};
const snap=d=>({scope:spec.scope,status,document:d,document_sha256:sha(JSON.stringify(d)),
  execution:'UNKNOWN',verified_completion:'UNKNOWN',environment:'SYNTHETIC_DEV_ONLY'});
const legacy=snap(doc);
const gate=(notice,raw=status.raw_tasks)=>({...legacy,status:{...status,raw_tasks:raw},
  document:null,document_sha256:null,document_notice:notice});
const {parseConsultation}=dependencies['./m05-consultation-core'];
const {summarizeProjection}=dependencies['./m05-consultation-summary'];
const notRequested=gate('DOCUMENT_NOT_REQUESTED',[]);
const denied=gate('DOCUMENT_PLAN_REFUSED');
const blocked=gate('DOCUMENT_BUNDLE_CITATION_REQUIRED',[[spec.rawTask[0],'BLOCK',1,null,151]]);
const notKnown=gate('DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN',[[spec.rawTask[0],'BLOCK',1,null,151]]);
const lineage=gate('DOCUMENT_LINEAGE_UNKNOWN',[]);
const oldReady=async()=>await waitFor(()=>!!orNull(e=>e.props['aria-label']==='Synthèse documentaire'));
async function availNotice(){
  await waitFor(()=>!!orNull(e=>e.props['aria-label']==='Preuve documentaire indisponible'));
  return txt(label('Preuve documentaire indisponible'));
}
function noProof(){
  assert.equal(projectionVisible(),false);
  assert.equal(orNull(e=>e.props['aria-label']==='Synthèse documentaire'),null);
  assert.equal(orNull(e=>e.type==='button'&&/preuve brute/.test(txt(e))),null);
  assert.equal(orNull(e=>e.props['aria-label']==='Convention des coordonnées'),null);
}
async function set(next){
  enqueue(next);activator('Actualiser');
  await waitFor(()=>!/lecture en cours/.test(txt(label('Disponibilité de la source'))));
}
try {
  assert.ok(parseConsultation(legacy));
  if(mode==='red'){
    assert.equal(parseConsultation(denied),null);
    assert.equal(parseConsultation(notRequested),null);
    assert.equal(parseConsultation(lineage),null);
    enqueue(denied);mountConsultation();
    await waitFor(()=>/indisponible/.test(txt(label('Disponibilité de la source'))));
    assert.match(statusText(),/Source indisponible/);
    assert.equal(orNull(e=>e.props['aria-label']==='Preuve documentaire indisponible'),null);
    assert.equal(orNull(e=>e.props['aria-label']==='Tâches'),null);
    noProof();
    checks.push('original_reader_cannot_display_status_only_reason_but_fails_closed');
    signals(1);assert.deepEqual(reads,[200]);
  }else if(mode==='profiled'){
    assert.deepEqual(Object.keys(archive).sort(),['c','log','nominal','wireA']);
    assert.equal(git(archive.nominal),'cfe0d168d7906445c84f1992b338e2624d3d45fb');
    assert.equal(git(archive.log),'83f30692b3c05a2b1aa8b0b3cac08de7bef5adca');
    assert.equal(git(archive.wireA),'394209d8bda65e9e4e9f60f0c2d0af9da1747eef');
    const packet=JSON.parse(archive.nominal),a=JSON.parse(archive.wireA);
    assert.equal(packet.project,spec.scope[1]);
    assert.equal(packet.citation,'NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED');
    assert.equal(packet.task_finish,'NOT_EXECUTED');assert.equal(packet.clearance_granted,false);
    assert.equal(packet.commit,a.commit);
    const matching=packet.sources.filter(r=>r.path===a.path);
    assert.equal(matching.length,1);
    assert.equal(matching[0].wire_sha256,sha(archive.wireA));
    assert.equal(matching[0].text_sha256,a.source_sha256);
    assert.ok(archive.log.split('\n').includes('PASS SELECTED_EMPTY_SEARCH_PLAN_NO_WIRE'));
    assert.ok(archive.log.split('\n').includes('RESULT 10_CASE_GROUPS PASSED NO_FINISH_NO_NEW_CITATION'));
    // A uses the original archived projection; the outer status is a test double.
    const realA={...snap(a),document_sha256:sha(archive.wireA),status:{...status,
      raw_tasks:[[spec.rawTask[0],'LEASED',1,null,151]],source_sha256:sha(archive.nominal)}};
    enqueue(realA);mountConsultation();await oldReady();
    assert.match(txt(label('Synthèse documentaire')),/docs\/a\.txt/);
    assert.match(txt(label('Tâches')),/achèvement vérifié : UNKNOWN/);
    activator('Afficher la preuve brute');
    assert.deepEqual(JSON.parse(txt(label('Projection complète reçue'))),a);
    checks.push('archived_profiled_a_keeps_exact_projection_no_completion');

    // C is the distinct, exact selected receipt; it carries no task state.
    assert.equal(git(archive.c),'0695a5921d72eac6230b540d3b996c9fdc2c2d4f');
    assert.equal(sha(archive.c),'4ec1b7edcd1e5b0932e7dd1845ee567e954ba24acdf9b46212bace1cd0bd86e6');
    assert.equal(archive.c.endsWith('\n'),false);
    const chosen=JSON.parse(archive.c);
    const receiptExpected={
      authority_granted:false,path:'brief.txt',
      profiled_fence_sha256:'0f4392a95f9d4b4ba063f5b28ec4d431b07dacb58b831a53fe41669c605597cb',
      projection:null,status:'NOT_REQUESTED',task_finish:'NOT_EXECUTED'
    };
    const intake=row=>{
      assert.deepEqual(row,receiptExpected);
      return {...notRequested,status:{...notRequested.status,source_sha256:sha(archive.c)}};
    };
    assert.notEqual(chosen.profiled_fence_sha256,packet.profiled_fence_sha256);
    assert.throws(()=>intake({...chosen,projection:archive.wireA}));
    assert.throws(()=>intake({...chosen,profiled_fence_sha256:packet.profiled_fence_sha256}));
    assert.throws(()=>intake({...chosen,claim:'BLOCK'}));
    checks.push('exact_no_search_receipt_rejects_residual_projection_nominal_fence_fake_task');
    const projectedC=intake(chosen);
    assert.notEqual(projectedC.status.source_sha256,realA.status.source_sha256);
    assert.equal(projectedC.document,null);
    await set(projectedC);
    assert.match(await availNotice(),/pour la source sélectionnée.*pas un résultat à zéro/);
    assert.doesNotMatch(txt(tree),/docs\/a\.txt|preuve brute|0 ligne\(s\) correspondante/);
    noProof();
    checks.push('exact_archived_c_distinct_scope_not_a_zero_or_old_projection');

    await set(realA);await oldReady();signals(3);
    assert.equal(projectionVisible(),false);
    assert.equal(button('Afficher la preuve brute').props['aria-expanded'],false);
    checks.push('a_reappears_from_its_own_new_read_only_with_detail_closed');
  }else{
    for(const x of [notRequested,denied,blocked,notKnown,lineage]){
      const a=parseConsultation(x);
      assert.ok(a);
      assert.equal(a.document,null);assert.equal(a.document_sha256,null);
      assert.equal(a.verified_completion,'UNKNOWN');
    }
    const nominalStatus=[...status.raw_tasks];
    const notAllowed=[
      { ...denied, document_notice:'UNRECOGNIZED' },
      { ...denied, document_notice:undefined },
      { ...denied, document:doc },
      { ...denied, document_sha256:legacy.document_sha256 },
      { ...denied, projectionRaw:'SYNTHETIC_UNRECOGNIZED_FIELD' },
      { ...denied, status:{...denied.status, extra:1} },
      { ...denied, execution:'DONE_VERIFIED' },
      { ...denied, scope:['other-fixture',spec.scope[1],spec.scope[2]] },
      { ...denied, status:{...denied.status, stop_barrier:'BARRIER_CONFIRMED'} },
      { ...denied, environment:'NOT_ADMITTED' },
      { ...lineage, status:{...lineage.status,raw_tasks:nominalStatus} }
    ];
    for(const x of notAllowed)assert.equal(parseConsultation(x),null);
    checks.push('five_closed_status_reasons_eleven_inadmissible_envelopes');

    enqueue(legacy);mountConsultation();await oldReady();
    activator('Afficher la preuve brute');
    assert.equal(projectionVisible(),true);signals(1);
    await set(denied);
    assert.match(await availNotice(),/Plan documentaire refusé avant exécution/);
    assert.match(txt(label('Tâches')),/PENDING/);noProof();
    assert.match(txt(label('Disponibilité de la source')),/état seul.*fraîcheur UNKNOWN/);
    assert.doesNotMatch(txt(tree),/0 ligne\(s\) correspondante/);signals(2);
    checks.push('preclaim_refusal_exposes_pending_state_not_a_projection');

    await set(notRequested);
    assert.match(await availNotice(),/Aucune recherche documentaire demandée pour la source sélectionnée.*pas un résultat à zéro/);
    assert.equal(summarizeProjection(null).kind,'unknown');
    assert.doesNotMatch(txt(tree),/0 ligne\(s\) correspondante/);noProof();signals(3);
    checks.push('not_requested_is_not_translated_to_explicit_zero');

    await set(blocked);
    assert.match(await availNotice(),/Preuve de clôture manquante.*Aucun achèvement confirmé/);
    assert.match(txt(label('Tâches')),/BLOCK/);
    assert.match(txt(label('Tâches')),/achèvement vérifié : UNKNOWN/);
    noProof();signals(4);
    checks.push('existing_blocked_task_visible_without_fake_success');

    await set(notKnown);
    assert.match(await availNotice(),/Résultat d’un effet antérieur inconnu/);
    assert.equal(orNull(e=>e.type==='button' && /reprendre|relancer/i.test(txt(e))),null);
    noProof();signals(5);
    checks.push('uncertain_effect_does_not_create_resume_control');

    await set(lineage);
    assert.match(await availNotice(),/Continuité de la source non vérifiée/);
    assert.match(txt(label('Disponibilité de la source')),/continuité non vérifiée/);
    assert.equal(orNull(e=>e.props['aria-label']==='Tâches'),null);
    assert.equal(orNull(e=>e.props['aria-label']==='État de la source'),null);
    assert.doesNotMatch(txt(tree), /STOP flotte|STOP profil|demande-d04/);
    noProof();signals(6);
    assert.equal(pendingTimers.size,0);
    checks.push('unknown_lineage_hides_old_states_and_does_not_schedule_recheck');

    await set({...lineage,status:{...lineage.status,raw_tasks:nominalStatus}});
    assert.match(statusText(),/Source indisponible/);noProof();signals(7);
    checks.push('unknown_lineage_with_old_rows_is_rejected_not_silently_rendered');

    await set(legacy);await oldReady();
    assert.equal(button('Afficher la preuve brute').props['aria-expanded'],false);
    assert.equal(projectionVisible(),false);signals(8);
    assert.deepEqual(reads,Array(8).fill(200));
    checks.push('return_to_same_document_does_not_reopen_previous_disclosure');
  }
}finally{
  for(const f of cleanup.reverse())f();
  assert.deepEqual(listeners,{window:0,document:0});
  assert.equal(pendingTimers.size,0);
}
assert.equal(checks.length,mode==='red'?1:mode==='green'?8:4);
assert.equal(mockReplies.length,0);
console.log(JSON.stringify({fixture:spec.name,mode,node:process.version,tool,sourceOverlay:git(patch),
  proposal:git(proposal),executedPins,checks,simulatedGET:rawFetches.length,
  simulatedBodyReads:reads.length,liveNetwork:0,taskChanges:0,handlersRemaining:listeners,
  timersRemaining:pendingTimers.size},null,2));
