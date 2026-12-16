import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'

const raw = readFileSync(new URL('./m04-projection-small.json', import.meta.url))
const projection = JSON.parse(raw.toString('utf8'))

test('R07 exact 1,569-byte projection matches the pinned Git object', () => {
  const header = Buffer.from(`blob ${raw.length}\\0`)
  assert.equal(raw.length, 1569)
  assert.equal(createHash('sha1').update(header).update(raw).digest('hex'), '625dff75b6504ee2163019c08ede64de42f892dc')
  assert.equal(createHash('sha256').update(raw).digest('hex'), 'd4d3635f114f55658348abd89e7a1638e55dc6177cec5c2380e70f1c82d02ae1')
})

test('current PR94 parser accepts and may disclose the exact R07 projection', () => {
  const summary = summarizeProjection(projection)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 177)
  assert.equal(summary.segmentCount, 1)
  assert.deepEqual(summary.searches.map(x => x.query), ['alpha', 'bravo', 'charlie', 'delta'])
  assert.equal(summary.searches.every(x => x.matchingLines === 1 && x.shown === 1 && x.omitted === 0), true)
  assert.equal(summary.controllerCoverage, 'COMPLETE_VERIFIED')
  assert.equal(summary.modelCoverage, 'EXCERPTS_ONLY')
  assert.equal(summary.modelReceipt, 'UNKNOWN')
  assert.equal(summary.ownerReading, 'UNKNOWN')
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(projection), true)
})
