import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { summarizeProjection } from './m05-consultation-summary.ts'
const require = createRequire(import.meta.url)
const ts = require('typescript')
const exact = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const snapshot = d => ({ scope:['owned','p1','t1'], document:d, document_sha256:'b'.repeat(64), status:{source:'PINNED_CLOSED_DEV',captured_at:1760000000,observed_at:1760000001,source_sha256:'a'.repeat(64),fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'ABSENT_OBSERVED',raw_tasks:[['a','done',1,null,null]]} })
const orig = readFileSync(new URL('./original-view.tsx', import.meta.url),'utf8')
const candidate = readFileSync(new URL('./m05-consultation-view.tsx', import.meta.url),'utf8')
const subject = process.env.M05_SUBJECT === 'original' ? orig : candidate
// Compile the actual TSX. This intentionally uses a JSX tree and hook double,
// not React, a browser, a DOM or a network. It exercises only Details render logic.
function renderHarness(source) {
 let state=false, stateWrites=0
 const fragment=Symbol('Fragment'),button=Symbol('Button')
 const jsx=(type,props,key)=>({type,props,key})
 const result=ts.transpileModule(source+'\nexport { Details };\n',{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,strict:true},reportDiagnostics:true,fileName:'m05-consultation-view.tsx'})
 assert.deepEqual(result.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error),[])
 const exports={}
 vm.runInNewContext(result.outputText,{exports,require(name){
  switch(name){
   case 'react/jsx-runtime':return {jsx,jsxs:jsx,Fragment:fragment}
   case 'react':return {useState(initial){assert.equal(initial,false);return [state,next=>{stateWrites++;state=next(state)}]}}
   case 'react-dom/client':return {createRoot(){throw Error('mount not permitted in witness')}}
   case '../../components/ui/button':return {Button:button}
   case './m05-consultation-core':return {createConsultationReader(){throw Error('reader not permitted in witness')}}
   case './m05-consultation-summary':return {summarizeProjection}
   case '../../styles.css':case '../redesign/tokens/index.css':return {}
   default:throw Error('unexpected import '+name)
  }
 }},{filename:'compiled-view-witness.js'})
 function nodes(v){if(v===null||v===undefined||typeof v==='boolean')return [];if(Array.isArray(v))return v.flatMap(nodes);if(typeof v!=='object')return [v];if(typeof v.type==='function')return nodes(v.type(v.props));return [v,...nodes(v.props.children)]}
 return { render(d=exact){return nodes(exports.Details({snapshot:snapshot(d)}))},button,stateWrites:()=>stateWrites }
}
const labelled=(nodes,label)=>nodes.filter(x=>x?.props?.['aria-label']===label)
const texts=nodes=>nodes.filter(x=>['string','number'].includes(typeof x)).join(' ')
const raw='Projection complète reçue'
const summary='Synthèse documentaire'
test('closed detail is not in the JSX tree and summary exposes limits',()=>{
 const h=renderHarness(subject);const n=h.render();assert.equal(labelled(n,raw).length,0);assert.equal(labelled(n,summary).length,1);const t=texts(n);assert.ok(t.includes('Résultat métier : UNKNOWN'));assert.ok(t.includes('PASS_FIXTURE'));assert.ok(t.includes('BLOCK_LATE'));assert.ok(t.includes('ABSENT'));assert.ok(t.includes('achèvement vérifié : UNKNOWN'));assert.ok(t.includes('ne prouve pas une absence de fait'))
})
test('local toggle opens the exact raw proof, then removes it; no mount or reader',()=>{
 const h=renderHarness(candidate);let n=h.render();let b=n.find(x=>x?.type===h.button);assert.equal(b.props.type,'button');assert.equal(b.props['aria-expanded'],false);b.props.onClick();n=h.render();assert.equal(h.stateWrites(),1);assert.equal(n.find(x=>x?.type===h.button).props['aria-expanded'],true);assert.deepEqual(JSON.parse(labelled(n,raw)[0].props.children),exact);const t=texts(n);assert.ok(t.includes(exact.commit));assert.ok(t.includes(exact.source_blob));n.find(x=>x?.type===h.button).props.onClick();assert.equal(labelled(h.render(),raw).length,0);assert.equal(h.stateWrites(),2)
})
test('malformed report cannot display counts or raw proof, even if previously opened',()=>{
 const h=renderHarness(candidate);h.render().find(x=>x?.type===h.button).props.onClick();const d=structuredClone(exact);d.searches[0].shown=999;const n=h.render(d);assert.equal(labelled(n,raw).length,0);assert.equal(labelled(n,summary).length,0);assert.equal(n.filter(x=>x?.type===h.button).length,0);assert.ok(texts(n).includes('couverture et résultat UNKNOWN'))
})
test('hostile literal is a text child, never a raw HTML property or link',()=>{
 const h=renderHarness(candidate);const d=structuredClone(exact);d.searches[0].query='<img src=x onerror=alert(1)>';const n=h.render(d);assert.ok(n.includes(d.searches[0].query));assert.ok(n.every(x=>!x?.props||(!Object.hasOwn(x.props,'dangerouslySetInnerHTML')&&!Object.hasOwn(x.props,'href'))))
})
test('existing consultation lifecycle and mount unchanged byte for byte',()=>{
 const suffix=s=>s.slice(s.indexOf('function Consultation() {'));assert.equal(suffix(candidate),suffix(orig))
})
