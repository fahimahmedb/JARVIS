import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { receiveConsultation, isProofOpen, toggleProof } from './m05-consultation-summary.ts'

const document = JSON.parse(readFileSync(new URL('./m05-fixture.json', import.meta.url), 'utf8'))
const clone = value => structuredClone(value)
const ready = ({ fingerprint = 'c'.repeat(64), scope = ['synthetic', 'project-1', 'session-1'], documentHash = document.source_sha256, doc = document } = {}) => ({
  kind: 'ready',
  snapshot: {
    scope,
    status: {
      source: 'PINNED_CLOSED_DEV', scope, source_sha256: 'a'.repeat(64),
      captured_at: 1, observed_at: 1, freshness: 'UNKNOWN',
      fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'PRESENT_OBSERVED',
      raw_tasks: [], execution: 'UNKNOWN', stop_barrier: 'UNKNOWN',
      quiescence: 'UNKNOWN', verified_completion: 'UNKNOWN'
    },
    document: doc, document_sha256: documentHash,
    environment: 'SYNTHETIC_DEV_ONLY', execution: 'UNKNOWN', verified_completion: 'UNKNOWN'
  },
  documentFingerprint: fingerprint
})
const initial = () => ({ view: { kind: 'loading' }, openKey: null })

test('current ready document can open its local proof disclosure', () => {
  const view = ready()
  let state = receiveConsultation(initial(), view)
  state = toggleProof(state, view)
  assert.equal(isProofOpen(state), true)
})

test('stale event handler cannot toggle a newer snapshot', () => {
  const first = ready()
  let state = toggleProof(receiveConsultation(initial(), first), first)
  const newer = ready({ fingerprint: 'd'.repeat(64) })
  state = receiveConsultation(state, newer)
  assert.equal(isProofOpen(state), false)
  const afterStaleEvent = toggleProof(state, first)
  assert.strictEqual(afterStaleEvent, state)
  assert.equal(isProofOpen(afterStaleEvent), false)
})

test('same scope and fingerprint preserve the disclosure preference across a ready refresh', () => {
  const first = ready()
  let state = toggleProof(receiveConsultation(initial(), first), first)
  const refreshed = ready()
  state = receiveConsultation(state, refreshed)
  assert.equal(isProofOpen(state), true)
})

test('scope change closes disclosure even when document fingerprint is unchanged', () => {
  const first = ready()
  let state = toggleProof(receiveConsultation(initial(), first), first)
  state = receiveConsultation(state, ready({ scope: ['synthetic', 'project-2', 'session-1'] }))
  assert.equal(isProofOpen(state), false)
})

test('snapshot document hash change closes disclosure', () => {
  const first = ready()
  let state = toggleProof(receiveConsultation(initial(), first), first)
  state = receiveConsultation(state, ready({ documentHash: 'b'.repeat(64) }))
  assert.equal(isProofOpen(state), false)
})

test('loading hides disclosure but retains identity for the same returned snapshot', () => {
  const view = ready()
  let state = toggleProof(receiveConsultation(initial(), view), view)
  state = receiveConsultation(state, { kind: 'loading' })
  assert.equal(isProofOpen(state), false)
  assert.notEqual(state.openKey, null)
  state = receiveConsultation(state, ready())
  assert.equal(isProofOpen(state), true)
})

test('null fingerprint is view-only and does not auto-reopen on the next receive', () => {
  const view = ready({ fingerprint: null })
  let state = toggleProof(receiveConsultation(initial(), view), view)
  assert.equal(isProofOpen(state), true)
  state = receiveConsultation(state, view)
  assert.equal(isProofOpen(state), false)
})

test('unknown nested disclosure field prevents proof panel opening', () => {
  const unsafe = clone(document)
  unsafe.searches[0].matches[0].evaluator_capture = 'DO_NOT_RENDER'
  const view = ready({ doc: unsafe })
  const state = toggleProof(receiveConsultation(initial(), view), view)
  assert.equal(isProofOpen(state), false)
  assert.equal(state.openKey, null)
})

test('unavailable transition closes a previously open proof panel', () => {
  const view = ready()
  let state = toggleProof(receiveConsultation(initial(), view), view)
  state = receiveConsultation(state, { kind: 'unavailable' })
  assert.equal(isProofOpen(state), false)
  assert.equal(state.openKey, null)
})
