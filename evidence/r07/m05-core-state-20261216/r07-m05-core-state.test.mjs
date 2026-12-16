import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { parseConsultation, createConsultationReader } from './m05-consultation-core.ts'
import { summarizeProjection, canDiscloseProjection, receiveConsultation, toggleProof, isProofOpen } from './m05-consultation-summary.ts'

const document = JSON.parse(readFileSync(new URL('./m05-fixture.json', import.meta.url), 'utf8'))
const scope = ['synthetic', 'project-1', 'session-1']
const payload = () => ({
  scope: [...scope],
  status: {
    source: 'PINNED_CLOSED_DEV', scope: [...scope], source_sha256: 'a'.repeat(64),
    captured_at: 1700000000000, observed_at: 1700000000001, freshness: 'UNKNOWN',
    fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'ABSENT_OBSERVED',
    raw_tasks: [], execution: 'UNKNOWN', stop_barrier: 'UNKNOWN',
    quiescence: 'UNKNOWN', verified_completion: 'UNKNOWN'
  },
  document, document_sha256: document.source_sha256,
  environment: 'SYNTHETIC_DEV_ONLY', execution: 'UNKNOWN', verified_completion: 'UNKNOWN'
})
const initial = () => ({ view: { kind: 'loading' }, openKey: null })

test('core parser accepts only the pinned synthetic DEV status envelope', () => {
  assert.ok(parseConsultation(payload()))
  const mismatch = payload()
  mismatch.status.scope[0] = 'other-project'
  assert.equal(parseConsultation(mismatch), null)
  const badTask = payload()
  badTask.status.raw_tasks = [['task', 'state', 'not-an-int', null, null]]
  assert.equal(parseConsultation(badTask), null)
})

test('fake GET /api/status produces a fingerprinted ready view consumed by the exact M05 projection parser', async () => {
  const published = [], calls = []
  const reader = createConsultationReader(async (url, options) => {
    calls.push({url, options})
    return { status: 200, json: async () => payload() }
  }, view => published.push(view))
  await reader.refresh()
  assert.deepEqual(published.map(x => x.kind), ['loading', 'ready'])
  assert.equal(calls.length, 1)
  assert.equal(calls[0].url, '/api/status')
  assert.deepEqual({method:calls[0].options.method,credentials:calls[0].options.credentials,
    cache:calls[0].options.cache,redirect:calls[0].options.redirect},
    {method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error'})
  assert.ok(calls[0].options.signal instanceof AbortSignal)
  const view = published[1]
  assert.match(view.documentFingerprint, /^[a-f0-9]{64}$/)
  assert.equal(view.documentFingerprint, createHash('sha256').update(JSON.stringify(document)).digest('hex'))
  assert.equal(summarizeProjection(view.snapshot.document).kind, 'reported')
  assert.equal(canDiscloseProjection(view.snapshot.document), true)
  let state = receiveConsultation(initial(), view)
  state = toggleProof(state, view)
  assert.equal(isProofOpen(state), true)
  reader.dispose()
})

test('401 is surfaced as signed-out and is not retried', async () => {
  const published = []; let calls = 0
  const reader = createConsultationReader(async () => { calls++; return {status:401} }, view => published.push(view))
  await reader.refresh()
  reader.dispose()
  assert.deepEqual(published.map(x => x.kind), ['loading', 'signed-out'])
  assert.equal(calls, 1)
})

test('non-200 response is unavailable and is not retried', async () => {
  const published = []; let calls = 0
  const reader = createConsultationReader(async () => { calls++; return {status:503} }, view => published.push(view))
  await reader.refresh()
  reader.dispose()
  assert.deepEqual(published.map(x => x.kind), ['loading', 'unavailable'])
  assert.equal(calls, 1)
})

test('malformed scope payload fails closed to unavailable', async () => {
  const published = []
  const bad = payload(); bad.status.scope[1] = ''
  const reader = createConsultationReader(async () => ({status:200,json:async()=>bad}), view => published.push(view))
  await reader.refresh()
  reader.dispose()
  assert.deepEqual(published.map(x => x.kind), ['loading', 'unavailable'])
})

test('suspend aborts an in-flight read and ignores its late success', async () => {
  const published = []; let resolveFetch; let signal
  const reader = createConsultationReader(async (_url, options) => {
    signal = options.signal
    return await new Promise(resolve => { resolveFetch = resolve })
  }, view => published.push(view))
  const pending = reader.refresh()
  reader.suspend()
  assert.equal(signal.aborted, true)
  resolveFetch({status:200,json:async()=>payload()})
  await pending
  reader.dispose()
  assert.deepEqual(published.map(x => x.kind), ['loading', 'unavailable'])
})

test('dispose aborts an in-flight read and prevents any late publication', async () => {
  const published = []; let resolveFetch; let signal
  const reader = createConsultationReader(async (_url, options) => {
    signal = options.signal
    return await new Promise(resolve => { resolveFetch = resolve })
  }, view => published.push(view))
  const pending = reader.refresh()
  reader.dispose()
  assert.equal(signal.aborted, true)
  resolveFetch({status:200,json:async()=>payload()})
  await pending
  assert.deepEqual(published.map(x => x.kind), ['loading'])
})
