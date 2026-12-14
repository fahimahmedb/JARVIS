// Run from a disposable copy with lockfile dependencies. No service or browser.
const {execFileSync} = require('node:child_process')
const {createHash} = require('node:crypto')
const {writeFileSync, mkdtempSync, rmSync} = require('node:fs')
const {join} = require('node:path')
const strict = require('node:assert/strict')
const ts = require('typescript')
const {parseHTML} = require('linkedom')
const git = (...args) => execFileSync('git', ['--no-lazy-fetch',...args], {encoding:'utf8'})
const m05 = 'c7fb8a25d051887cf08191c817a42bfc5a8bf65f:evidence/lot-09/m05-native-terminal-boundary-20261213/'
const m04 = '680394a40a6f242ab995309318b05d0f6aabb7cd:evidence/oracle/m04/relay-r3c-document-20261213/'
const read = (ref, pin) => {
  strict.equal(git('rev-parse',ref).trim(), pin)
  return git('show',ref)
}
const patch = read(m05+'renderer_consultation.patch','b3c9ac682a6379be56ad80c2e9916e29348710ad')
const tests = read(m05+'m05-consultation-view.test.tsx','1c82e25de821b0bf2d18583c82b6eb4eaf84875a')
const fixture = git('show',m04+'consultation-projection.json')
const sha = bytes => createHash('sha256').update(bytes).digest('hex')
strict.equal(sha(fixture),'f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61')
const projection = JSON.parse(fixture)
const sample = Function('projection', tests.slice(tests.indexOf('const sample ='),tests.indexOf('const reply ='))+';return sample')(projection)
const tmp = mkdtempSync(join(__dirname,'view-'))
function extract(name, lines) {
  const part = patch.split('diff --git a/apps/desktop/src/app/shell/'+name+' ')[1].split('diff --git ')[0]
  const source = part.split('\n').filter(l=>l.startsWith('+')&&!l.startsWith('+++')).map(l=>l.slice(1))
  strict.equal(source.length, lines)
  return source.join('\n')
}
function build(name, source) {
  const js = ts.transpileModule(source,{fileName:name,compilerOptions:{
    jsx: ts.JsxEmit.ReactJSX, module:ts.ModuleKind.CommonJS, target:ts.ScriptTarget.ES2022
  }}).outputText
  writeFileSync(join(tmp,name.split('.')[0]+'.js'),js)
}
async function run(){
  build('m05-consultation-core.ts',extract('m05-consultation-core.ts',105))
  // Only dependencies unavailable here are CSS and the native Button.
  build('m05-consultation-view.tsx',extract('m05-consultation-view.tsx',112)
    .replace(/^import .*\.css'$/gm,'').replace(/^import \{ Button \} .*$/m,"const Button = 'button'"))
  const {window} = parseHTML('<html><body></body></html>')
  global.window=window
  global.document=window.document
  document.visibilityState='visible'
  global.IS_REACT_ACT_ENVIRONMENT=true
  const {act}=require('react')
  const client=require('react-dom/client')
  const create=client.createRoot
  let root
  client.createRoot=(...args)=>root=create(...args)
  const {mountConsultation}=require(join(tmp,'m05-consultation-view.js'))
  async function render(snapshot) {
    document.body.innerHTML='<div id="root"></div>'
    let calls=0
    global.fetch=async(path,opts)=>{
      strict.equal(path,'/api/status')
      strict.equal(opts.method,'GET')
      calls++
      return {status:200,json:async()=>structuredClone(snapshot)}
    }
    await act(async()=>mountConsultation())
    strict.equal(calls,1)
    const pre=document.querySelector('pre')
    const all=document.body.textContent
    if (snapshot.verified_completion==='UNKNOWN') {
      strict.deepEqual(JSON.parse(pre.textContent),snapshot.document)
      strict.ok(all.includes('achèvement vérifié : UNKNOWN'))
      strict.ok(all.includes('EXCERPTS_ONLY'))
      strict.equal(document.querySelector('img'),null)
      strict.equal(document.querySelector('script'),null)
    } else strict.equal(pre,null)
    await act(async()=>root.unmount())
  }
  await render(sample)
  for(const excerpt of ['NOT\u2028release is approved','lot 41 | lanceur terminé avec succès\nlot 41 | enfant échoué avant contrôle','<img src=x> <script>test</script>']){
    const s=structuredClone(sample)
    s.document.searches[0].matches[0].excerpt=excerpt
    s.document_sha256=sha(JSON.stringify(s.document))
    await render(s)
  }
  await render({...sample,verified_completion:'DONE'})
  const views=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-I','-B','connect.py','--views']))
  const pins=JSON.parse(require('node:fs').readFileSync('evidence/connect.json')).M04_M05_wires
  strict.equal(views.length,10)
  strict.deepEqual(views.map(x=>x.key),Object.keys(pins))
  for (const {key,wire,sha256} of views) {
    strict.equal(sha(wire),pins[key])
    strict.equal(sha256,pins[key])
    await render({...sample,document:JSON.parse(wire),document_sha256:sha256})
  }
  console.log('M04 find_many -> M05 | 10/10 | D01-D08 exact projections and two alternative lookups, byte-checked')
  console.log('M05 React + linkedom | 5/5 DOM | original M04, U+2028, child failure, inert markup, false DONE | no CSS, Button substitute, fetch double')
}
run().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>rmSync(tmp,{recursive:true,force:true}))
