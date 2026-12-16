import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {summarizeProjection,canDiscloseProjection} from './parser.ts'
import {mutations} from './mutations.ts'
const fixture=JSON.parse(readFileSync(new URL('./fixture.json',import.meta.url),'utf8'))
assert.equal(mutations.length,19)
assert.equal(summarizeProjection(fixture).kind,'reported')
assert.equal(canDiscloseProjection(fixture),true)
console.log('positive: reported + disclose PASS')
let count=0
for(const [i,mutate] of mutations.entries()){
  const sample={document:structuredClone(fixture)}
  mutate(sample)
  const summary=summarizeProjection(sample.document).kind
  const disclose=canDiscloseProjection(sample.document)
  const ok=summary==='unknown' && disclose===false
  console.log(`native negative ${i+1}: ${summary}, disclose=${disclose}: ${ok?'PASS':'FAIL'}`)
  if(ok) count++
}
console.log(`negative: ${count}/${mutations.length}`)
assert.equal(count,mutations.length)
