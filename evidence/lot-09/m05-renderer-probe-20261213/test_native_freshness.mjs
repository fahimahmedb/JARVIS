import { strict as assert } from 'node:assert'
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { buildInputs, recordProduct, outputIntact, productCurrent } from './freshness.mjs'

function fixture(t) {
  const source = mkdtempSync(join(tmpdir(), 'm05-native-'))
  t.after(() => rmSync(source, { recursive: true, force: true }))
  const out = join(source, 'apps/desktop/dist-webapp')
  mkdirSync(join(out, 'assets'), { recursive: true })
  writeFileSync(join(out, 'index.html'), '<script src="/assets/main.js"></script>')
  const chunk = join(out, 'assets/main.js')
  writeFileSync(chunk, 'console.log("fixture")')
  const inputs = buildInputs(source, 'webapp')
  recordProduct({ source, product: 'webapp', out, inputs })
  return { source, product: 'webapp', out, chunk }
}
// Candidate predicate for an already admitted artifact, not proof of provenance.
function localGate(out) {
  return existsSync(join(out, 'index.html')) && !existsSync(join(out, '.hermes-stale')) && outputIntact(out, 'webapp')
}
test('native intact receipt, current fixture and local gate', t => {
  const f = fixture(t); assert.equal(outputIntact(f.out, 'webapp'), true)
  assert.equal(productCurrent(f), true); assert.equal(localGate(f.out), true)
})
test('missing chunk after receipt is refused', t => {
  const f = fixture(t); rmSync(f.chunk); assert.equal(localGate(f.out), false)
  assert.equal(productCurrent(f), false)
})
test('modified chunk after receipt is refused', t => {
  const f = fixture(t); writeFileSync(f.chunk, 'changed'); assert.equal(localGate(f.out), false)
})
test('missing receipt is refused', t => {
  const f = fixture(t); rmSync(join(f.out, 'hermes-build.json')); assert.equal(localGate(f.out), false)
})
test('stale marker needs distinct guard', t => {
  const f = fixture(t); writeFileSync(join(f.out, '.hermes-stale'), 'stale')
  assert.equal(outputIntact(f.out, 'webapp'), true); assert.equal(productCurrent(f), false)
  assert.equal(localGate(f.out), false)
})
test('wrong product is refused', t => {
  const f = fixture(t); assert.equal(outputIntact(f.out, 'desktop'), false)
})
test('new receipt over incomplete content does not prove provenance', t => {
  const f = fixture(t); rmSync(f.chunk)
  recordProduct({ ...f, inputs: buildInputs(f.source, 'webapp') })
  assert.equal(localGate(f.out), true)
  assert.equal(existsSync(f.chunk), false)
})
