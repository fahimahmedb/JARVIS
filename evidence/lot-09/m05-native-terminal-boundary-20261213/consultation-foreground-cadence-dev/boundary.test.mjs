import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {createRequire} from 'node:module'
import vm from 'node:vm'
import {createConsultationReader} from './m05-consultation-core.ts'
import * as summary from './m05-consultation-summary.ts'
const ts=createRequire(import.meta.url)('typescript')
const exact=JSON.parse(readFileSync(new URL('./fixture.json',import.meta.url),'utf8'))
const U='UNKNOWN', sha=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex')
const body={scope:['owned','p1','t1'],environment:'SYNTHETIC_DEV_ONLY',execution:U,verified_completion:U,document:exact,document_sha256:'f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61',status:{source:'PINNED_CLOSED_DEV',scope:['owned','p1','t1'],source_sha256:'a'.repeat(64),captured_at:1760000000,observed_at:1760000001,freshness:U,fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[],execution:U,stop_barrier:U,quiescence:U,verified_completion:U}}
const reply=(b=body,status=200)=>({status,json:async()=>structuredClone(b)})
const altered=f=>{const b=structuredClone(body);f(b);return b}
const start=()=>({view:{kind:'unavailable'},openKey:null})
function readerHarness(t,inputs){let p=start();const calls=[];const reader=createConsultationReader(async (url,options)=>{calls.push(url);assert.equal(url,'/api/status');assert.equal(options.method,'GET');assert.equal(options.cache,'no-store');assert.ok(inputs.length);return inputs.shift()},v=>{p=summary.receiveConsultation(p,v)});t.after(()=>reader.dispose());return {reader,calls,get:()=>p,open:()=>{p=summary.toggleProof(p,p.view)},visible:()=>summary.isProofOpen(p)}}
// Compiled actual TSX Details, stateless JSX/React import double, no browser/DOM.
function renderDetails(snapshot,detailOpen=true){
 const src=readFileSync(new URL('./m05-consultation-view.tsx',import.meta.url),'utf8')
 const compiled=ts.transpileModule(src+'\nexport { Details };\n',{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,strict:true},reportDiagnostics:true,fileName:'m05-consultation-view.tsx'})
 assert.deepEqual(compiled.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error),[])
 const exports={},jsx=(type,props,key)=>({type,props,key}),button=Symbol('Button')
 vm.runInNewContext(compiled.outputText,{exports,require(name){switch(name){case 'react/jsx-runtime':return {jsx,jsxs:jsx,Fragment:Symbol('Fragment')};case 'react':return {};case 'react-dom/client':return {createRoot(){throw Error('mount not allowed')}};case '../../components/ui/button':return {Button:button};case './m05-consultation-core':return {createConsultationReader};case './m05-consultation-summary':return summary;case '../../styles.css':case '../redesign/tokens/index.css':return {};default:throw Error('unexpected import '+name)}}})
 function walk(v){if(v===null||v===undefined||typeof v==='boolean')return [];if(Array.isArray(v))return v.flatMap(walk);if(typeof v!=='object')return [v];if(typeof v.type==='function')return walk(v.type(v.props));return [v,...walk(v.props.children)]}
 const n=walk(exports.Details({snapshot,detailOpen,onToggle(){throw Error('no event permitted')}}))
 return {nodes:n,words:n.filter(x=>['string','number'].includes(typeof x)).join(' '),buttons:n.filter(x=>x?.type===button),raw:n.filter(x=>x?.props?.['aria-label']==='Projection complète reçue')}
}
test('D02: projection produced is not proof of receipt by model or reading by owner',()=>{
 const s=summary.summarizeProjection(exact);assert.equal(s.kind,'reported');assert.equal(s.modelCoverage,'EXCERPTS_ONLY');assert.equal(s.businessVerdict,U)
 const v=renderDetails(body,false)
 assert.ok(!v.words.includes('Le modèle ne reçoit que les extraits retournés'))
 assert.ok(v.words.replace(/\s+/g,' ').includes('Réception effective par le modèle : UNKNOWN'))
 assert.ok(v.words.includes('Lecture par le propriétaire : non attestée par cette vue'))
 assert.equal(s.modelReceipt,U)
 assert.equal(s.ownerReading,U)
})
test('same advertised pins but changed valid received text cannot reopen detail automatically',async t=>{
 const b=altered(x=>{x.document.searches[0].matches[0].excerpt='different but structurally valid'})
 const h=readerHarness(t,[reply(),reply(b)]);await h.reader.refresh();h.open();assert.equal(h.visible(),true);await h.reader.refresh();assert.equal(h.visible(),false)
 assert.equal(h.get().view.documentFingerprint,sha(b.document));h.open();assert.equal(h.visible(),true)
})
test('unknown extra raw capture fields are not exposed even with a requested open detail',()=>{
 for(const f of [d=>d.raw_outbound_body='EVAL_ONLY_SENTINEL',d=>d.searches[0].debug='EVAL_ONLY_SENTINEL',d=>d.searches[0].matches[0].oracle='EVAL_ONLY_SENTINEL']){
  const b=altered(x=>f(x.document));const v=renderDetails(b,true);assert.ok(!v.words.includes('EVAL_ONLY_SENTINEL'));assert.equal(v.raw.length,0);assert.equal(v.buttons.length,0);assert.ok(v.words.includes('Détail indisponible'))
  assert.equal(summary.canDiscloseProjection(b.document),false)
 }
})
test('exact known fixture still renders exact JSON, reported literal counts and unknown result',()=>{
 const v=renderDetails(body,true);assert.equal(v.raw.length,1);assert.deepEqual(JSON.parse(v.raw[0].props.children),exact);assert.ok(v.words.includes('Résultat métier : UNKNOWN'));assert.ok(v.words.includes('BLOCK_LATE'));assert.equal(summary.canDiscloseProjection(exact),true)
})
test('continuous identical decoded content reopens only a deliberately opened proof',async t=>{
 const h=readerHarness(t,[reply(),reply(),reply()]);await h.reader.refresh();assert.equal(h.get().view.documentFingerprint,sha(exact));assert.equal(h.visible(),false);h.open();await h.reader.refresh();assert.equal(h.visible(),true);h.open();await h.reader.refresh();assert.equal(h.visible(),false)
})
test('local fingerprint missing permits explicit open of current view but no reopening',async t=>{
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto');Object.defineProperty(globalThis,'crypto',{configurable:true,value:undefined});t.after(()=>Object.defineProperty(globalThis,'crypto',descriptor));
 const h=readerHarness(t,[reply(),reply()]);await h.reader.refresh();assert.equal(h.get().view.documentFingerprint,null);h.open();assert.equal(h.visible(),true);await h.reader.refresh();assert.equal(h.visible(),false)
})
test('caller supplied digest field cannot substitute for fingerprint of decoded content',async t=>{
 const b=altered(x=>{x.documentFingerprint='0'.repeat(64);x.document.searches[0].matches[0].excerpt='changed'});const h=readerHarness(t,[reply(b)]);await h.reader.refresh();assert.equal(h.get().view.documentFingerprint,sha(b.document));assert.notEqual(h.get().view.documentFingerprint,b.documentFingerprint)
})
test('suspend during actual asynchronous digest cannot publish late ready',async t=>{
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto');let finish,entered;const started=new Promise(r=>entered=r);Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest(){entered();return new Promise(r=>finish=r)}}}});t.after(()=>Object.defineProperty(globalThis,'crypto',descriptor));
 const h=readerHarness(t,[reply()]);const pending=h.reader.refresh();await started;h.reader.suspend();finish(new Uint8Array(32).buffer);await pending;assert.equal(h.get().view.kind,'unavailable');assert.equal(h.get().openKey,null)
})
test('unknown fields reset prior preference and cannot open raw via stale or manual toggle',async t=>{
 const b=altered(x=>{x.document.capture='EVAL_ONLY_SENTINEL'});const h=readerHarness(t,[reply(),reply(b),reply()]);await h.reader.refresh();h.open();assert.equal(h.visible(),true);await h.reader.refresh();assert.equal(h.visible(),false);h.open();assert.equal(h.visible(),false);await h.reader.refresh();assert.equal(h.visible(),false)
})
test('body fingerprint is not claimed to authenticate source or model delivery',()=>{
 const b=altered(x=>{x.document.model_receipt='PASS';x.document.owner_reading='PASS'});const s=summary.summarizeProjection(b.document);assert.equal(s.kind,'reported');assert.equal(s.modelReceipt,U);assert.equal(s.ownerReading,U);assert.equal(s.businessVerdict,U)
})
