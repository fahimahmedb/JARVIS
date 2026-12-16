import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { parseConsultation } from './m05-consultation-core.ts'

const status = JSON.parse(readFileSync(new URL('./status.json', import.meta.url), 'utf8'))
const bytes = readFileSync(new URL('./fixture.json', import.meta.url))
const document = JSON.parse(bytes)
const envelope = {scope:status.scope, status, document,
  document_sha256:createHash('sha256').update(bytes).digest('hex'),
  environment:'SYNTHETIC_DEV_ONLY', execution:'UNKNOWN', verified_completion:'UNKNOWN'}

test('native block kind and null survive exact core parsing without effect claims', () => {
  const parsed = parseConsultation(envelope)
  assert.ok(parsed)
  assert.deepEqual(parsed.status.raw_tasks, [['blocked','blocked',3,'SYNTHETIC_KIND_ONLY',8], ['unknown','blocked',2,null,null]])
  assert.equal(parsed.status.verified_completion,'UNKNOWN')
  assert.equal(parsed.status.stop_barrier,'UNKNOWN')
  assert.equal(parsed.status.quiescence,'UNKNOWN')
  assert.equal(parsed.execution,'UNKNOWN')
  assert.ok(!JSON.stringify(parsed).includes('SYNTHETIC_REASON_NOT_EXPORTED'))
})
test('sixth reason field is outside the native consumer contract', () => {
  const invalid = structuredClone(envelope)
  invalid.status.raw_tasks[0].push('STOP_EFFECT_OUTCOME_UNKNOWN')
  assert.equal(parseConsultation(invalid),null)
})
test('non-string block kind is refused, rather than coerced', () => {
  const invalid = structuredClone(envelope)
  invalid.status.raw_tasks[0][3] = {reason:'STOP_EFFECT_OUTCOME_UNKNOWN'}
  assert.equal(parseConsultation(invalid),null)
})
test('raw block kind does not permit a verified completion claim', () => {
  const invalid = structuredClone(envelope)
  invalid.status.verified_completion = 'DONE_VERIFIED'
  assert.equal(parseConsultation(invalid),null)
})
