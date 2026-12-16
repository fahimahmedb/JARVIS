import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { createConsultationReader } from './m05-consultation-core.ts'

const cap = 1048576
const fixture = (padding = '') => ({
  scope: ['fleet-fixture', 'project-fixture', 'profile-fixture'],
  status: {source:'PINNED_CLOSED_DEV', scope:['fleet-fixture','project-fixture','profile-fixture'],
    source_sha256:'a'.repeat(64), captured_at:1, observed_at:2, freshness:'UNKNOWN',
    fleet_sentinel:'ABSENT_OBSERVED', profile_sentinel:'PRESENT_OBSERVED', raw_tasks:[],
    execution:'UNKNOWN', stop_barrier:'UNKNOWN', quiescence:'UNKNOWN', verified_completion:'UNKNOWN'},
  document:{controller_coverage:'COMPLETE_VERIFIED', model_coverage:'EXCERPTS_ONLY',
    source_sha256:'b'.repeat(64), path:'fixture.txt', source_blob:'c'.repeat(40), commit:'d'.repeat(40),
    searches:[], padding},
  document_sha256:'e'.repeat(64), environment:'SYNTHETIC_DEV_ONLY', execution:'UNKNOWN', verified_completion:'UNKNOWN'
})
const utf8 = s => Buffer.byteLength(JSON.stringify(s.document),'utf8')
const expected = s => createHash('sha256').update(JSON.stringify(s.document),'utf8').digest('hex')
const overhead = utf8(fixture())
function sized(size, multibyte = false) {
  const n = size-overhead
  const pad = multibyte ? 'é'.repeat(Math.floor(n/2)) + 'x'.repeat(n%2) : 'x'.repeat(n)
  const s = fixture(pad)
  assert.equal(utf8(s),size)
  return s
}
async function read(s, fingerprint) {
  const published = [], calls = []
  const reader = createConsultationReader(async (url, options) => {
    calls.push({url, options})
    return new Response(JSON.stringify(s),{status:200, headers:{'content-type':'application/json'}})
  }, v=>published.push(v))
  try {
    await reader.refresh()
    assert.deepEqual(published.map(v=>v.kind),['loading','ready'])
    assert.equal(published[1].documentFingerprint,fingerprint)
    assert.deepEqual(published[1].snapshot,s)
    assert.equal(published[1].snapshot.document_sha256,'e'.repeat(64))
    assert.equal(published[1].snapshot.verified_completion,'UNKNOWN')
    assert.equal(calls.length,1)
    const {url,options}=calls[0]
    assert.equal(url,'/api/status')
    assert.equal(options.method,'GET')
    assert.equal(options.credentials,'same-origin')
    assert.equal(options.cache,'no-store')
    assert.equal(options.redirect,'error')
    assert.ok(options.signal instanceof AbortSignal)
    return published[1].documentFingerprint
  } finally { reader.dispose() }
}

test('native Node WebCrypto hashes decoded Unicode JSON, not the announced source digest',async()=>{
  assert.equal(typeof globalThis.crypto?.subtle?.digest,'function')
  const s=fixture('é漢🙂\n"\\')
  const v=await read(s,expected(s))
  assert.notEqual(v,s.document_sha256)
})
test('exact 1 MiB ASCII accepted and fingerprinted',async()=>{
  const s=sized(cap)
  assert.equal(JSON.stringify(s.document).length,cap)
  await read(s,expected(s))
})
test('one byte over ASCII limit preserves read but disables fingerprint',async()=>{
  const s=sized(cap+1)
  await read(s,null)
})
test('exact 1 MiB UTF-8 accepted although JS string length is smaller',async()=>{
  const s=sized(cap,true)
  assert.ok(JSON.stringify(s.document).length<cap)
  await read(s,expected(s))
})
test('UTF-8 overflow with UTF-16 length below cap disables fingerprint only',async()=>{
  const s=sized(cap+1,true)
  assert.ok(JSON.stringify(s.document).length<cap)
  await read(s,null)
})
test('changed decoded content under same announced source hash changes local fingerprint',async()=>{
  const a=fixture('éA'), b=fixture('éB')
  assert.equal(a.document_sha256,b.document_sha256)
  assert.equal(a.document.source_sha256,b.document.source_sha256)
  const ha=await read(a,expected(a)), hb=await read(b,expected(b))
  assert.notEqual(ha,hb)
})
