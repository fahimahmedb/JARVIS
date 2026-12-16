import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'

const pins = { 'native.ts': 'b98e569f635597d8f5cf5a63660de4f85ee58592', 'stale.ts': '3199bb1029367c2a2d446aaf3c827e304f358c06' }
for (const [file, pin] of Object.entries(pins)) {
  const data = readFileSync(new URL(file, import.meta.url))
  assert.equal(createHash('sha1').update(`blob ${data.length}\0`).update(data).digest('hex'), pin)
}
const native = (await import('./native.ts')).createConsultationReader
const stale = (await import('./stale.ts')).createConsultationReader
const scope = ['synthetic', 'p1', 't1']
const snapshot = {
  scope, environment: 'SYNTHETIC_DEV_ONLY', execution: 'UNKNOWN', verified_completion: 'UNKNOWN',
  document_sha256: 'a'.repeat(64),
  status: { scope, source: 'PINNED_CLOSED_DEV', source_sha256: 'b'.repeat(64), captured_at: 1, observed_at: 2,
    freshness: 'UNKNOWN', fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'ABSENT_OBSERVED', raw_tasks: [],
    execution: 'UNKNOWN', stop_barrier: 'UNKNOWN', quiescence: 'UNKNOWN', verified_completion: 'UNKNOWN' },
  document: { controller_coverage: 'COMPLETE_VERIFIED', model_coverage: 'EXCERPTS_ONLY', source_sha256: 'c'.repeat(64),
    path: 'fixture.md', source_blob: 'd'.repeat(40), commit: 'e'.repeat(40), searches: [] }
}
const reply = () => ({ status: 200, json: async () => structuredClone(snapshot) })
const deferred = () => { let resolve; const promise = new Promise(r => { resolve = r }); return { promise, resolve } }
async function isolatedClock(callback, crypto = undefined) {
  const originalPerf = Object.getOwnPropertyDescriptor(globalThis, 'performance')
  const originalCrypto = Object.getOwnPropertyDescriptor(globalThis, 'crypto')
  let now = 0
  Object.defineProperty(globalThis, 'performance', { configurable: true, value: { now: () => now } })
  Object.defineProperty(globalThis, 'crypto', { configurable: true, value: crypto })
  try { return await callback(value => { now = value }) }
  finally {
    Object.defineProperty(globalThis, 'performance', originalPerf)
    Object.defineProperty(globalThis, 'crypto', originalCrypto)
  }
}
async function deadline(create) {
  return isolatedClock(async setNow => {
    const d = deferred(); const views = []; let signal
    const r = create((_url, init) => { signal = init.signal; return d.promise }, v => views.push(v))
    try {
      const p = r.refresh(); setNow(8001); d.resolve(reply()); await p
      return { kind: views.at(-1).kind, aborted: signal.aborted }
    } finally { r.dispose() }
  })
}
async function resume(create) {
  return isolatedClock(async () => {
    const calls = []; const views = []
    const r = create((_url, init) => { const d = deferred(); calls.push({ d, signal: init.signal }); return d.promise }, v => views.push(v))
    try {
      const p1 = r.refresh('resume'); const p2 = r.refresh('resume')
      const state = { calls: calls.length, firstAborted: calls[0].signal.aborted }
      for (const c of calls) c.d.resolve(reply())
      await Promise.all([p1, p2]); return state
    } finally { r.dispose() }
  })
}
async function rejected(create, status) {
  return isolatedClock(async () => {
    let signal, bodyReads = 0; const views = []
    const r = create(async (_url, init) => { signal = init.signal; return { status, json: async () => { bodyReads++; return snapshot } } }, v => views.push(v))
    try { await r.refresh(); return { kind: views.at(-1).kind, aborted: signal.aborted, bodyReads } }
    finally { r.dispose() }
  })
}
async function fingerprint(create) {
  const result = deferred(); const called = deferred()
  const crypto = { subtle: { digest: () => { called.resolve(); return result.promise } } }
  return isolatedClock(async setNow => {
    const views = []; const r = create(async () => reply(), v => views.push(v))
    try {
      const p = r.refresh(); await called.promise
      setNow(251); result.resolve(new Uint8Array(32).buffer); await p
      return { kind: views.at(-1).kind, fingerprint: views.at(-1).documentFingerprint }
    } finally { r.dispose() }
  }, crypto)
}

test('native monotone deadline rejects delayed response; stale evidence publishes ready', async () => {
  assert.deepEqual(await deadline(native), { kind: 'unavailable', aborted: true })
  assert.deepEqual(await deadline(stale), { kind: 'ready', aborted: false })
})
test('native resume coalesces; stale evidence starts and aborts a redundant read', async () => {
  assert.deepEqual(await resume(native), { calls: 1, firstAborted: false })
  assert.deepEqual(await resume(stale), { calls: 2, firstAborted: true })
})
test('native 401 cancels unread body; stale evidence does not abort', async () => {
  assert.deepEqual(await rejected(native, 401), { kind: 'signed-out', aborted: true, bodyReads: 0 })
  assert.deepEqual(await rejected(stale, 401), { kind: 'signed-out', aborted: false, bodyReads: 0 })
})
test('native 503 cancels unread body; stale evidence does not abort', async () => {
  assert.deepEqual(await rejected(native, 503), { kind: 'unavailable', aborted: true, bodyReads: 0 })
  assert.deepEqual(await rejected(stale, 503), { kind: 'unavailable', aborted: false, bodyReads: 0 })
})
test('native fingerprint past monotone cap is null; stale evidence retains late fingerprint', async () => {
  assert.deepEqual(await fingerprint(native), { kind: 'ready', fingerprint: null })
  assert.deepEqual(await fingerprint(stale), { kind: 'ready', fingerprint: '0'.repeat(64) })
})
test('both readers preserve nominal synthetic read without crypto', async () => {
  for (const create of [native, stale]) {
    await isolatedClock(async () => {
      const views = []; const r = create(async () => reply(), v => views.push(v))
      try { await r.refresh(); assert.equal(views.at(-1).kind, 'ready'); assert.equal(views.at(-1).documentFingerprint, null) }
      finally { r.dispose() }
    })
  }
})
