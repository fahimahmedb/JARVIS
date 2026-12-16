import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'

const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const path512 = [...Array(5).fill('A'.repeat(101)), 'BB'].join('/')
const path513 = [...Array(5).fill('A'.repeat(101)), 'BBB'].join('/')

test('nominal and maximum 512-character valid paths are accepted', () => {
  const nominal = structuredClone(base)
  nominal.path = 'docs/report.md'
  assert.equal(summarizeProjection(nominal).kind, 'reported')
  assert.equal(canDiscloseProjection(nominal), true)

  const maximum = structuredClone(base)
  maximum.path = path512
  assert.equal(path512.length, 512)
  assert.equal(summarizeProjection(maximum).kind, 'reported')
  assert.equal(canDiscloseProjection(maximum), true)
})

test('513-character path is rejected even when every segment is valid', () => {
  const d = structuredClone(base)
  d.path = path513
  assert.equal(path513.length, 513)
  assert.equal(path513.split('/').every(s => s.length >= 1 && s.length <= 101), true)
  assert.deepEqual(summarizeProjection(d), {kind:'unknown'})
  assert.equal(canDiscloseProjection(d), false)
})

test('oversized, traversal, empty, absolute and non-ASCII segments fail closed', () => {
  for (const path of ['A'.repeat(102), '../secret', 'a//b', '/a', 'a/', 'a/é', 'a/line\nbreak']) {
    const d = structuredClone(base)
    d.path = path
    assert.deepEqual(summarizeProjection(d), {kind:'unknown'}, path)
    assert.equal(canDiscloseProjection(d), false, path)
  }
})
