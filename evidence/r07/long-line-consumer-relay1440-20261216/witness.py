"""Independent consumer seam; no replay of M04's four rotation assertions."""
import ast,hashlib,json,pathlib,subprocess,sys
from jarvis.memory import DocumentGrant,pinned_document_from_bytes
from jarvis.hermes_document import document_result,_checked_projection
pins={"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601","jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56","jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a","m04-fixture.py.txt":"a83dca514107e3e00c2cd5863865fbf734089716","m05-consultation-summary.ts":"920e255b6fe025a6c6880050775bdf6d9957e330"}
def blob(b): return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
for p,h in pins.items(): assert blob(pathlib.Path(p).read_bytes())==h,p
# Only extract the pure literal fixture assignment; never execute M04 witness/test.
tree=ast.parse(pathlib.Path("m04-fixture.py.txt").read_text())
line_node=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="lines" for t in n.targets))
ns={"__builtins__":{}}
exec(compile(ast.Module(body=[line_node],type_ignores=[]),"<fixture-only>","exec"),ns)
lines=ns["lines"]; data="\n".join(lines).encode()
grant=DocumentGrant("fixture","a"*40,(("long.txt",blob(data)),))
doc=pinned_document_from_bytes(grant,"long.txt",blob(data),data)
queries=["ALPHA","BETA","GAMMA","DELTA"]
args={"path":"long.txt","commit":grant.commit,"find_many":queries}
projection=document_result(grant,args,lambda g,p:doc,lambda:True)
wire=_checked_projection(grant,args,projection)
assert json.loads(wire)==projection
pathlib.Path("projection.json").write_text(wire,encoding="utf-8")
expected=[]
for q in queries:
 matches=[(i,line,line.index(q)) for i,line in enumerate(lines,1) if q in line]
 shown=matches[-3:]
 truncated=sum(1 for i,line,col in shown if max(0,col-60)>0 or max(0,col-60)+240<len(line))
 expected.append(dict(query=q,matchingLines=len(matches),shown=len(shown),omitted=len(matches)-len(shown),truncated=truncated))
pathlib.Path("expected.json").write_text(json.dumps(expected))
print("SOURCE_PINS",len(pins),"WIRE_SHA256",hashlib.sha256(wire.encode()).hexdigest(),"BYTES",len(data),flush=True)
node=r"""
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {summarizeProjection,canDiscloseProjection} from './m05-consultation-summary.ts'
const d=JSON.parse(readFileSync('projection.json','utf8')), expected=JSON.parse(readFileSync('expected.json','utf8'))
const summary=summarizeProjection(d)
assert.equal(summary.kind,'reported')
assert.deepEqual(summary.searches,expected)
assert.ok(summary.searches.every(q=>q.omitted===1&&q.truncated===3))
console.log('PASS 1 actual long-line projection preserves per-query omissions and truncated excerpts')
assert.deepEqual([summary.controllerCoverage,summary.modelCoverage,summary.modelReceipt,summary.ownerReading,summary.businessVerdict],['COMPLETE_VERIFIED','EXCERPTS_ONLY','UNKNOWN','UNKNOWN','UNKNOWN'])
assert.equal(canDiscloseProjection(d),true)
console.log('PASS 2 reported coverage remains distinct from reading and verdict')
const bad=structuredClone(d)
const hit=bad.searches[0].matches[0]
hit.start_byte++;hit.end_byte++
assert.equal(summarizeProjection(bad).kind,'unknown')
assert.equal(canDiscloseProjection(bad),false)
console.log('PASS 3 same-length contradictory coordinate refused at actual consumer')
"""
pathlib.Path("consumer.mjs").write_text(node)
subprocess.run(["/usr/local/bin/node","--experimental-strip-types","consumer.mjs"],check=True,timeout=20)
print("RESULT=PASS_SCOPE_R07_LONG_LINE_CONSUMER_3_OF_3",flush=True)
