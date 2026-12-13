import { strict as assert } from 'node:assert'
import { createHash } from 'node:crypto'
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, symlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { buildInputs, recordProduct, outputIntact } from './freshness.mjs'
import { verifyRenderer } from './m05_renderer_preflight.mjs'

const pass = 'PASS_SCOPE_RENDERER_RECEIPT_AND_NATIVE_OUTPUT'
function fixture(t) {
  const source = mkdtempSync(join(tmpdir(), 'm05-gate-'))
  t.after(() => rmSync(source, { recursive: true, force: true }))
  const out = join(source, 'apps/desktop/dist-webapp')
  mkdirSync(join(out, 'assets'), { recursive: true })
  writeFileSync(join(out, 'index.html'), '<script src="/assets/main.js"></script>')
  const chunk = join(out, 'assets/main.js')
  writeFileSync(chunk, 'console.log("fixture")')
  const record = () => recordProduct({ source, product: 'webapp', out, inputs: buildInputs(source, 'webapp') })
  record()
  const receipt = join(out, 'hermes-build.json')
  // In this synthetic test the trusted digest is taken before tampering.
  const expectedReceiptSha256 = createHash('sha256').update(readFileSync(receipt)).digest('hex')
  const check = () => verifyRenderer({ out, expectedReceiptSha256, outputIntact })
  return { out, chunk, receipt, record, check }
}
test('intact pre-recorded fixture passes', t => assert.equal(fixture(t).check(), pass))
test('missing trust input blocks', t => {
  const f = fixture(t); assert.equal(verifyRenderer({ out: f.out, outputIntact }), 'BLOCK_TRUST_INPUT')
})
test('deleted chunk blocks', t => {
  const f = fixture(t); rmSync(f.chunk); assert.equal(f.check(), 'BLOCK_OUTPUT_INTEGRITY')
})
test('changed chunk blocks', t => {
  const f = fixture(t); writeFileSync(f.chunk, 'changed'); assert.equal(f.check(), 'BLOCK_OUTPUT_INTEGRITY')
})
test('re-recorded incomplete artifact blocks despite native acceptance', t => {
  const f = fixture(t); rmSync(f.chunk); f.record()
  assert.equal(outputIntact(f.out, 'webapp'), true)
  assert.equal(f.check(), 'BLOCK_RECEIPT_IDENTITY')
})
test('stale marker blocks even if output hash matches', t => {
  const f = fixture(t); writeFileSync(join(f.out, '.hermes-stale'), 'stale')
  assert.equal(outputIntact(f.out, 'webapp'), true); assert.equal(f.check(), 'BLOCK_STALE')
})
test('missing receipt blocks', t => {
  const f = fixture(t); rmSync(f.receipt); assert.equal(f.check(), 'BLOCK_RENDERER_UNREADABLE')
})
test('symlink blocks before native checker follows it', t => {
  const f = fixture(t); rmSync(f.chunk); symlinkSync('../index.html', f.chunk)
  assert.equal(f.check(), 'BLOCK_NONREGULAR_TREE')
})
