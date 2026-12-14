const ts=require(process.env.TS_MODULE||'typescript');const fs=require('node:fs');const crypto=require('node:crypto');const assert=require('node:assert/strict');
const file='m05-consultation-view.test.tsx';const s=fs.readFileSync(file,'utf8');
const blob=s=>{const b=Buffer.from(s);return crypto.createHash('sha1').update(`blob ${b.length}\0`).update(b).digest('hex')};
assert.equal(blob(s),'b4713f001a3715001c3dd79f4345394ec2fb15af');
const added="      (d: typeof sample) => { d.document.path = 'docs/file.md\\u202e' },\n";
assert.equal(s.split(added).length,2);const old=s.replace(added,'');assert.equal(blob(old),'8996077c54544b73ac43e804fa50bc0c212f8bd9');
function ast(text){const f=ts.createSourceFile(file,text,ts.ScriptTarget.ES2022,true,ts.ScriptKind.TSX);assert.equal(f.parseDiagnostics.length,0);const titles=[];function visit(n){if(ts.isCallExpression(n)&&ts.isIdentifier(n.expression)&&n.expression.text==='it'&&ts.isStringLiteral(n.arguments[0]))titles.push(n.arguments[0].text);ts.forEachChild(n,visit)}visit(f);return titles}
const titles=ast(s);assert.deepEqual(titles,ast(old));assert.equal(titles.length,8);
const result=ts.transpileModule(s,{fileName:file,reportDiagnostics:true,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022,strict:true}});assert.deepEqual(result.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error),[]);
console.log(`PID=${process.pid} Node=${process.version} TS=${ts.version} source=${blob(s)} parent=${blob(old)} AST=PASS syntax=PASS tests=${titles.length}`);console.log(titles.join('\n'));console.log('Native execution=NON_EXECUTED; no module resolution/typecheck/DOM/Safari');
