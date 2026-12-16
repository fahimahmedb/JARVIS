/** M05 distinct admitted-looking synthetic paths, same bytes. Pure local functions only. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { summarizeProjection, canDiscloseProjection, receiveConsultation, isProofOpen, toggleProof } from './m05-consultation-summary.ts';
import { fingerprintDocument } from './fingerprint-harness.ts';

const digest = (algorithm, value) => createHash(algorithm).update(value).digest('hex');
const blob = value => {
  const b = Buffer.from(value);
  return digest('sha1', Buffer.concat([Buffer.from(`blob ${b.length}\0`), b]));
};
const pins = {
  'm05-consultation-summary.ts': '920e255b6fe025a6c6880050775bdf6d9957e330',
  'fingerprint-slice.ts': '4b58d65a2c685e67129600ba27773d5ecf07c0cc',
};
function verifyPins() {
  for (const [file, pin] of Object.entries(pins)) {
    const raw = readFileSync(new URL(file, import.meta.url));
    assert.equal(blob(raw), pin);
    console.log('PIN', file, pin);
  }
  const source = readFileSync(new URL('fingerprint-slice.ts', import.meta.url), 'utf8');
  assert.equal(readFileSync(new URL('fingerprint-harness.ts', import.meta.url), 'utf8'),
    'type Dict = Record<string, unknown>\n' + source + 'export { fingerprintDocument }\n');
}
let count = 0;
function test(name, fn) { fn(); count++; console.log('PASS', name); }
const commonMarker = 'COMMON_DOCUMENT_MARKER';
const uniqueMarker = 'UNIQUE_DOCUMENT_MARKER';
function documentBytes(marker, length) {
  return Buffer.from(marker + '\n' + 'x'.repeat(length - marker.length - 1), 'ascii');
}
const common = documentBytes(commonMarker, 17000);
const unique = documentBytes(uniqueMarker, 80);
function projection(path, raw, marker) {
  assert.equal(raw.subarray(0, marker.length).toString('ascii'), marker);
  assert.equal(raw.toString('ascii').split(marker).length, 2);
  assert.ok(!raw.includes('ABSENT_LITERAL'));
  return {
    commit: 'a'.repeat(40), path,
    source_blob: blob(raw), source_sha256: digest('sha256', raw),
    source_bytes: raw.length, segment_count: Math.ceil(raw.length / 16384),
    controller_coverage: 'COMPLETE_VERIFIED', model_coverage: 'EXCERPTS_ONLY',
    search_semantics: 'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',
    searches: [
      { query: marker, matching_lines: 1, shown: 1, omitted: 0,
        selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [{ line: 1, column: 1,
          excerpt_start_column: 1, excerpt: marker, excerpt_truncated: false,
          start_byte: 0, end_byte: marker.length, pages: [0] }] },
      { query: 'ABSENT_LITERAL', matching_lines: 0, shown: 0, omitted: 0,
        selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [] },
    ],
  };
}
const a = projection('docs/a.txt', common, commonMarker);
const b = projection('evidence/b.txt', common, commonMarker);
const c = projection('brief.txt', unique, uniqueMarker);
const original = JSON.stringify([a,b,c]);
const reported = d => {
  const s = summarizeProjection(d);
  assert.equal(s.kind, 'reported');
  return s;
};
const withoutPath = ({ path, ...other }) => other;
const fp = async d => fingerprintDocument(d, new AbortController().signal);
const scope = ['fixture', 'm05', 'readonly'];
const ready = (d, fingerprint, advertised = 'b'.repeat(64)) => ({ kind: 'ready',
  snapshot: { scope, document: d, document_sha256: advertised }, documentFingerprint: fingerprint });
const initial = () => ({ view: { kind: 'unavailable' }, openKey: null });
const loading = () => ({ kind: 'loading' });
const open = v => toggleProof(receiveConsultation(initial(), v), v);
const refresh = (p, v) => receiveConsultation(receiveConsultation(p, loading()), v);

console.log('NODE', process.version);
verifyPins();
const [fa,fb,fc] = await Promise.all([fp(a),fp(b),fp(c)]);
const cloneA = structuredClone(a);
const fa2 = await fp(cloneA);
// All three WebCrypto computations must actually complete; null is not counted as success.
test('01_distinct_paths_same_exact_bytes_and_projection_fields', () => {
  assert.notEqual(a.path,b.path); assert.deepEqual(withoutPath(a),withoutPath(b));
  assert.equal(a.source_blob,b.source_blob); assert.equal(a.source_sha256,b.source_sha256);
  assert.notEqual(a.source_blob,c.source_blob);
});
test('02_exact_summary_keeps_each_path_and_same_other_results', () => {
  const sa=reported(a), sb=reported(b), sc=reported(c);
  assert.equal(sa.path,a.path); assert.equal(sb.path,b.path); assert.equal(sc.path,c.path);
  assert.deepEqual(withoutPath(sa),withoutPath(sb)); assert.notEqual(sa.sourceBlob,sc.sourceBlob);
});
test('03_each_projection_raw_schema_is_eligible_without_business_claim', () => {
  for (const d of [a,b,c]) {
    assert.equal(canDiscloseProjection(d),true); const s=reported(d);
    assert.equal(s.searches[1].matchingLines,0);
    assert.equal(s.modelReceipt,'UNKNOWN'); assert.equal(s.ownerReading,'UNKNOWN');
    assert.equal(s.businessVerdict,'UNKNOWN');
  }
});
test('04_exact_fingerprint_matches_independent_crypto_oracle', () => {
  for (const [d,f] of [[a,fa],[b,fb],[c,fc],[cloneA,fa2]]) {
    assert.match(f,/^[a-f0-9]{64}$/);
    assert.equal(f,digest('sha256',JSON.stringify(d)));
  }
  assert.equal(fa,fa2); assert.notEqual(fa,fb); assert.notEqual(fa,fc); assert.notEqual(fb,fc);
});
// Deliberately hold the advertised projection pin constant to isolate the decoded-path difference.
// This models a presentation counterfactual, NOT a valid server authorization or evidence claim.
const va=ready(a,fa), vb=ready(b,fb), vc=ready(c,fc), va2=ready(cloneA,fa2);
const aOpen=open(va);
test('05_same_document_continuous_refresh_restores_only_preference', () => {
  assert.ok(isProofOpen(aOpen));
  const p=receiveConsultation(aOpen,loading()); assert.ok(!isProofOpen(p));
  assert.ok(isProofOpen(receiveConsultation(p,va2)));
});
test('06_path_only_change_clears_detail_despite_equal_advertised_pins', () => {
  assert.equal(va.snapshot.document_sha256,vb.snapshot.document_sha256);
  const p=refresh(aOpen,vb);
  assert.equal(p.view.snapshot.document.path,b.path); assert.equal(p.openKey,null); assert.ok(!isProofOpen(p));
});
const bClosed=refresh(aOpen,vb);
test('07_old_A_handler_cannot_open_new_B', () => {
  assert.strictEqual(toggleProof(bClosed,va),bClosed); assert.ok(!isProofOpen(bClosed));
});
const bOpen=toggleProof(bClosed,vb);
test('08_manual_B_open_is_distinct_and_return_to_A_is_closed', () => {
  assert.ok(isProofOpen(bOpen)); assert.notEqual(bOpen.openKey,aOpen.openKey);
  const p=refresh(bOpen,va2); assert.equal(p.openKey,null); assert.ok(!isProofOpen(p));
});
test('09_direct_B_to_C_and_back_to_B_never_inherit_detail', () => {
  const p=receiveConsultation(bOpen,vc); assert.equal(p.openKey,null);
  const q=toggleProof(p,vc); assert.ok(isProofOpen(q)); assert.ok(!isProofOpen(refresh(q,vb)));
});
test('10_realistic_different_advertised_hashes_also_close_detail', () => {
  const x=ready(a,fa,digest('sha256',JSON.stringify(a)));
  const y=ready(b,fb,digest('sha256',JSON.stringify(b)));
  assert.notEqual(x.snapshot.document_sha256,y.snapshot.document_sha256);
  assert.ok(!isProofOpen(refresh(open(x),y)));
});
test('11_missing_fingerprint_keeps_manual_view_only_never_auto_reopens', () => {
  const x=ready(a,null), y=ready(b,null);
  const p=open(x); assert.ok(isProofOpen(p));
  assert.ok(!isProofOpen(refresh(p,y)));
  assert.ok(!isProofOpen(refresh(p,x)));
  assert.ok(!isProofOpen(receiveConsultation(p,y)));
  assert.ok(isProofOpen(open(y)));
});
test('12_missing_fingerprint_after_valid_read_clears_preference', () => {
  const p=refresh(aOpen,ready(a,null)); assert.equal(p.openKey,null); assert.ok(!isProofOpen(p));
});
test('13_unavailable_or_signed_out_between_identical_reads_clears', () => {
  for(const kind of ['unavailable','signed-out']) {
    const p=receiveConsultation(aOpen,{kind}); assert.equal(p.openKey,null);
    assert.ok(!isProofOpen(receiveConsultation(p,va2)));
  }
});
test('14_no_input_mutation_no_claim_of_mission_coverage', () => {
  assert.equal(JSON.stringify([a,b,c]),original);
  for (const d of [a,b,c]) {
    const s=reported(d); assert.equal(s.controllerCoverage,'COMPLETE_VERIFIED');
    assert.equal(s.modelCoverage,'EXCERPTS_ONLY'); assert.equal(s.businessVerdict,'UNKNOWN');
    assert.ok(!Object.hasOwn(s,'missionCoverage'));
  }
});
console.log('FINGERPRINTS', JSON.stringify({a:fa,b:fb,c:fc}));
verifyPins();
assert.equal(count,14);
console.log('RESULT 14/14 scoped checks PASS; no source correction required');
console.log('SCOPE exact summary/reducer and fingerprint slice, synthetic projections; no reader/fetch/HTTP, browser, React, native stock or actual grant');
