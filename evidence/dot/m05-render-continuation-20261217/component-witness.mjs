/**
 * M05 component witness. Exact R3 TSX compiled by the already installed Babel.
 * Test doubles for JSX, React hooks, Button, DOM root, window and fetch.
 * No React renderer, browser, network service, cache, real account or policy.
 * Usage: node component-witness.mjs overlay-input.patch component-fixture.json
 */
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {dirname,join} from 'node:path';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const {patch,fixtureRaw}=process.argv.at(-1)==='--source-stdin'
  ? JSON.parse(readFileSync(0,'utf8'))
  : {patch:readFileSync(process.argv[2],'utf8'),fixtureRaw:readFileSync(process.argv[3],'utf8')};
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

assert.equal(sha(fixtureRaw),'0b4fd94639f544af97306ebeccfeaba47dacf323f0491ca530b1691eac853644');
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
const pendingTimers=new Set();
function later(fn,ms){const id=setTimeout(()=>{pendingTimers.delete(id);fn();},ms);pendingTimers.add(id);return id;}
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
const terminal=[];
const hits=Object.fromEntries(['summary','raw','connectivity','availability'].map(x=>[x,0]));
const line=spec.source.split('\n')[1];
const start=Buffer.byteLength(spec.source.split('\n')[0]+'\n');
const col=Array.from(line.slice(0,line.indexOf(spec.query))).length+1;
assert.notEqual(col,line.indexOf(spec.query)+1);
const doc={commit:'5'.repeat(40),path:spec.path,source_blob:git(spec.source),source_sha256:sha(spec.source),
  source_bytes:Buffer.byteLength(spec.source),segment_count:1,controller_coverage:'COMPLETE_VERIFIED',
  model_coverage:'EXCERPTS_ONLY',search_semantics:'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',
  searches:[{query:spec.query,matching_lines:1,shown:1,omitted:0,
    selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[{line:2,column:col,excerpt_start_column:1,
      excerpt:line,excerpt_truncated:false,start_byte:start,end_byte:start+Buffer.byteLength(line),pages:[0]}]}]};
const status={source:'PINNED_CLOSED_DEV',scope:spec.scope,source_sha256:sha('fixture-only-m05'),
  captured_at:150,observed_at:151,freshness:'UNKNOWN',fleet_sentinel:'ABSENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',
  raw_tasks:[spec.rawTask],execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'};
const snap=d=>({scope:spec.scope,status,document:d,document_sha256:sha(JSON.stringify(d)),
  execution:'UNKNOWN',verified_completion:'UNKNOWN',environment:'SYNTHETIC_DEV_ONLY'});
const s=snap(doc),ready=async()=>await waitFor(()=>!!orNull(e=>e.props['aria-label']==='Synthèse documentaire'));

try{
  enqueue(s);mountConsultation();await ready();signals(1);
  assert.deepEqual(listeners,{window:6,document:1});
  assert.match(txt(label('Disponibilité de la source')),/fraîcheur UNKNOWN, pas live/);
  assert.match(txt(label('Synthèse documentaire')),/identité et exhaustivité de la demande d’origine non vérifiées/);
  assert.match(txt(label('Synthèse documentaire')),/ni occurrences ni total distinct/);
  assert.match(txt(label('Tâches')),/running.*achèvement vérifié : UNKNOWN/);
  assert.equal(projectionVisible(),false);assert.equal(button('Afficher la preuve brute').props['aria-expanded'],false);
  activator('Afficher la preuve brute');
  assert.equal(button('Masquer la preuve brute').props['aria-expanded'],true);
  assert.deepEqual(JSON.parse(txt(label('Projection complète reçue'))),doc);
  assert.ok(txt(label('Projection complète reçue')).includes('<em>lecture</em>'));
  assert.equal(orNull(e=>e.type==='em'),null);
  assert.match(txt(label('Convention des coordonnées')),/points de code Unicode/);
  assert.match(txt(label('Convention des coordonnées')),/start_byte inclus, end_byte exclu/);
  assert.match(txt(label('Convention des coordonnées')),/Les lignes visuelles ne sont pas ces coordonnées/);
  terminal.push('exact_source_summary_raw_coordinate_convention');
  hits.summary++;hits.raw++;

  emit(window,'pagehide');signals(1);assert.equal(projectionVisible(),false);
  assert.match(statusText(),/Source indisponible.*UNKNOWN/);
  emit(window,'online');emit(window,'focus');emit(document,'visibilitychange');signals(1);
  const release=enqueue(s,200,true);
  emit(window,'pageshow');signals(2);
  emit(window,'online');emit(window,'focus');emit(document,'visibilitychange');signals(2);
  release();await ready();assert.equal(projectionVisible(),false);
  terminal.push('pagehide_blocks_unrelated_events_pageshow_single_read');

  emit(window,'blur');emit(window,'online');emit(document,'visibilitychange');signals(2);
  enqueue(s);emit(window,'focus');await ready();signals(3);
  assert.equal(projectionVisible(),false);
  terminal.push('blur_blocks_online_until_focus');

  navigator.onLine=false;emit(window,'offline');
  assert.match(txt(label('Connectivité du navigateur')),/hors ligne \(indication locale\)/);
  assert.match(txt(label('Disponibilité de la source')),/indisponible/);
  activator('Actualiser');signals(3);
  enqueue(null,403);navigator.onLine=true;emit(window,'online');signals(4);
  await waitFor(()=>/indisponible/.test(txt(label('Disponibilité de la source'))));
  assert.match(txt(label('Connectivité du navigateur')),/en ligne.*disponibilité du service non garantie/);
  assert.equal(projectionVisible(),false);hits.connectivity++;hits.availability++;
  terminal.push('network_hint_online_is_not_source_availability');

  for(const key of ['projection','search','hit']){
    const d=structuredClone(doc);
    const boundary=key==='projection'?d:key==='search'?d.searches[0]:d.searches[0].matches[0];
    boundary.evidence_only='SYNTHETIC_EXTRA_NOT_DISPLAYED';
    if(key==='projection')assert.ok(!JSON.stringify(doc).includes(boundary.evidence_only));
    enqueue(snap(d));activator('Actualiser');await ready();
    assert.match(statusText(),/Détail indisponible/);
    assert.equal(orNull(e=>e.type==='button'&&txt(e)==='Afficher la preuve brute'),null);
    assert.equal(projectionVisible(),false);
    assert.ok(!txt(tree).includes('SYNTHETIC_EXTRA_NOT_DISPLAYED'));
  }
  signals(7);terminal.push('three_nested_unrecognized_fields_not_exposed');

  enqueue(null,401);activator('Actualiser');signals(8);
  await waitFor(()=>/session non valide/.test(txt(label('Disponibilité de la source'))));
  assert.match(statusText(),/Session non valide.*aucune donnée affichée/);
  const login=find(e=>e.type==='a'&&txt(e)==='Se connecter');
  assert.equal(login.props.href,'/login');assert.equal(projectionVisible(),false);
  assert.deepEqual(reads,[200,200,200,200,200,200]);
  terminal.push('401_visible_state_without_response_body');

  enqueue(s);activator('Actualiser');await ready();signals(9);
  activator('Afficher la preuve brute');assert.equal(projectionVisible(),true);
  const response=enqueue(s,200,true);
  activator('Actualiser');signals(10);
  const form=find(e=>e.type==='form');
  assert.deepEqual([form.props.method,form.props.action],['post','/auth/logout']);
  assert.equal(button('Se déconnecter').props.type,'submit');
  form.props.onSubmit();flush();
  assert.equal(rawFetches.at(-1).opts.signal.aborted,true);
  assert.equal(projectionVisible(),false);
  emit(window,'focus');emit(window,'online');emit(window,'pageshow');emit(document,'visibilitychange');
  activator('Actualiser');signals(10);response();await settle();
  assert.match(statusText(),/Source indisponible.*UNKNOWN/);signals(10);
  assert.equal(projectionVisible(),false);
  assert.equal(reads.length,7);
  terminal.push('logout_intent_hides_proof_and_prevents_further_reads');
}finally{
  for(const f of cleanup.reverse())f();
  assert.deepEqual(listeners,{window:0,document:0});
  assert.equal(pendingTimers.size,0);
}
assert.equal(terminal.length,7);
assert.equal(mockReplies.length,0);
console.log(JSON.stringify({fixture:spec.name,fixtureSha256:sha(fixtureRaw),node:process.version,tool,
  pins,transformed,fixtureCoordinates:{line:2,column:col,start_byte:start,end_byte:start+Buffer.byteLength(line),pages:[0]},
  passed:terminal,simulatedGET:rawFetches.length,simulatedBodyReads:reads.length,liveNetwork:0,
  logoutFormSubmittedToNetwork:false,handlersRemaining:listeners,timersRemaining:pendingTimers.size},null,2));
