import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base=JSON.parse(readFileSync(new URL('./fixture.json',import.meta.url),'utf8'))
const r07=JSON.parse(readFileSync(new URL('./r07-projection.json',import.meta.url),'utf8'))
const emptySearches=(source_bytes,segment_count)=>({...structuredClone(base),source_bytes,segment_count,searches:[{query:'x',matching_lines:0,shown:0,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[]}]})
test('current M05 parser rejects impossible 16,442-byte / 3-segment projection',()=>{
 const d=emptySearches(16442,3)
 const observed={summary:summarizeProjection(d).kind,raw:canDiscloseProjection(d)}
 assert.deepEqual(observed,{summary:'unknown',raw:false})
})
test('existing R07 four-segment M04 projection remains reportable and detail-disclosable',()=>{
 assert.equal(summarizeProjection(r07).kind,'reported')
 assert.equal(canDiscloseProjection(r07),true)
})
test('valid producer geometry boundaries remain accepted',()=>{
 for(const [bytes,segments] of [[1,1],[16384,1],[16385,2],[32768,2],[32766,3],[49152,3],[1048388,65],[1048576,65],[0,0]]){
  const d=emptySearches(bytes,segments)
  assert.equal(summarizeProjection(d).kind,'reported',`${bytes}/${segments}`)
  assert.equal(canDiscloseProjection(d),true,`${bytes}/${segments}`)
 }
})
test('producer-infeasible segment dimensions fail closed in summary and raw detail',()=>{
 for(const [bytes,segments] of [[16442,1],[16442,3],[16384,2],[32765,3],[32769,2],[1048387,65],[1048577,65],[0,1],[1,0]]){
  const d=emptySearches(bytes,segments)
  assert.deepEqual({summary:summarizeProjection(d).kind,raw:canDiscloseProjection(d)},{summary:'unknown',raw:false},`${bytes}/${segments}`)
 }
})
