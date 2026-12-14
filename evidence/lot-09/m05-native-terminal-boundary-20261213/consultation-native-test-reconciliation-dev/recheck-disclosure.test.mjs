import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { createConsultationReader } from './m05-consultation-core.ts'
import * as summary from './m05-consultation-summary.ts'
const ts=createRequire(import.meta.url)('typescript')
const exact=JSON.parse(readFileSync(new URL('./fixture.json',import.meta.url),'utf8'))
const U='UNKNOWN'
const body={scope:['owned','p1','t1'],environment:'SYNTHETIC_DEV_ONLY',execution:U,verified_completion:U,document:exact,document_sha256:'b'.repeat(64),status:{source:'PINNED_CLOSED_DEV',scope:['owned','p1','t1'],source_sha256:'a'.repeat(64),captured_at:1760000000,observed_at:1760000001,freshness:U,fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:U,stop_barrier:U,quiescence:U,verified_completion:U}}
const reply=(value=body,status=200)=>({status,json:async()=>structuredClone(value)})
const changed=f=>{const b=structuredClone(body);f(b);return reply(b)}
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve}}
const flush=async()=>{for(let i=0;i<24;i++)await Promise.resolve()}
const raw='Projection complète reçue', label='Synthèse documentaire'
// Actual reader and compiled TSX; deterministic hook/JSX/event doubles only.
// A component's hook state is discarded when its path is absent from a render.
// No React/DOM/browser, network, server or host operation is started.
function harness(t,original=false){
 t.mock.timers.enable({apis:['setTimeout']})
 // Deterministic WebCrypto boundary for the existing MockTimers witness.
 // Real SHA-256 via Node; no worker-thread timing assumed in microtask flush.
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto')
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{async digest(algorithm,bytes){assert.equal(algorithm,'SHA-256');return Uint8Array.from(createHash('sha256').update(bytes).digest()).buffer}}}})
 t.after(()=>Object.defineProperty(globalThis,'crypto',descriptor))
 const inputs=[],calls=[],instances=new Map(),effects=[],listeners=new Map()
 let active,seen,root
 const jsx=(type,props,key)=>({type,props,key}),fragment=Symbol('Fragment'),button=Symbol('Button')
 const slot=(init)=>{const a=active,i=a.cursor++;if(!Object.hasOwn(a.hooks,i))a.hooks[i]=typeof init==='function'?init():init;return [a,i]}
 const hooks={useState(init){const[a,i]=slot(init);return[a.hooks[i],v=>{a.hooks[i]=typeof v==='function'?v(a.hooks[i]):v}]},useRef(init){const[a,i]=slot(()=>({current:init}));return a.hooks[i]},useEffect(fn){const[a,i]=slot(()=>({pending:true}));if(a.hooks[i].pending){a.hooks[i].pending=false;effects.push(()=>{a.hooks[i].cleanup=fn()})}}}
 function target(name){return {addEventListener(e,fn){listeners.set(name+e,fn)},removeEventListener(e,fn){if(listeners.get(name+e)===fn)listeners.delete(name+e)}}}
 const win={...target('w'),fetch(path,opts){calls.push({path,opts});assert.equal(path,'/api/status');assert.equal(opts.method,'GET');assert.equal(opts.cache,'no-store');assert.ok(inputs.length,'unexpected fetch');return Promise.resolve(inputs.shift())}}
 const doc={...target('d'),visibilityState:'visible'},nav={onLine:true}
 const filename=original?'original-view.tsx':'m05-consultation-view.tsx'
 const source=readFileSync(new URL('./'+filename,import.meta.url),'utf8')
 const compiled=ts.transpileModule(source+'\nexport { Consultation };\n',{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,strict:true},reportDiagnostics:true,fileName:filename})
 assert.deepEqual(compiled.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error),[])
 const exports={}
 vm.runInNewContext(compiled.outputText,{exports,window:win,document:doc,navigator:nav,require(name){switch(name){case 'react':return hooks;case 'react/jsx-runtime':return {jsx,jsxs:jsx,Fragment:fragment};case 'react-dom/client':return {createRoot(){throw Error('real mount forbidden')}};case '../../components/ui/button':return {Button:button};case './m05-consultation-core':return {createConsultationReader};case './m05-consultation-summary':return summary;case '../../styles.css':case '../redesign/tokens/index.css':return {};default:throw Error('unexpected import '+name)}}},{filename:'compiled-disclosure-witness.js'})
 function walk(v,path){if(v===null||v===undefined||typeof v==='boolean')return [];if(Array.isArray(v))return v.flatMap((x,i)=>walk(x,path+'/'+i));if(typeof v!=='object')return [v];if(typeof v.type==='function'){const key=path+':'+v.type.name;seen.add(key);let a=instances.get(key);if(!a){a={hooks:[],cursor:0};instances.set(key,a)}if(path==='root')root=a;a.cursor=0;const old=active;active=a;const result=v.type(v.props);active=old;return walk(result,path+'/return')}return[v,...walk(v.props.children,path+'/children')]}
 function cleanup(a){for(const x of a.hooks)if(typeof x?.cleanup==='function')x.cleanup()}
 function render(){seen=new Set();const n=walk(jsx(exports.Consultation,{}),'root');for(const[k,a]of instances)if(!seen.has(k)){cleanup(a);instances.delete(k)}return n}
 function runEffects(){while(effects.length)effects.shift()()}
 t.after(()=>{for(const a of instances.values())cleanup(a);instances.clear()})
 const labelled=(n,k)=>n.filter(x=>x?.props?.['aria-label']===k)
 const find=(n,text)=>{const b=n.find(x=>x?.type===button&&x.props.children===text);assert.ok(b,'missing button '+text);return b}
 const open=()=>find(render(),'Afficher la preuve brute').props.onClick()
 const close=()=>find(render(),'Masquer la preuve brute').props.onClick()
 const assertOpen=()=>{const n=render();assert.equal(labelled(n,raw).length,1);assert.deepEqual(JSON.parse(labelled(n,raw)[0].props.children),exact)}
 const assertClosed=()=>assert.equal(labelled(render(),raw).length,0)
 const assertCleared=()=>{const n=render();assert.equal(labelled(n,raw).length,0);assert.equal(labelled(n,label).length,0)}
 const start=async()=>{inputs.push(reply());render();runEffects();await flush();assertClosed()}
 const tick=async(ms)=>{t.mock.timers.tick(ms);await flush()}
 const event=async(name)=>{const fn=listeners.get('w'+name);assert.ok(fn);fn();await flush()}
 const refresh=async()=>{find(render(),'Actualiser').props.onClick();await flush()}
 return {inputs,calls,start,tick,event,refresh,render,open,close,assertOpen,assertClosed,assertCleared,find,rootState:()=>root.hooks[0],labelled}
}
test('same reported proof recheck clears old tree but restores explicitly opened detail',async t=>{
 const h=harness(t,process.env.M05_SUBJECT==='original');await h.start();h.open();h.assertOpen();assert.equal(h.calls.length,1)
 const p=deferred();h.inputs.push(p.promise);await h.tick(8000);assert.equal(h.calls.length,2);h.assertCleared()
 if(process.env.M05_SUBJECT!=='original'){const s=h.rootState();assert.equal(s.view.kind,'loading');assert.ok(!Object.hasOwn(s.view,'snapshot'));assert.equal(typeof s.openKey,'string');assert.ok(!s.openKey.includes('PASS_FIXTURE'))}
 p.resolve(reply());await flush();h.assertOpen()
})
test('different reported document or scope resets disclosure; no extra call from toggle',async t=>{
 const h=harness(t);await h.start();h.open();h.inputs.push(changed(b=>b.document_sha256='c'.repeat(64)));await h.tick(8000);h.assertClosed();h.open();assert.equal(h.calls.length,2)
 h.inputs.push(changed(b=>{b.document_sha256='c'.repeat(64);b.scope[1]=b.status.scope[1]='p2'}));await h.tick(8000);h.assertClosed();assert.equal(h.calls.length,3)
})
test('401 resets disclosure and stale click cannot reopen a later ready view',async t=>{
 const h=harness(t);await h.start();const stale=h.find(h.render(),'Afficher la preuve brute').props.onClick;h.open();h.inputs.push(reply(body,401));await h.tick(8000);h.assertCleared();assert.equal(h.rootState().openKey,null);await h.tick(16000);assert.equal(h.calls.length,2)
 h.inputs.push(reply());await h.refresh();h.assertClosed();stale();h.assertClosed();h.open();h.assertOpen()
})
test('blur while read pending resets preference; late completion cannot reopen; focus recovers closed',async t=>{
 const h=harness(t);await h.start();h.open();const p=deferred();h.inputs.push(p.promise);await h.tick(8000);h.assertCleared();await h.event('blur');assert.equal(h.rootState().openKey,null);p.resolve(reply());await flush();h.assertCleared();h.inputs.push(reply());await h.event('focus');h.assertClosed()
})
test('malformed report with same advertised digest resets disclosure rather than exposing raw detail',async t=>{
 const h=harness(t);await h.start();h.open();h.inputs.push(changed(b=>b.document.searches[0].shown=999));await h.tick(8000);h.assertCleared();assert.equal(h.rootState().openKey,null);h.inputs.push(reply());await h.refresh();h.assertClosed()
})
test('503 and request timeout each reset preference; explicit new read is closed',async t=>{
 const h=harness(t);await h.start();h.open();h.inputs.push(reply(body,503));await h.tick(8000);h.assertCleared();assert.equal(h.rootState().openKey,null);h.inputs.push(reply());await h.refresh();h.assertClosed();h.open();const p=deferred();h.inputs.push(p.promise);await h.tick(8000);h.assertCleared();await h.tick(8000);assert.equal(h.rootState().openKey,null);p.resolve(reply());await flush();h.assertCleared();h.inputs.push(reply());await h.refresh();h.assertClosed()
})
test('explicit close remains closed across recheck and stale click from a prior ready is ignored',async t=>{
 const h=harness(t);await h.start();h.open();h.assertOpen();h.close();h.assertClosed();const stale=h.find(h.render(),'Afficher la preuve brute').props.onClick;h.inputs.push(reply());await h.tick(8000);h.assertClosed();stale();h.assertClosed();h.open();h.assertOpen();assert.equal(h.calls.length,2)
})
