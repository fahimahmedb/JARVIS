import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createConsultationReader } from './m05-consultation-core.ts'

const deferred = () => {
  let resolve, reject
  const promise = new Promise((ok, no) => { resolve = ok; reject = no })
  return { promise, resolve, reject }
}
const pin = 'a'.repeat(64)
const fixture = () => ({
  scope: ['fixture', 'project', 'profile'],
  status: { source: 'PINNED_CLOSED_DEV', scope: ['fixture', 'project', 'profile'],
    source_sha256: pin, captured_at: 1, observed_at: 2, freshness: 'UNKNOWN',
    fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'ABSENT_OBSERVED',
    raw_tasks: [], execution: 'UNKNOWN', stop_barrier: 'UNKNOWN', quiescence: 'UNKNOWN',
    verified_completion: 'UNKNOWN' },
  document: { controller_coverage: 'COMPLETE_VERIFIED', model_coverage: 'EXCERPTS_ONLY',
    source_sha256: pin, path: 'fixture.txt', source_blob: 'fixture', commit: 'fixture', searches: [] },
  document_sha256: pin, environment: 'SYNTHETIC_DEV_ONLY', execution: 'UNKNOWN', verified_completion: 'UNKNOWN'
})
const flush = async () => { for (let i=0; i<10; i++) await Promise.resolve() }
function harness(t, replies) {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const views = [], calls = []
  const reader = createConsultationReader(async (url, options) => {
    calls.push({ url, options })
    if (!replies.length) throw new Error('unexpected extra request')
    return replies.shift()()
  }, v => views.push(v))
  t.after(() => {
    reader.dispose()
    // Assert outside the fetcher: the production reader catches fetch errors.
    assert.equal(replies.length, 0, 'all expected replies consumed')
    for (const { url, options } of calls) {
      assert.equal(url, '/api/status')
      assert.equal(options.method, 'GET')
      assert.equal(options.credentials, 'same-origin')
      assert.equal(options.cache, 'no-store')
      assert.equal(options.redirect, 'error')
    }
  })
  return { reader, calls, views, kinds: () => views.map(v => v.kind), tick: ms => t.mock.timers.tick(ms) }
}
const bodyResponse = body => ({ status: 200, json: () => body.promise })
const nominalResponse = () => ({ status: 200, json: async () => fixture() })
function fakeDigest(t) {
  const wait = deferred()
  const digest = t.mock.method(globalThis.crypto.subtle, 'digest', () => wait.promise)
  return { wait, digest }
}

test('timeout while JSON body pending: clear, abort, reject late ready and no retry', async t => {
  const body = deferred()
  const h = harness(t, [() => bodyResponse(body)])
  const run = h.reader.refresh()
  await flush()
  assert.deepEqual(h.kinds(), ['loading'])
  h.tick(7999)
  assert.deepEqual(h.kinds(), ['loading'])
  h.tick(1)
  assert.deepEqual(h.kinds(), ['loading', 'unavailable'])
  assert.equal(h.calls[0].options.signal.aborted, true)
  body.resolve(fixture())
  await run
  h.tick(16000)
  assert.deepEqual(h.kinds(), ['loading', 'unavailable'])
  assert.equal(h.calls.length, 1)
})

test('new 401 while old JSON body pending: old completion cannot restore data', async t => {
  const body = deferred()
  const h = harness(t, [() => bodyResponse(body), () => ({ status: 401 })])
  const first = h.reader.refresh()
  await flush()
  await h.reader.refresh()
  assert.equal(h.calls[0].options.signal.aborted, true)
  body.resolve(fixture())
  await first
  h.tick(16000)
  assert.deepEqual(h.kinds(), ['loading', 'loading', 'signed-out'])
  assert.equal(h.calls.length, 2)
})

test('dispose during JSON body: abort without publishing or retrying', async t => {
  const body = deferred()
  const h = harness(t, [() => bodyResponse(body)])
  const run = h.reader.refresh()
  await flush()
  h.reader.dispose()
  assert.equal(h.calls[0].options.signal.aborted, true)
  body.resolve(fixture())
  await run
  await h.reader.refresh()
  h.tick(16000)
  assert.deepEqual(h.kinds(), ['loading'])
  assert.equal(h.calls.length, 1)
})

test('suspend while fingerprint pending: abort, no late publication or recheck', async t => {
  const { wait, digest } = fakeDigest(t)
  const h = harness(t, [nominalResponse])
  const run = h.reader.refresh()
  await flush()
  assert.equal(digest.mock.callCount(), 1)
  h.reader.suspend()
  await run
  assert.equal(h.calls[0].options.signal.aborted, true)
  wait.resolve(new Uint8Array(32).buffer)
  await flush()
  h.tick(16000)
  assert.deepEqual(h.kinds(), ['loading', 'unavailable'])
  assert.equal(h.calls.length, 1)
})

test('slow fingerprint degrades only fingerprint after 250ms; late digest does not republish', async t => {
  const { wait, digest } = fakeDigest(t)
  const h = harness(t, [nominalResponse, () => ({ status: 503 })])
  const run = h.reader.refresh()
  await flush()
  assert.equal(digest.mock.callCount(), 1)
  h.tick(249)
  await flush()
  assert.deepEqual(h.kinds(), ['loading'])
  h.tick(1)
  await run
  assert.deepEqual(h.kinds(), ['loading', 'ready'])
  assert.equal(h.views[1].documentFingerprint, null)
  assert.deepEqual(h.views[1].snapshot, fixture())
  wait.resolve(new Uint8Array(32).buffer)
  await flush()
  assert.deepEqual(h.kinds(), ['loading', 'ready'])
  h.tick(7999)
  await flush()
  assert.equal(h.calls.length, 1)
  h.tick(1)
  await flush()
  assert.deepEqual(h.kinds(), ['loading', 'ready', 'loading', 'unavailable'])
  h.tick(16000)
  assert.equal(h.calls.length, 2)
})

test('fingerprint failure degrades only fingerprint; explicit suspend cancels recheck', async t => {
  const { wait, digest } = fakeDigest(t)
  const h = harness(t, [nominalResponse])
  const run = h.reader.refresh()
  await flush()
  assert.equal(digest.mock.callCount(), 1)
  wait.reject(new Error('synthetic digest failure'))
  await run
  assert.deepEqual(h.kinds(), ['loading', 'ready'])
  assert.equal(h.views[1].documentFingerprint, null)
  h.reader.suspend()
  h.tick(16000)
  assert.deepEqual(h.kinds(), ['loading', 'ready', 'unavailable'])
  assert.equal(h.calls.length, 1)
})

test('old fingerprint pending when new read gets 401: late digest cannot reopen source', async t => {
  const { wait, digest } = fakeDigest(t)
  const h = harness(t, [nominalResponse, () => ({ status: 401 })])
  const first = h.reader.refresh()
  await flush()
  assert.equal(digest.mock.callCount(), 1)
  await h.reader.refresh()
  await first
  assert.equal(h.calls[0].options.signal.aborted, true)
  wait.resolve(new Uint8Array(32).buffer)
  await flush()
  h.tick(16000)
  assert.deepEqual(h.kinds(), ['loading', 'loading', 'signed-out'])
  assert.equal(h.calls.length, 2)
})
