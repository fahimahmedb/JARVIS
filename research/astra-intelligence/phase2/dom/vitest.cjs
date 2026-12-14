// Run with cwd=phase2, copy of this script next to disposable node_modules,
// and a path to the exact Hermes source. No launch, runtime or network.
const {execFileSync} = require('node:child_process')
const {writeFileSync,readFileSync,mkdtempSync,rmSync,mkdirSync} = require('node:fs')
const {join,resolve,dirname} = require('node:path')
const {createHash}=require('node:crypto')
const strict = require('node:assert/strict')
const get = ref => execFileSync('git',['--no-lazy-fetch','show',ref])
const tree = 'fb89b5c9115cdb3f7eb2195554c4b9a6e6983d03:evidence/lot-09/m05-native-terminal-boundary-20261213/'
const tmp = mkdtempSync(join(__dirname,'vitest-'))
const src = 'apps/desktop/src'
const shell = join(src,'app/shell')
const file = 'm05-consultation-view.test.tsx'
const diff = resolve('patches/m05-dom.diff')
const run = (command,args,cwd=tmp) => execFileSync(command,args,{cwd,stdio:'inherit'})
const local = (f,content) => {
  mkdirSync(dirname(join(tmp,f)),{recursive:true})
  writeFileSync(join(tmp,f),content)
}
const blob = b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')
const upstream = resolve(process.argv[2])
const hermes = (name,expected) => {
  const b = readFileSync(join(upstream,name))
  strict.equal(blob(b),expected)
  return b
}
try {
  const manifest = JSON.parse(hermes('apps/desktop/package.json','7bf60de0f82d0e05efa21b707a55802e05284ed9'))
  const deps = {...manifest.dependencies, ...manifest.devDependencies}
  for(const [name,v] of Object.entries(require('./package.json').dependencies)){
    if(name!=='linkedom'){
      strict.equal(v,deps[name])
      strict.equal(JSON.parse(readFileSync(join(__dirname,'node_modules',name,'package.json'))).version,v)
    }
  }
  const patch = get(tree+'m05-native-consultation-source-overlay.patch')
  const pins = JSON.parse(readFileSync('evidence/connect.json')).M05
  strict.equal(blob(patch), pins.overlay)
  execFileSync('git',['apply','--no-index','--include='+shell+'/*','-'],{input:patch,cwd:tmp})
  for (const [k,pin] of Object.entries(pins.shell_only))
    strict.equal(blob(readFileSync(join(tmp,shell,k))), pin)
  for(const [name,pin] of [
    ['components/ui/button.tsx','10b947df712d1278c4be6e87b250586e5161a38b'],
    ['lib/utils.ts','d32b0fe652e3a7129dd9a4a2fb82bfbb6faad449']
  ]) local(join(src,name),hermes(join(src,name),pin))
  // Slot and Loader are outside the tested control flow (asChild/loading false).
  // Fail rather than imitate either if the view ever requests them.
  local(join(src,'lib/icons.ts'),"export function Loader2(){throw Error('unexpected Loader2')}")
  local('unused.ts',"export const Slot={get Root(){throw Error('unexpected Slot')}}")
  local(join(src,'styles.css'),'')
  local(join(src,'app/redesign/tokens/index.css'),'')
  local('vitest.config.mjs', "import {resolve} from 'node:path';export default {resolve:{alias:{'@':resolve('apps/desktop/src'),'radix-ui':resolve('unused.ts')}},test:{environment:'jsdom'}}")
  const dir=join(tmp,shell)
  run('git',['apply','--no-index','--check',diff],dir)
  run('git',['apply','--no-index',diff],dir)
  try {
    strict.equal(blob(readFileSync(join(dir,file))),pins.with_tests)
    run(process.execPath,[join(__dirname,'node_modules/vitest/vitest.mjs'),'run','--maxWorkers=1',file])
  } finally {
    run('git',['apply','--no-index','-R',diff],dir)
    strict.equal(blob(readFileSync(join(dir,file))),pins.shell_only[file])
    console.log('Reversal byte-identical | real Button, cn | no CSS, fetch double, unused Slot/Loader blocked')
  }
} finally {rmSync(tmp,{recursive:true,force:true})}
