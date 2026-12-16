import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { syntheticProjection } from './synthetic-projection.mjs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const hit = (line, start, query) => ({
  line, column: 1, excerpt_start_column: 1, excerpt: query,
  excerpt_truncated: false, start_byte: start, end_byte: start + new TextEncoder().encode(query).length, pages: [0]
})

test('canonical M04 fixture remains reportable', () => {
  assert.equal(summarizeProjection(base).kind, 'reported')
  assert.equal(canDiscloseProjection(base), true)
})

test('four distinct searches remain within the M04 contract', () => {
  const d = syntheticProjection('BLOCK_LATE\nPASS_FIXTURE\nFOUR\n', ['BLOCK_LATE','PASS_FIXTURE','ABSENT','FOUR'])
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('five searches fail closed in summary and raw disclosure', () => {
  const d = syntheticProjection('BLOCK_LATE\nPASS_FIXTURE\nFOUR\n', ['BLOCK_LATE','PASS_FIXTURE','ABSENT','FOUR','FIVE'])
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('three matching lines remain within the M04 contract', () => {
  const d = syntheticProjection('BLOCK_LATE\n'.repeat(3), ['BLOCK_LATE'])
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('four matching lines fail closed in summary and raw disclosure', () => {
  const d = syntheticProjection('BLOCK_LATE\n'.repeat(4), ['BLOCK_LATE'])
  const q = d.searches[0]
  q.shown = 4; q.omitted = 0
  q.matches.unshift(hit(1, 0, q.query))
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})
