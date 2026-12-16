import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'

const read = name => readFileSync(new URL(`./${name}`, import.meta.url))
const json = name => JSON.parse(read(name).toString('utf8'))
const gitBlobSha = bytes => createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex')
const priorR07 = json('m04-projection-52412.json')
const pinnedR07 = json('m04-projection-small-pinned.json')
const testedCopyR07 = json('m04-projection-small-tested-copy.json')
const currentM05Fixture = json('m05-fixture.json')
const clone = value => structuredClone(value)

test('current PR94 parser snapshot is the exact pinned Git blob', () => {
  assert.equal(read('m05-consultation-summary.ts').length, 19570)
  assert.equal(gitBlobSha(read('m05-consultation-summary.ts')), '3731b4306767f8c4592f65c8c0a6f54d77aedb56')
})

test('all source fixtures retain their exact pinned Git blob identities', () => {
  assert.equal(gitBlobSha(read('m04-projection-52412.json')), '23ceecb840435bb2d10b76d58b74192d1b6ac917')
  assert.equal(gitBlobSha(read('m04-projection-small-tested-copy.json')), '2a2c6d24e9addab625fb6e48e0ee76c2543ef324')
  assert.equal(gitBlobSha(read('m04-projection-small-pinned.json')), '625dff75b6504ee2163019c08ede64de42f892dc')
  assert.equal(gitBlobSha(read('m05-fixture.json')), '979100eaf07db4b9183ea510e83e01c0e26cbf1e')
})

test('prior 52,412-byte / four-segment R07 M04 projection is accepted', () => {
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

test('reconstructed 1,569-byte projection has the pinned blob identity and equals the tested JSON value', () => {
  assert.equal(read('m04-projection-small-pinned.json').length, 1569)
  assert.equal(gitBlobSha(read('m04-projection-small-pinned.json')), '625dff75b6504ee2163019c08ede64de42f892dc')
  assert.deepEqual(pinnedR07, testedCopyR07)
})

test('current parser accepts the reconstructed pinned 1,569-byte binder projection', () => {
  const summary = summarizeProjection(pinnedR07)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 177)
  assert.equal(summary.segmentCount, 1)
  assert.deepEqual(summary.searches.map(x => x.query), ['alpha', 'bravo', 'charlie', 'delta'])
  assert.equal(summary.modelReceipt, 'UNKNOWN')
  assert.equal(summary.ownerReading, 'UNKNOWN')
  assert.equal(summary.businessVerdict, 'UNKNOWN')
  assert.equal(canDiscloseProjection(pinnedR07), true)
})

test('current parser accepts the original 1,568-byte tested copy', () => {
  const summary = summarizeProjection(testedCopyR07)
  assert.equal(summary.kind, 'reported')
  assert.equal(summary.sourceBytes, 177)
  assert.equal(summary.segmentCount, 1)
  assert.deepEqual(summary.searches.map(x => x.query), ['alpha', 'bravo', 'charlie', 'delta'])
  assert.equal(canDiscloseProjection(testedCopyR07), true)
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
