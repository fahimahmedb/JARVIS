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
const body={scope:['owned','p1','t1'],environment:'SYNTHETIC_DEV_ONLY',execution:U,verified_completion:U,document:exact,document_sha256:'f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61',status:{source:'PINNED_CLOSED_DEV',scope:['owned','p1','t1'],source_sha256:'a'.repeat(64),captured_at:1760000000,observed_at:1760000001,freshness:U,fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:U,stop_barrier:U,quiescence:U,verified_completion:U}}
const reply=(status=200)=>({status,json:async()=>structuredClone(body)})
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve}}
const flush=async()=>{for(let i=0;i<32;i++)await Promise.resolve()}
// Adapted deterministic JSX/hooks witness pattern from recheck-disclosure.test.mjs.
// Real reader, summary, Node EventTarget, SHA256; synthetic fetch, hooks/JSX,
// controlled timers and document properties. No React DOM, browser or network.
function harness(t){
 t.mock.timers.enable({apis:['setTimeout']})
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto')
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{async digest(algorithm,bytes){assert.equal(algorithm,'SHA-256');return Uint8Array.from(createHash('sha256').update(bytes).digest()).buffer}}}})
 t.after(()=>Object.defineProperty(globalThis,'crypto',descriptor))
 const inputs=[],calls=[],instances=new Map(),effects=[]
 let active,seen,root
 const jsx=(type,props,key)=>({type,props,key}),fragment=Symbol('Fragment'),button=Symbol('Button')
 const slot=(init)=>{const a=active,i=a.cursor++;if(!Object.hasOwn(a.hooks,i))a.hooks[i]=typeof init==='function'?init():init;return [a,i]}
 const hooks={useState(init){const[a,i]=slot(init);return[a.hooks[i],v=>{a.hooks[i]=typeof v==='function'?v(a.hooks[i]):v}]},useRef(init){const[a,i]=slot(()=>({current:init}));return a.hooks[i]},useEffect(fn){const[a,i]=slot(()=>({pending:true}));if(a.hooks[i].pending){a.hooks[i].pending=false;effects.push(()=>{a.hooks[i].cleanup=fn()})}}}
 const win=new EventTarget(), doc=new EventTarget(), nav={onLine:true};doc.visibilityState='visible'
 win.fetch=(path,opts)=>{calls.push({path,opts});assert.equal(path,'/api/status');assert.equal(opts.method,'GET');assert.equal(opts.cache,'no-store');assert.equal(opts.credentials,'same-origin');assert.equal(opts.redirect,'error');return Promise.resolve(inputs.length?inputs.shift():reply())}
 const filename=process.env.M05_SUBJECT==='original'?'original-view.tsx':'m05-consultation-view.tsx'
 const source=readFileSync(new URL('./'+filename,import.meta.url),'utf8')
 const compiled=ts.transpileModule(source+'\nexport { Consultation };\n',{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,strict:true},reportDiagnostics:true,fileName:filename})
 assert.deepEqual(compiled.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error),[])
 const exports={}
 vm.runInNewContext(compiled.outputText,{exports,window:win,document:doc,navigator:nav,require(name){switch(name){case 'react':return hooks;case 'react/jsx-runtime':return {jsx,jsxs:jsx,Fragment:fragment};case 'react-dom/client':return {createRoot(){throw Error('real mount forbidden')}};case '../../components/ui/button':return {Button:button};case './m05-consultation-core':return {createConsultationReader};case './m05-consultation-summary':return summary;case '../../styles.css':case '../redesign/tokens/index.css':return {};default:throw Error('unexpected import '+name)}}},{filename:'compiled-lifecycle-witness.js'})
 function walk(v,path){if(v===null||v===undefined||typeof v==='boolean')return [];if(Array.isArray(v))return v.flatMap((x,i)=>walk(x,path+'/'+i));if(typeof v!=='object')return [v];if(typeof v.type==='function'){const key=path+':'+v.type.name;seen.add(key);let a=instances.get(key);if(!a){a={hooks:[],cursor:0};instances.set(key,a)}if(path==='root')root=a;a.cursor=0;const old=active;active=a;const result=v.type(v.props);active=old;return walk(result,path+'/return')}return[v,...walk(v.props.children,path+'/children')]}
 function cleanup(a){for(const x of a.hooks)if(typeof x?.cleanup==='function')x.cleanup()}
 function render(){seen=new Set();const n=walk(jsx(exports.Consultation,{}),'root');for(const[k,a]of instances)if(!seen.has(k)){cleanup(a);instances.delete(k)}return n}
 function unmount(){for(const a of instances.values())cleanup(a);instances.clear()}
 t.after(unmount)
 const label=(n,k)=>n.filter(x=>x?.props?.['aria-label']===k)
 const find=(text)=>{const b=render().find(x=>x?.type===button&&x.props.children===text);assert.ok(b,'missing button '+text);return b}
 const state=()=>root.hooks[0]
 const closed=()=>assert.equal(label(render(),'Projection complète reçue').length,0)
 const ready=()=>{assert.equal(state().view.kind,'ready');assert.equal(label(render(),'Synthèse documentaire').length,1)}
 const cleared=()=>{assert.equal(state().view.kind,'unavailable');assert.equal(label(render(),'Synthèse documentaire').length,0);closed()}
 const start=async()=>{render();while(effects.length)effects.shift()();await flush();ready();closed()}
 const event=async(name)=>{(name==='visibilitychange'?doc:win).dispatchEvent(new Event(name));await flush()}
 const refresh=async()=>{find('Actualiser').props.onClick();await flush()}
 const open=()=>{find('Afficher la preuve brute').props.onClick();assert.equal(label(render(),'Projection complète reçue').length,1)}
 const logout=async()=>{render().find(x=>x?.type==='form').props.onSubmit();await flush()}
 const tick=async(ms)=>{t.mock.timers.tick(ms);await flush()}
 const words=()=>render().filter(x=>typeof x==='string').join(' ')
 return {inputs,calls,state,start,event,refresh,open,logout,tick,ready,closed,cleared,words,unmount,doc,nav}
}
test('pagehide cannot be undone by online focus visible or manual refresh before pageshow',async t=>{
 const h=harness(t);await h.start();h.open();const p=deferred();h.inputs.push(p.promise);await h.refresh();assert.equal(h.calls.length,2)
 await h.event('pagehide');h.cleared();assert.equal(h.calls[1].opts.signal.aborted,true)
 await h.event('online');await h.event('focus');await h.event('visibilitychange');await h.refresh();assert.equal(h.calls.length,2);h.cleared()
 p.resolve(reply());await flush();await h.tick(16000);assert.equal(h.calls.length,2);h.cleared()
 await h.event('pageshow');assert.equal(h.calls.length,3);h.ready();h.closed()
})
test('blur cannot be undone by online visible pageshow or manual refresh before focus',async t=>{
 const h=harness(t);await h.start();h.open();await h.event('blur');h.cleared()
 await h.event('online');await h.event('visibilitychange');await h.event('pageshow');await h.refresh();assert.equal(h.calls.length,1);h.cleared()
 await h.tick(16000);assert.equal(h.calls.length,1)
 await h.event('focus');assert.equal(h.calls.length,2);h.ready();h.closed()
})
test('both lifecycle suspensions must be released in either event order',async t=>{
 const h=harness(t);await h.start();await h.event('blur');await h.event('pagehide');h.cleared()
 await h.event('pageshow');assert.equal(h.calls.length,1);h.cleared();await h.event('focus');assert.equal(h.calls.length,2);h.ready()
 await h.event('pagehide');await h.event('blur');await h.event('focus');assert.equal(h.calls.length,2);h.cleared();await h.event('pageshow');assert.equal(h.calls.length,3);h.ready()
})
test('foreground restoration still requires visible and online',async t=>{
 const h=harness(t);await h.start();await h.event('pagehide');h.doc.visibilityState='hidden';h.nav.onLine=false
 await h.event('pageshow');await h.event('focus');assert.equal(h.calls.length,1);h.cleared()
 h.nav.onLine=true;await h.event('online');assert.equal(h.calls.length,1);h.cleared()
 h.doc.visibilityState='visible';await h.event('visibilitychange');assert.equal(h.calls.length,2);h.ready()
 h.nav.onLine=false;await h.event('offline');h.cleared();h.nav.onLine=true;await h.event('online');assert.equal(h.calls.length,3);h.ready()
})
test('logout remains terminal for all foreground signals and periodic reads',async t=>{
 const h=harness(t);await h.start();h.open();await h.logout();h.cleared()
 for(const name of ['pagehide','blur','pageshow','focus','online','visibilitychange'])await h.event(name)
 await h.refresh();await h.tick(16000);assert.equal(h.calls.length,1);h.cleared()
})
test('periodic reads resume only after the actual paired foreground event',async t=>{
 const h=harness(t);await h.start();await h.event('blur');await h.event('online');await h.tick(16000);assert.equal(h.calls.length,1);h.cleared()
 await h.event('focus');h.ready();await h.tick(7999);assert.equal(h.calls.length,2);await h.tick(1);assert.equal(h.calls.length,3);h.ready()
 await h.event('pagehide');await h.event('visibilitychange');await h.tick(16000);assert.equal(h.calls.length,3);h.cleared()
})
test('signed-out and unavailable copy describes display, not memory erasure',async t=>{
 const h=harness(t);await h.start();h.inputs.push(reply(401));await h.refresh();assert.equal(h.state().view.kind,'signed-out');assert.ok(h.words().includes('Session non valide — aucune donnée affichée.'));assert.ok(!h.words().includes('aucune donnée conservée'))
 h.inputs.push(reply(503));await h.refresh();h.cleared();assert.ok(h.words().includes('Source indisponible — état UNKNOWN, aucune donnée affichée.'))
})
test('unmount detaches paired lifecycle listeners and cancels periodic read',async t=>{
 const h=harness(t);await h.start();h.unmount();for(const name of ['pagehide','blur','pageshow','focus','online','visibilitychange'])await h.event(name);await h.tick(16000);assert.equal(h.calls.length,1)
})
test('resume burst shares the pending read without aborting or adding GETs',async t=>{
 const h=harness(t);await h.start();h.open();await h.event('blur');const p=deferred();h.inputs.push(p.promise);await h.event('focus');assert.equal(h.calls.length,2)
 await h.event('online');await h.event('visibilitychange');await h.event('pageshow');assert.equal(h.calls.length,2);assert.equal(h.calls[1].opts.signal.aborted,false);assert.equal(h.state().view.kind,'loading');h.closed()
 p.resolve(reply());await flush();h.ready();h.closed();assert.equal(h.calls.length,2)
})
test('resume burst cannot extend the original eight second request deadline',async t=>{
 const h=harness(t);await h.start();await h.event('blur');const p=deferred();h.inputs.push(p.promise);await h.event('focus');await h.tick(7000)
 await h.event('online');await h.event('visibilitychange');await h.event('focus');assert.equal(h.calls.length,2);await h.tick(999);assert.equal(h.state().view.kind,'loading');await h.tick(1);h.cleared();assert.equal(h.calls[1].opts.signal.aborted,true)
 p.resolve(reply());await flush();await h.tick(16000);assert.equal(h.calls.length,2);h.cleared()
})
test('resume during periodic pending read shares it but manual refresh still supersedes',async t=>{
 const h=harness(t);await h.start();h.open();const p=deferred();h.inputs.push(p.promise);await h.tick(8000);assert.equal(h.calls.length,2)
 await h.event('focus');await h.event('online');assert.equal(h.calls.length,2);assert.equal(h.calls[1].opts.signal.aborted,false)
 h.inputs.push(reply(401));await h.refresh();assert.equal(h.calls.length,3);assert.equal(h.calls[1].opts.signal.aborted,true);assert.equal(h.state().view.kind,'signed-out')
 p.resolve(reply());await flush();await h.tick(16000);assert.equal(h.calls.length,3);assert.equal(h.state().view.kind,'signed-out');h.closed()
})
test('suspension aborts shared read and corresponding resume does not wait for old promise',async t=>{
 const h=harness(t);await h.start();await h.event('blur');const p=deferred();h.inputs.push(p.promise);await h.event('focus');await h.event('online');assert.equal(h.calls.length,2)
 await h.event('pagehide');h.cleared();assert.equal(h.calls[1].opts.signal.aborted,true);await h.event('pageshow');assert.equal(h.calls.length,3);h.ready();h.closed()
 p.resolve(reply(401));await flush();h.ready();assert.equal(h.calls.length,3)
})
test('resume burst cannot discard a pending 401 or cause periodic retry after it',async t=>{
 const h=harness(t);await h.start();await h.event('blur');const p=deferred();h.inputs.push(p.promise);await h.event('focus');await h.event('online');await h.event('visibilitychange');assert.equal(h.calls.length,2)
 p.resolve(reply(401));await flush();assert.equal(h.state().view.kind,'signed-out');h.closed();await h.tick(16000);assert.equal(h.calls.length,2)
})

test('expired same proof clears disclosure and requires a fresh deliberate open',async t=>{
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,'performance');let now=0
 Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>now}})
 t.after(()=>Object.defineProperty(globalThis,'performance',descriptor))
 const h=harness(t);await h.start();h.open();const p=deferred();h.inputs.push(p.promise)
 await h.refresh();assert.equal(h.state().view.kind,'loading');h.closed();assert.equal(h.calls.length,2)
 now=8000;p.resolve(reply());await flush();h.cleared();assert.equal(h.calls[1].opts.signal.aborted,true)
 await h.tick(16000);assert.equal(h.calls.length,2);h.cleared()
 h.inputs.push(reply());await h.refresh();h.ready();h.closed();h.open();assert.equal(h.calls.length,3)
})
