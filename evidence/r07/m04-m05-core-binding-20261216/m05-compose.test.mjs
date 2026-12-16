import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parseConsultation } from './m05-consultation-core.ts'

const bound = JSON.parse(readFileSync(new URL('./bound-payload.json', import.meta.url), 'utf8'))
const unguardedContext = JSON.parse(readFileSync(new URL('./unguarded-context.json', import.meta.url), 'utf8'))

test('M04-bound synthetic payload is accepted by the exact M05 core parser', () => {
  const parsed = parseConsultation(bound)
  assert.ok(parsed)
  assert.deepEqual(parsed.scope, ['synthetic-root','project-1','session-1'])
  assert.equal(parsed.status.stop_barrier, 'UNKNOWN')
  assert.equal(parsed.status.quiescence, 'UNKNOWN')
  assert.equal(parsed.status.verified_completion, 'UNKNOWN')
  assert.equal(parsed.document.path, 'fixture.md')
})

test('M05 parser cannot infer a DocumentGrant project mismatch when M04 binding is bypassed', () => {
  // Deliberate counterexample: the document projection has no project field.
  // The exact M05 core parser is a schema gate, not the project authority gate.
  assert.equal(unguardedContext.grant_project, 'project-2')
  assert.deepEqual(unguardedContext.payload.status.scope, ['synthetic-root','project-1','session-1'])
  assert.ok(parseConsultation(unguardedContext.payload))
})

test('outer scope mismatch is rejected', () => {
  const bad = structuredClone(bound)
  bad.scope[1] = 'project-2'
  assert.equal(parseConsultation(bad), null)
})

test('a claimed STOP/quiescence/completion value is rejected rather than promoted', () => {
  for (const [field, value] of [['stop_barrier','CONFIRMED'], ['quiescence','QUIESCENT'], ['verified_completion','TRUE']]) {
    const bad = structuredClone(bound)
    bad.status[field] = value
    assert.equal(parseConsultation(bad), null, field)
  }
})
