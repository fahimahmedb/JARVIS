import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'

const fixture = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const expectedSummary = summarizeProjection(fixture)
assert.equal(expectedSummary.kind, 'reported')
assert.equal(canDiscloseProjection(fixture), true)

function assertPreservedSummary(extended, sentinel) {
  const summary = summarizeProjection(extended)
  assert.deepEqual(summary, expectedSummary)
  assert.equal(JSON.stringify(summary), JSON.stringify(expectedSummary))
  assert.equal(canDiscloseProjection(extended), false)
  assert.equal(JSON.stringify(summary).includes(sentinel), false)
}

test('unknown root field leaves the complete sanitized summary unchanged', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_ROOT_SENTINEL'
  extended.capture = sentinel
  assertPreservedSummary(extended, sentinel)
})

test('unknown search field leaves the complete sanitized summary unchanged', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_SEARCH_SENTINEL'
  extended.searches[0].capture = sentinel
  assertPreservedSummary(extended, sentinel)
})

test('unknown match field leaves the complete sanitized summary unchanged', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_MATCH_SENTINEL'
  extended.searches[0].matches[0].capture = sentinel
  assertPreservedSummary(extended, sentinel)
})

test('own enumerable JSON __proto__ field cannot alter the sanitized summary', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_PROTO_SENTINEL'
  const parsedSpecialKey = JSON.parse('{"__proto__":{"capture":"EVAL_ONLY_PROTO_SENTINEL"}}')
  Object.defineProperty(extended.searches[0].matches[0], '__proto__', {
    value: parsedSpecialKey.__proto__, enumerable: true, configurable: true, writable: true
  })
  assertPreservedSummary(extended, sentinel)
})
