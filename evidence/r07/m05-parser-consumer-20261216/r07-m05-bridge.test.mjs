import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'

const priorR07 = JSON.parse(readFileSync(new URL('./m04-projection-52412.json', import.meta.url), 'utf8'))
const currentR07 = JSON.parse(readFileSync(new URL('./m04-projection-small.json', import.meta.url), 'utf8'))
const currentM05Fixture = JSON.parse(readFileSync(new URL('./m05-fixture.json', import.meta.url), 'utf8'))
const clone = value => structuredClone(value)

test('current M05 parser accepts the prior 52,412-byte / four-segment R07 M04 projection', () => {
  const summary = summarizeProjection(priorR07)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 52412)
  assert.equal(summary.segmentCount, 4)
  assert.deepEqual(summary.searches.map(x => x.query), ['BLOCK_LATE', 'PASS_FIXTURE', 'ABSENT'])
  assert.equal(summary.searches[2].matchingLines, 0)
  assert.equal(summary.controllerCoverage, 'COMPLETE_VERIFIED')
  assert.equal(summary.modelCoverage, 'EXCERPTS_ONLY')
  assert.equal(summary.modelReceipt, 'UNKNOWN')
  assert.equal(summary.ownerReading, 'UNKNOWN')
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(priorR07), true)
})

test('current M05 parser accepts the new four-query M04 binder projection', () => {
  const summary = summarizeProjection(currentR07)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 177)
  assert.equal(summary.segmentCount, 1)
  assert.deepEqual(summary.searches.map(x => x.query), ['alpha', 'bravo', 'charlie', 'delta'])
  assert.equal(summary.modelReceipt, 'UNKNOWN')
  assert.equal(summary.ownerReading, 'UNKNOWN')
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(currentR07), true)
})


test('current M05 two-segment fixture remains accepted by the exact parser', () => {
  const summary = summarizeProjection(currentM05Fixture)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 16442)
  assert.equal(summary.segmentCount, 2)
  assert.deepEqual(summary.searches.map(x => x.query), ['BLOCK_LATE', 'PASS_FIXTURE', 'ABSENT'])
  assert.equal(summary.searches[0].truncated, 1)
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(currentM05Fixture), true)
})

test('unknown field on a search preserves summary but closes raw-detail disclosure', () => {
  const extended = clone(currentM05Fixture)
  extended.searches[0].capture = 'EVAL_ONLY_SEARCH_SENTINEL'
  assert.equal(summarizeProjection(extended).kind, 'reported')
  assert.equal(canDiscloseProjection(extended), false)
})

test('unknown field on a match preserves summary but closes raw-detail disclosure', () => {
  const extended = clone(currentM05Fixture)
  extended.searches[0].matches[0].capture = 'EVAL_ONLY_MATCH_SENTINEL'
  assert.equal(summarizeProjection(extended).kind, 'reported')
  assert.equal(canDiscloseProjection(extended), false)
})

test('unknown evaluator extension may be summarized but is not eligible for raw-detail disclosure', () => {
  const extended = { ...clone(priorR07), evaluator_only_capture: { secret: 'must-not-be-rendered' } }
  assert.equal(summarizeProjection(extended).kind, 'reported')
  assert.equal(canDiscloseProjection(extended), false)
})

test('oversize source is rejected as unknown', () => {
  const invalid = clone(priorR07)
  invalid.source_bytes = 1024 * 1024 + 1
  assert.equal(summarizeProjection(invalid).kind, 'unknown')
  assert.equal(canDiscloseProjection(invalid), false)
})

test('duplicate query is rejected as unknown', () => {
  const invalid = clone(priorR07)
  invalid.searches.push(clone(invalid.searches[0]))
  assert.equal(summarizeProjection(invalid).kind, 'unknown')
})

test('a visible shorter query omitted by the producer is rejected by cross-query consistency', () => {
  const invalid = clone(priorR07)
  invalid.searches.push({
    query: 'PASS', matching_lines: 0, shown: 0, omitted: 0,
    selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: []
  })
  assert.equal(summarizeProjection(invalid).kind, 'unknown')
})

test('out-of-range page is rejected as unknown', () => {
  const invalid = clone(priorR07)
  invalid.searches[0].matches[0].pages = [99]
  assert.equal(summarizeProjection(invalid).kind, 'unknown')
})
