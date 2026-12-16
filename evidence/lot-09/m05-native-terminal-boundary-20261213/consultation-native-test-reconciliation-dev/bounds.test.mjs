import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const hit = (line, start, query) => ({
  line, column: 1, excerpt_start_column: 1, excerpt: query,
  excerpt_truncated: false, start_byte: start, end_byte: start + new TextEncoder().encode(query).length, pages: [0]
})
const search = (query, line=1, start=10) => ({
  query, matching_lines: 1, shown: 1, omitted: 0,
  selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit(line,start,query)]
})

test('canonical M04 fixture remains reportable', () => {
  assert.equal(summarizeProjection(base).kind, 'reported')
  assert.equal(canDiscloseProjection(base), true)
})

test('four distinct searches remain within the M04 contract', () => {
  const d = {...structuredClone(base), source_bytes:19, segment_count:1,
    searches:[search('ONE',1,0),search('TWO',2,4),search('THREE',3,8),search('FOUR',4,14)]}
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('five distinct searches fail closed in summary and raw disclosure', () => {
  const d = {...structuredClone(base), source_bytes:24, segment_count:1,
    searches:[search('ONE',1,0),search('TWO',2,4),search('THREE',3,8),search('FOUR',4,14),search('FIVE',5,19)]}
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('three matching lines remain within the M04 contract', () => {
  const d = {...structuredClone(base), source_bytes:6, segment_count:1}
  const q = {...d.searches[0], query:'X', matching_lines:3, shown:3, omitted:0,
    matches:[hit(1,0,'X'),hit(2,2,'X'),hit(3,4,'X')]}
  d.searches=[q]
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('four returned matches fail closed in summary and raw disclosure', () => {
  const d = {...structuredClone(base), source_bytes:8, segment_count:1}
  const q = {...d.searches[0], query:'X', matching_lines:4, shown:4, omitted:0,
    matches:[hit(1,0,'X'),hit(2,2,'X'),hit(3,4,'X'),hit(4,6,'X')]}
  d.searches=[q]
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('four matching lines are reported with only the last three shown', () => {
  const d = {...structuredClone(base), source_bytes:8, segment_count:1}
  const q = {...d.searches[0], query:'X', matching_lines:4, shown:3, omitted:1,
    matches:[hit(2,2,'X'),hit(3,4,'X'),hit(4,6,'X')]}
  d.searches=[q]
  const summary = summarizeProjection(d)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.searches[0].omitted, 1)
  assert.equal(canDiscloseProjection(d), true)
})
