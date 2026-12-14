const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict')
function titles(path){
  const text=fs.readFileSync(path,'utf8')
  const sf=ts.createSourceFile(path,text,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX)
  assert.equal(sf.parseDiagnostics.length,0)
  const result=ts.transpileModule(text,{fileName:path,reportDiagnostics:true,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext,jsx:ts.JsxEmit.ReactJSX}})
  assert.equal(result.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0)
  const names=[]
  function visit(n){if(ts.isCallExpression(n)&&ts.isIdentifier(n.expression)&&n.expression.text==='it'&&n.arguments.length&&ts.isStringLiteral(n.arguments[0]))names.push(n.arguments[0].text);ts.forEachChild(n,visit)}
  visit(sf);console.log(JSON.stringify({pid:process.pid,path,bytes:Buffer.byteLength(text),syntax:'PASS',titles:names}));return names
}
const parent=titles('native-catch-parent.tsx'),candidate=titles('m05-consultation-view.test.tsx');assert.equal(parent.length,8);assert.deepEqual(candidate,parent);console.log('PASS_EXACT_EIGHT_NATIVE_TITLES_PRESERVED_NOT_EXECUTED')
