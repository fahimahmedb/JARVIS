import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parseConsultation } from './m05-consultation-core.ts'
import { receiveConsultation, isProofOpen, toggleProof } from './m05-consultation-summary.ts'

const document = JSON.parse(readFileSync(new URL('./m04-projection-small.json', import.meta.url), 'utf8'))
const scope = ['synthetic-project', 'synthetic-objective', 'synthetic-task']
const payload = {
  scope,
  status: {
    source: 'PINNED_CLOSED_DEV', scope,
    source_sha256: 'a'.repeat(64), captured_at: 1760000000000, observed_at: 1760000001000,
    freshness: 'UNKNOWN', fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'ABSENT_OBSERVED',
    raw_tasks: [], execution: 'UNKNOWN', stop_barrier: 'UNKNOWN', quiescence: 'UNKNOWN', verified_completion: 'UNKNOWN'
  },
  document, document_sha256: 'b'.repeat(64), environment: 'SYNTHETIC_DEV_ONLY',
  execution: 'UNKNOWN', verified_completion: 'UNKNOWN'
}
const snapshot = parseConsultation(payload)
assert.ok(snapshot, 'synthetic status envelope must satisfy the exact core parser')
const fingerprint = 'c'.repeat(64)
const ready = (snap = snapshot, fp = fingerprint) => ({ kind: 'ready', snapshot: snap, documentFingerprint: fp })
const initial = ready()

test('current core parser accepts the exact R07 projection in a closed synthetic snapshot', () => {
  assert.equal(snapshot.document, document)
  assert.equal(snapshot.execution, 'UNKNOWN')
  assert.equal(snapshot.verified_completion, 'UNKNOWN')
})

test('proof opens only for the current ready view and exact disclosure identity', () => {
  const opened = toggleProof({ view: initial, openKey: null }, initial)
  assert.notEqual(opened.openKey, null)
  assert.equal(isProofOpen(opened), true)
})

test('same source identity may preserve an open disclosure across refresh', () => {
  const opened = toggleProof({ view: initial, openKey: null }, initial)
  const loading = receiveConsultation(opened, { kind: 'loading' })
  assert.equal(loading.openKey, opened.openKey)
  assert.equal(isProofOpen(loading), false)
  const refreshed = receiveConsultation(loading, initial)
  assert.equal(refreshed.openKey, opened.openKey)
  assert.equal(isProofOpen(refreshed), true)
})

test('changed document digest closes an earlier disclosure', () => {
  const opened = toggleProof({ view: initial, openKey: null }, initial)
  const changedSnapshot = parseConsultation({ ...payload, document_sha256: 'd'.repeat(64) })
  assert.ok(changedSnapshot)
  const changed = receiveConsultation(opened, ready(changedSnapshot))
  assert.equal(changed.openKey, null)
  assert.equal(isProofOpen(changed), false)
})

test('unavailable source closes an earlier disclosure', () => {
  const opened = toggleProof({ view: initial, openKey: null }, initial)
  const unavailable = receiveConsultation(opened, { kind: 'unavailable' })
  assert.equal(unavailable.openKey, null)
  assert.equal(isProofOpen(unavailable), false)
})

test('stale event handler cannot toggle a newer view', () => {
  const opened = toggleProof({ view: initial, openKey: null }, initial)
  const newer = ready(parseConsultation({ ...payload, scope: ['synthetic-project', 'other-objective', 'synthetic-task'], status: { ...payload.status, scope: ['synthetic-project', 'other-objective', 'synthetic-task'] } }))
  assert.ok(newer.snapshot)
  const current = receiveConsultation(opened, newer)
  assert.equal(current.openKey, null)
  const stale = toggleProof(current, initial)
  assert.strictEqual(stale, current)
})

test('missing local fingerprint allows view-only disclosure but never auto-reopens it', () => {
  const noFingerprint = ready(snapshot, null)
  const opened = toggleProof({ view: noFingerprint, openKey: null }, noFingerprint)
  assert.equal(isProofOpen(opened), true)
  const refreshed = receiveConsultation(opened, noFingerprint)
  assert.equal(refreshed.openKey, null)
  assert.equal(isProofOpen(refreshed), false)
})
