import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const status = d => ({summary:summarizeProjection(d).kind,raw:canDiscloseProjection(d)})
const clone = d => structuredClone(d)
const selection = 'LAST_MATCHING_LINES_IN_FILE_ORDER'
const match = (line, query, start) => ({line,column:1,excerpt_start_column:1,excerpt:query,excerpt_truncated:false,start_byte:start,end_byte:start+query.length,pages:[0]})

test('exact pinned M04 fixture remains reportable and detail-disclosable', () => {
  assert.deepEqual(status(base), {summary:'reported',raw:true})
})
test('cross-query line gap rejects an impossible lower byte bound', () => {
  const d=clone(base)
  d.searches=[
    {query:'X',matching_lines:1,shown:1,omitted:0,selection,matches:[match(2,'X',100)]},
    {query:'Y',matching_lines:1,shown:1,omitted:0,selection,matches:[match(4,'Y',101)]}
  ]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
test('cross-query line gap accepts the exact minimum byte bound', () => {
  const d=clone(base)
  d.searches=[
    {query:'X',matching_lines:1,shown:1,omitted:0,selection,matches:[match(2,'X',100)]},
    {query:'Y',matching_lines:1,shown:1,omitted:0,selection,matches:[match(4,'Y',103)]}
  ]
  assert.deepEqual(status(d),{summary:'reported',raw:true})
})
test('cross-query adjacent complete line rejects a byte gap above the producer upper bound', () => {
  const d=clone(base)
  d.searches=[
    {query:'X',matching_lines:1,shown:1,omitted:0,selection,matches:[match(1,'X',0)]},
    {query:'Y',matching_lines:1,shown:1,omitted:0,selection,matches:[match(2,'Y',200)]}
  ]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
test('cross-query adjacent complete line accepts the exact upper byte bound', () => {
  const d=clone(base)
  d.searches=[
    {query:'X',matching_lines:1,shown:1,omitted:0,selection,matches:[match(1,'X',0)]},
    {query:'Y',matching_lines:1,shown:1,omitted:0,selection,matches:[match(2,'Y',2)]}
  ]
  assert.deepEqual(status(d),{summary:'reported',raw:true})
})
test('segment-cut guard rejects a page-1 hit before the only feasible cut', () => {
  const d=clone(base); d.source_bytes=32768; d.segment_count=2
  d.searches=[{query:'ABC',matching_lines:1,shown:1,omitted:0,selection,matches:[{line:2,column:1,excerpt_start_column:1,excerpt:'ABC',excerpt_truncated:false,start_byte:16381,end_byte:16384,pages:[1]}]}]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
test('segment-cut guard accepts the page-1 hit at the exact feasible cut', () => {
  const d=clone(base); d.source_bytes=32768; d.segment_count=2
  d.searches=[{query:'ABC',matching_lines:1,shown:1,omitted:0,selection,matches:[{line:2,column:1,excerpt_start_column:1,excerpt:'ABC',excerpt_truncated:false,start_byte:16384,end_byte:16387,pages:[1]}]}]
  assert.deepEqual(status(d),{summary:'reported',raw:true})
})
test('segment-cut guard rejects a cross-page split inside a four-byte UTF-8 code point', () => {
  const d=clone(base); d.source_bytes=32768; d.segment_count=2
  d.searches=[{query:'aa',matching_lines:1,shown:1,omitted:0,selection,matches:[{line:2,column:1,excerpt_start_column:1,excerpt:'aa😀bbb',excerpt_truncated:false,start_byte:16380,end_byte:16389,pages:[0,1]}]}]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
test('segment-cut guard accepts a cross-page split at a UTF-8 character boundary', () => {
  const d=clone(base); d.source_bytes=32768; d.segment_count=2
  d.searches=[{query:'abcd',matching_lines:1,shown:1,omitted:0,selection,matches:[{line:2,column:1,excerpt_start_column:1,excerpt:'abcd😀efg',excerpt_truncated:false,start_byte:16380,end_byte:16391,pages:[0,1]}]}]
  assert.deepEqual(status(d),{summary:'reported',raw:true})
})
test('invalid segment geometry is rejected by both summary and raw disclosure', () => {
  const d=clone(base); d.source_bytes=16442; d.segment_count=3
  d.searches=[{query:'x',matching_lines:0,shown:0,omitted:0,selection,matches:[]}]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
