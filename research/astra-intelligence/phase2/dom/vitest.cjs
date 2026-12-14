// Patch only an expendable copy. Invoke with cwd set to phase2.
const {execFileSync} = require('node:child_process')
const {writeFileSync,readFileSync,mkdtempSync,rmSync} = require('node:fs')
const {join,resolve} = require('node:path')
const strict = require('node:assert/strict')
const get = ref => execFileSync('git',['show',ref],{encoding:'utf8'})
const tree = 'c7fb8a25d051887cf08191c817a42bfc5a8bf65f:evidence/lot-09/m05-native-terminal-boundary-20261213/'
const tmp = mkdtempSync(join(__dirname,'vitest-'))
const file = 'm05-consultation-view.test.tsx'
const diff = resolve('patches/m05-dom.diff')
const run = (command,args) => execFileSync(command,args,{cwd:tmp,stdio:'inherit'})
const local = (f,content) => writeFileSync(join(tmp,f),content)
try {
  const patch=get(tree+'renderer_consultation.patch')
  const base=get(tree+file)
  local(file,base)
  for(const name of ['m05-consultation-core.ts','m05-consultation-view.tsx']){
    const source=patch.split('diff --git a/apps/desktop/src/app/shell/'+name+' ')[1].split('diff --git ')[0]
      .split('\n').filter(l=>l.startsWith('+')&&!l.startsWith('+++')).map(l=>l.slice(1)).join('\n')
    local(name,source.replace(/^import .*\.css'$/gm,'').replace(/^import \{ Button \} .*$/m,"const Button = 'button'"))
  }
  local('m05-consultation-projection.fixture.json', get('680394a40a6f242ab995309318b05d0f6aabb7cd:evidence/oracle/m04/relay-r3c-document-20261213/consultation-projection.json'))
  local('vitest.config.mjs',"export default {esbuild:{jsx:'automatic'},test:{environment:'jsdom'}}")
  run('git',['apply','--no-index','--check',diff])
  run('git',['apply','--no-index',diff])
  try {
    run(process.execPath,[join(__dirname,'node_modules/vitest/vitest.mjs'),'run','--maxWorkers=1','--minWorkers=1',file])
  } finally {
    run('git',['apply','--no-index','-R',diff])
    strict.equal(readFileSync(join(tmp,file),'utf8'),base)
    console.log('Reversal byte-identical')
  }
} finally {rmSync(tmp,{recursive:true,force:true})}
