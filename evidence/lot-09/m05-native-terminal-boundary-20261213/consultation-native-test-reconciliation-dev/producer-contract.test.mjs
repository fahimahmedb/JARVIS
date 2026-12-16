import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const bytes = value => new TextEncoder().encode(value).length
function withFirstQuery(query) {
  const d = structuredClone(base)
  const q = d.searches[0], m = q.matches[0]
  q.query = query
  m.column = 1; m.excerpt_start_column = 1; m.excerpt = query
  m.start_byte = 100; m.end_byte = 100 + bytes(query); m.pages = [0]; m.excerpt_truncated = false
  d.searches = [q]
  return d
}

test('128 Unicode code points are accepted at the M04 query limit', () => {
  const d = withFirstQuery('q'.repeat(128))
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('129 Unicode code points fail closed', () => {
  const d = withFirstQuery('q'.repeat(129))
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('control characters and unpaired surrogates fail closed as query literals', () => {
  for (const q of ['a\\nb', '\\u0000x', '\\ud800x']) {
    const d = withFirstQuery(q)
    assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
    assert.equal(canDiscloseProjection(d), false)
  }
})

test('240-code-point excerpt crossing two adjacent pages is accepted', () => {
  const d = structuredClone(base), q = d.searches[0], m = q.matches[0]
  m.excerpt = 'x'.repeat(60) + q.query + 'y'.repeat(170)
  m.column = 61; m.excerpt_start_column = 1; m.excerpt_truncated = true
  d.source_bytes = 16540; d.segment_count = 2
  m.start_byte = 16300; m.end_byte = 16540; m.pages = [0,1]
  d.searches = [q]
  assert.equal(summarizeProjection(d).kind, 'reported')
  assert.equal(canDiscloseProjection(d), true)
})

test('241-code-point excerpt fails closed', () => {
  const d = structuredClone(base), q = d.searches[0], m = q.matches[0]
  m.excerpt = 'x'.repeat(60) + q.query + 'y'.repeat(171)
  m.column = 61; m.excerpt_start_column = 1; m.excerpt_truncated = true
  d.source_bytes = 16541; d.segment_count = 2
  m.start_byte = 16300; m.end_byte = 16541; m.pages = [0,1]
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('page spans are limited to one or two contiguous pages', () => {
  const two = structuredClone(base)
  two.searches[0].matches[0].pages = [0,1]
  assert.equal(summarizeProjection(two).kind, 'reported')
  const three = structuredClone(base)
  three.source_bytes = 32766; three.segment_count = 3
  three.searches[0].matches[0].pages = [0,1,2]
  assert.deepEqual(summarizeProjection(three), {kind:'unknown'})
  const gap = structuredClone(base)
  gap.source_bytes = 32766; gap.segment_count = 3
  gap.searches[0].matches[0].pages = [0,2]
  assert.deepEqual(summarizeProjection(gap), {kind:'unknown'})
})

test('source and segment maxima remain within the M04 one-megabyte grant', () => {
  const max = structuredClone(base)
  max.source_bytes = 1024 * 1024; max.segment_count = 65
  assert.equal(summarizeProjection(max).kind, 'reported')
  const tooLarge = structuredClone(base)
  tooLarge.source_bytes = 1024 * 1024 + 1
  assert.deepEqual(summarizeProjection(tooLarge), {kind:'unknown'})
  const tooMany = structuredClone(base)
  tooMany.segment_count = 66
  assert.deepEqual(summarizeProjection(tooMany), {kind:'unknown'})
})

test('zero searches fail closed for empty and non-empty source', () => {
  const nonEmpty = structuredClone(base)
  nonEmpty.searches = []
  const empty = structuredClone(base)
  empty.source_bytes = 0; empty.segment_count = 0; empty.searches = []
  for (const d of [nonEmpty, empty]) {
    assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
    assert.equal(canDiscloseProjection(d), false)
  }
})

test('empty source has zero segments and one valid zero-result query', () => {
  const empty = structuredClone(base)
  empty.source_bytes = 0; empty.segment_count = 0
  empty.searches = [{query:'x',matching_lines:0,shown:0,omitted:0,
    selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[]}]
  assert.equal(summarizeProjection(empty).kind, 'reported')
  assert.equal(canDiscloseProjection(empty), true)
  const bad = structuredClone(empty)
  bad.segment_count = 1
  assert.deepEqual(summarizeProjection(bad), {kind:'unknown'})
  assert.equal(canDiscloseProjection(bad), false)
})

test('shown count must equal the producer last-three rule', () => {
  const d = structuredClone(base), q = d.searches[0]
  q.matching_lines = 4; q.shown = 2; q.omitted = 2
  q.matches = q.matches.slice(0,1)
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
})

test('excerpt must contain its literal at the reported column', () => {
  const d = structuredClone(base)
  d.searches[0].matches[0].excerpt = 'NOT_THE_QUERY'
  d.searches[0].matches[0].column = 1
  d.searches[0].matches[0].excerpt_start_column = 1
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
})

test('excerpt byte spans and page intervals match producer UTF-8 coordinates', () => {
  const badSpan = structuredClone(base)
  badSpan.searches[0].matches[0].end_byte = badSpan.searches[0].matches[0].start_byte + 1
  assert.deepEqual(summarizeProjection(badSpan), {kind:'unknown'})
  assert.equal(canDiscloseProjection(badSpan), false)
  const badPage = structuredClone(base)
  badPage.searches[0].matches[0].pages = [1]
  assert.deepEqual(summarizeProjection(badPage), {kind:'unknown'})
  assert.equal(canDiscloseProjection(badPage), false)
  const unicode = structuredClone(base), q = unicode.searches[0], m = q.matches[0]
  unicode.source_bytes = 16600; unicode.segment_count = 2
  m.excerpt = 'é'.repeat(60) + q.query + 'y'.repeat(170)
  m.column = 61; m.excerpt_start_column = 1; m.excerpt_truncated = true
  m.start_byte = 16300; m.end_byte = 16600; m.pages = [0,1]
  unicode.searches = [q]
  assert.equal(summarizeProjection(unicode).kind, 'reported')
  assert.equal(canDiscloseProjection(unicode), true)
})
