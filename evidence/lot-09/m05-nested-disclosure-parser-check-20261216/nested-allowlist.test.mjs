import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'

const fixture = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))

test('control: exact pinned projection remains reportable and raw-detail eligible', () => {
  assert.equal(summarizeProjection(fixture).kind, 'reported')
  assert.equal(canDiscloseProjection(fixture), true)
})

test('unknown nested search field preserves summary but closes raw-detail disclosure', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_SEARCH_SENTINEL'
  extended.searches[0].capture = sentinel
  const summary = summarizeProjection(extended)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(extended), false)
  assert.equal(JSON.stringify(summary).includes(sentinel), false)
})

test('unknown nested match field preserves summary but closes raw-detail disclosure', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_MATCH_SENTINEL'
  extended.searches[0].matches[0].capture = sentinel
  const summary = summarizeProjection(extended)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(extended), false)
  assert.equal(JSON.stringify(summary).includes(sentinel), false)
})

test('JSON own __proto__ field on a nested match cannot bypass the exact allowlist', () => {
  const extended = structuredClone(fixture)
  const sentinel = 'EVAL_ONLY_PROTO_SENTINEL'
  const parsedSpecialKey = JSON.parse('{"__proto__":{"capture":"EVAL_ONLY_PROTO_SENTINEL"}}')
  Object.defineProperty(extended.searches[0].matches[0], '__proto__', {
    value: parsedSpecialKey.__proto__, enumerable: true, configurable: true, writable: true
  })
  assert.equal(Object.hasOwn(extended.searches[0].matches[0], '__proto__'), true)
  const summary = summarizeProjection(extended)
  assert.equal(summary.kind, 'reported')
  assert.equal(canDiscloseProjection(extended), false)
  assert.equal(JSON.stringify(summary).includes(sentinel), false)
})
