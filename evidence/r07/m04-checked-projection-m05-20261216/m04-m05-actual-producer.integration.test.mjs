import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
import { parseConsultation } from './m05-consultation-core.ts'

const read = name => JSON.parse(readFileSync(new URL('./' + name, import.meta.url), 'utf8'))
const one = read('m04-producer-one-segment.json')
const two = read('m04-producer-two-segment.json')
const run = read('m04-producer-run.json')
const envelope = (document, path, commit) => {
  const scope = ['synthetic-project', commit, path]
  return {
    scope,
    status: {
      source: 'PINNED_CLOSED_DEV', scope, source_sha256: '1'.repeat(64),
      captured_at: 1700000000000, observed_at: 1700000000000,
      freshness: 'UNKNOWN', fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'ABSENT_OBSERVED',
      raw_tasks: [], execution: 'UNKNOWN', stop_barrier: 'UNKNOWN', quiescence: 'UNKNOWN', verified_completion: 'UNKNOWN'
    },
    document, document_sha256: document.source_sha256,
    environment: 'SYNTHETIC_DEV_ONLY', execution: 'UNKNOWN', verified_completion: 'UNKNOWN'
  }
}

test('exact M04 one-segment find_many producer output is accepted by the current M05 projection parser', () => {
  const summary = summarizeProjection(one)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 177)
  assert.equal(summary.segmentCount, 1)
  assert.deepEqual(summary.searches.map(x => x.query), ['alpha', 'bravo', 'charlie', 'delta'])
  assert.equal(one.controller_coverage, 'COMPLETE_VERIFIED')
  assert.equal(one.model_coverage, 'EXCERPTS_ONLY')
  assert.equal(one.search_semantics, 'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE')
  assert.equal(canDiscloseProjection(one), true)
})

test('M05 core parseConsultation accepts the exact M04 one-segment producer projection', () => {
  const parsed = parseConsultation(envelope(one, 'fixture-one.md', 'a'.repeat(40)))
  assert.notEqual(parsed, null)
  assert.equal(parsed.document.segment_count, 1)
  assert.deepEqual(parsed.document.searches.map(x => x.query), ['alpha', 'bravo', 'charlie', 'delta'])
})

test('exact M04 two-segment producer output preserves a cross-page match for M05', () => {
  const summary = summarizeProjection(two)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 16442)
  assert.equal(summary.segmentCount, 2)
  assert.deepEqual(summary.searches.map(x => x.query), ['BLOCK_LATE', 'PASS_FIXTURE', 'ABSENT'])
  assert.deepEqual(two.searches[0].matches[0].pages, [0, 1])
  assert.deepEqual(two.searches[1].matches[0].pages, [1])
  assert.equal(two.searches[2].matching_lines, 0)
  assert.equal(canDiscloseProjection(two), true)
})

test('M05 core parseConsultation accepts the exact M04 two-segment producer projection', () => {
  const parsed = parseConsultation(envelope(two, 'fixture-two.md', 'b'.repeat(40)))
  assert.notEqual(parsed, null)
  assert.equal(parsed.document.segment_count, 2)
  assert.deepEqual(parsed.document.searches[0].matches[0].pages, [0, 1])
})

test('M04 find_many duplicate-query guard and revoked-before-read guard fail closed before reader access', () => {
  assert.equal(run.guards.duplicate_queries, 'DOCUMENT_REQUEST_INVALID')
  assert.equal(run.guards.revoked_before_read, 'DOCUMENT_REVOKED')
  assert.equal(run.guards.scope_mismatch, 'DOCUMENT_REQUEST_SCOPE')
  assert.equal(run.guards.revoked_between_queries, 'DOCUMENT_REVOKED')
  assert.equal(run.guards.unknown_extension, 'DOCUMENT_PROJECTION_INVALID')
  assert.equal(run.guards.altered_source_identity, 'DOCUMENT_PROJECTION_INVALID')
  assert.equal(run.guards.reader_calls_after_guards, 0)
  assert.equal(run.guards.reader_calls_during_revocation, 1)
})

test('M04 projection is searches-shaped, not the legacy singular-search shape', () => {
  assert.ok(Array.isArray(one.searches))
  assert.equal(Object.hasOwn(one, 'search'), false)
  assert.ok(Array.isArray(two.searches))
  assert.equal(Object.hasOwn(two, 'search'), false)
})

test('unknown evaluator extension remains summarized but closes M05 raw-detail disclosure', () => {
  const extended = { ...one, evaluator_only_extension: { sentinel: 'UNTRUSTED' } }
  assert.equal(summarizeProjection(extended).kind, 'reported')
  assert.equal(canDiscloseProjection(extended), false)
})
