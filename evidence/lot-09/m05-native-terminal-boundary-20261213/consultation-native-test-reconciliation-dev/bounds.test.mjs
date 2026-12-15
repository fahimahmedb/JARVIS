import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const hit = (line, start) => ({
  line, column: 8, excerpt_start_column: 1, excerpt: `hit-${line}`,
  excerpt_truncated: false, start_byte: start, end_byte: start + 8, pages: [0]
})
const search = (query, line=1, start=10) => ({
  query, matching_lines: 1, shown: 1, omitted: 0,
  selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit(line,start)]
})

test('canonical M04 fixture remains reportable', () => {
  assert.equal(summarizeProjection(base).kind, 'reported')
  assert.equal(canDiscloseProjection(base), true)
})

test('four distinct searches remain within the M04 contract', () => {
  const d = structuredClone(base)
  d.searches.push(search('FOUR', 4, 70))
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('five searches fail closed in summary and raw disclosure', () => {
  const d = structuredClone(base)
  d.searches.push(search('FOUR', 4, 70), search('FIVE', 5, 90))
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('three matching lines remain within the M04 contract', () => {
  const d = structuredClone(base)
  const q = d.searches[0]
  q.matching_lines = 3; q.shown = 3; q.omitted = 0
  q.matches = [hit(1, 100), hit(2, 200), hit(3, 300)]
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('four matching lines fail closed in summary and raw disclosure', () => {
  const d = structuredClone(base)
  const q = d.searches[0]
  q.matching_lines = 4; q.shown = 4; q.omitted = 0
  q.matches = [hit(1, 100), hit(2, 200), hit(3, 300), hit(4, 400)]
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})
