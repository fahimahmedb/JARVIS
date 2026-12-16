import test from 'node:test'
import assert from 'node:assert/strict'
import { validDocumentPath, safeNameSegment } from './path-guard-helper.ts'

const path512 = [...Array(5).fill('A'.repeat(101)), 'BB'].join('/')
const path513 = [...Array(5).fill('A'.repeat(101)), 'BBB'].join('/')

test('accepts nominal and maximum 512-character valid paths', () => {
  assert.equal(validDocumentPath('docs/report.md'), true)
  assert.equal(path512.length, 512)
  assert.equal(validDocumentPath(path512), true)
})

test('rejects a 513-character path made from individually valid segments', () => {
  assert.equal(path513.length, 513)
  assert.equal(path513.split('/').every(safeNameSegment), true)
  assert.equal(validDocumentPath(path513), false)
})

test('rejects oversized, traversal, empty, absolute, and non-ASCII segments', () => {
  for (const path of ['A'.repeat(102), '../secret', 'a//b', '/a', 'a/', 'a/é', 'a/line\nbreak']) {
    assert.equal(validDocumentPath(path), false, path)
  }
})
