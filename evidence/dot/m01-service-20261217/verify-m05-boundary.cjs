'use strict';
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { stripTypeScriptTypes } = require('node:module');
const { readFileSync } = require('node:fs');
const { readIncident, showReport } = require('./reader.cjs');
const args = process.argv.slice(2);
assert.equal(args.length, 3, 'Usage: node verify-m05-boundary.cjs R3_OVERLAY STATUS_ONLY_DIFF M04_PRODUCER_OUTPUT');
const hash = (algorithm, bytes) => createHash(algorithm).update(bytes).digest('hex');
const blob = value => {
  const b = Buffer.from(value);
  return hash('sha1', Buffer.concat([Buffer.from('blob ' + b.length + '\0'), b]));
};
const pins = {
  overlay: '59778c3d3cb49ac29ff8e44cc5d911c836a53ea0',
  status: '262b772a569f93200af7d250679a31d6da953aeb',
  produced: '55c8921364e9320654301ccce9839a388cf63322',
  core: 'b98e569f635597d8f5cf5a63660de4f85ee58592',
  amended: 'ad781a048db40b3964ae8443d3ffdc5aaa622ec4',
  summary: '920e255b6fe025a6c6880050775bdf6d9957e330'
};
function exact(path, sha) {
  const input = readFileSync(path);
  assert.equal(blob(input), sha, 'Unexpected source revision');
  return input.toString('utf8');
}
const overlay = exact(args[0], pins.overlay);
const status = exact(args[1], pins.status);
const produced = JSON.parse(exact(args[2], pins.produced));
function filePatch(text, filename) {
  const path = 'apps/desktop/src/app/shell/' + filename;
  const matches = text.split(/(?=^diff --git )/m).filter(part =>
    part.split('\n')[0] === 'diff --git a/' + path + ' b/' + path);
  assert.equal(matches.length, 1, 'Expected one pinned patch fragment');
  return matches[0];
}
function extract(text, filename) {
  return filePatch(text, filename).split('\n').filter(line => /^\+/.test(line) && !line.startsWith('+++ '))
    .map(line => line.slice(1)).join('\n') + '\n';
}
function apply(original, delta) {
  assert.ok(original.endsWith('\n'));
  const prior = original.slice(0, -1).split('\n');
  const chunks = delta.trimEnd().split(/(?=^@@ )/m).slice(1);
  assert.ok(chunks.length > 0);
  let current = 0;
  const out = [];
  for (const hunk of chunks) {
    const [header, ...edits] = hunk.split('\n');
    if (edits.at(-1) === '') edits.pop();
    const m = /^@@ -(\d+),(\d+) \+(\d+),(\d+) @@/.exec(header);
    assert.ok(m, 'Only the current pinned unified diff is supported');
    const [, from, preLength, to, postLength] = m.map(Number);
    assert.ok(from - 1 >= current);
    out.push(...prior.slice(current, from - 1));
    current = from - 1;
    assert.equal(out.length, to - 1);
    for (const line of edits) {
      assert.ok([' ', '+', '-'].includes(line[0]));
      if (line[0] !== '+') assert.equal(prior[current++], line.slice(1));
      if (line[0] !== '-') out.push(line.slice(1));
    }
    assert.equal(current, from - 1 + preLength);
    assert.equal(out.length, to - 1 + postLength);
  }
  out.push(...prior.slice(current));
  return out.join('\n') + '\n';
}
const name = 'm05-consultation-core.ts';
const original = extract(overlay, name);
const amended = apply(original, filePatch(status, name));
const summary = extract(overlay, 'm05-consultation-summary.ts');
function modules(code, pin, exports) {
  assert.equal(blob(code), pin);
  const lowered = stripTypeScriptTypes(code, { mode: 'strip' }).replace(/^export /gm, '');
  assert.ok(!/^import |\brequire\(/m.test(lowered), 'Unexpected runtime loader');
  // Call only pure parse/presentation entrypoints, never the reader or runtime.
  return new Function(lowered + '\nreturn { ' + exports.join(', ') + ' };')();
}
const oldCore = modules(original, pins.core, ['parseConsultation']);
const newCore = modules(amended, pins.amended, ['parseConsultation']);
const s = modules(summary, pins.summary, ['canDiscloseProjection', 'receiveConsultation', 'toggleProof', 'isProofOpen']);
const wire = produced.wires[1];
assert.equal(hash('sha256', wire), produced.sha256[1]);
const document = JSON.parse(wire);
const source = { scope: ['fixture', 'B', 'documentary-consumer'], execution: 'UNKNOWN', verified_completion: 'UNKNOWN' };
const nominal = {
  ...source, environment: 'SYNTHETIC_DEV_ONLY',
  status: { ...source, source: 'PINNED_CLOSED_DEV', source_sha256: hash('sha256', 'fixture previous status'),
    captured_at: 1700000000, observed_at: 1700000001, freshness: 'UNKNOWN',
    fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'PRESENT_OBSERVED',
    raw_tasks: [['document-B', 'PENDING', 0, null, null]], stop_barrier: 'UNKNOWN', quiescence: 'UNKNOWN' },
  document, document_sha256: produced.sha256[1]
};
const liveLikeNominal = { kind: 'ready', snapshot: nominal, documentFingerprint: hash('sha256', JSON.stringify(document)) };
const opened = s.toggleProof({view:liveLikeNominal, openKey:null}, liveLikeNominal);
const observations = [];
function check(name, passed) {
  assert.ok(passed, name);
  observations.push(name);
}
check('exact_R3_accepts_B_and_can_open_previous_proof', oldCore.parseConsultation(nominal) === nominal
  && newCore.parseConsultation(nominal) === nominal && s.isProofOpen(opened));
const trace = [
  'M01/1 D1 P1 O1', '2026-12-01T22:00Z READY D1 P1 S1',
  '2026-12-01T22:01Z READ D1 P1 S1', '2026-12-01T22:02Z UNCERTAIN O1',
  '2026-12-01T22:03Z DOWN D1 P1 S1', '2026-12-01T22:04Z READY D1 P1 S2',
  '2026-12-01T22:05Z READ D1 P1 S2'
].join('\n');
const projection = readIncident(trace);
const text = showReport(projection);
check('transport_recovers_but_documentary_effect_remains_uncertain',
  projection.link === 'READ_OBSERVED' && projection.consumer === 'ON_HOLD' && projection.holds.includes('UNCERTAIN'));
check('human_constat_is_not_a_document_projection',
  oldCore.parseConsultation(text) === null && newCore.parseConsultation(text) === null
  && newCore.parseConsultation({ ...nominal, document: text }) === null
  && !s.canDiscloseProjection(text));
/*
 * One EXPLICIT synthetic scenario, not an adapter or authorization rule:
 * in this fixture alone O1 refers to the same documentary task 'document-B'.
 * A consumer receipt would have to prove that binding in reality.
 * Never infer the document outcome or update the task from a link event.
 */
const withoutDocument = { ...nominal, document: null, document_sha256: null,
  document_notice: 'DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN' };
check('old_R3_rejects_status_only_new_candidate_accepts',
  oldCore.parseConsultation(withoutDocument) === null
  && newCore.parseConsultation(withoutDocument) === withoutDocument);
check('unknown_readout_preserves_raw_pending_and_does_not_assert_execution',
  withoutDocument.status === nominal.status && withoutDocument.status.raw_tasks[0][1] === 'PENDING'
  && withoutDocument.execution === 'UNKNOWN' && withoutDocument.verified_completion === 'UNKNOWN');
check('machine_snapshot_rejects_incident_note_as_an_extra_field',
  newCore.parseConsultation({ ...withoutDocument, incidentNote: text }) === null);
const readonlyNotice = { kind: 'ready', snapshot: withoutDocument, documentFingerprint: null };
const onHold = s.receiveConsultation(opened, readonlyNotice);
check('no_old_detail_visible_on_uncertain_effect',
  !s.isProofOpen(onHold) && s.toggleProof(onHold, readonlyNotice) === onHold);
const later = s.receiveConsultation(onHold, liveLikeNominal);
check('matching_document_does_not_reopen_detail', !s.isProofOpen(later));
check('no_substitute_scope',
  newCore.parseConsultation({ ...withoutDocument, scope: ['fixture', 'C', 'documentary-consumer'] }) === null);
check('no_inferred_success',
  newCore.parseConsultation({ ...withoutDocument, verified_completion: 'COMPLETE' }) === null);
const conflicting = { ...withoutDocument, document, document_sha256: nominal.document_sha256 };
check('no_document_with_refusal_notice', newCore.parseConsultation(conflicting) === null);
console.log(JSON.stringify({ node: process.version, observations, pins,
  disposition: 'DEV_PRESENTATION_ONLY', hostActions: 0, networkReads: 0 }, null, 2));
