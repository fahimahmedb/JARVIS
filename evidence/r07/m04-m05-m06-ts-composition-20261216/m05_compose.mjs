import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { createConsultationReader } from './m05-consultation-core.ts';
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts';

assert.ok(globalThis.crypto?.subtle, 'Node WebCrypto must be available');
const fixture = JSON.parse(await readFile('./fixture.json', 'utf8'));
const projection = fixture.projection;
const scope = ['synthetic-origin', fixture.project, 'synthetic-head'];
const status = {
  source: 'PINNED_CLOSED_DEV',
  scope,
  source_sha256: createHash('sha256').update('synthetic M03 status only').digest('hex'),
  captured_at: 1700000000000,
  observed_at: 1700000001000,
  freshness: 'UNKNOWN',
  fleet_sentinel: 'PRESENT_OBSERVED',
  profile_sentinel: 'PRESENT_OBSERVED',
  raw_tasks: [],
  execution: 'UNKNOWN',
  stop_barrier: 'UNKNOWN',
  quiescence: 'UNKNOWN',
  verified_completion: 'UNKNOWN'
};
const envelope = {
  scope,
  status,
  document: projection,
  document_sha256: createHash('sha256').update(JSON.stringify(projection)).digest('hex'),
  environment: 'SYNTHETIC_DEV_ONLY',
  execution: 'UNKNOWN',
  verified_completion: 'UNKNOWN'
};

const views = [];
let fetchCalls = 0;
let fetchOptions = null;
const reader = createConsultationReader(async (url, options) => {
  fetchCalls += 1;
  assert.equal(url, '/api/status');
  fetchOptions = options;
  return new Response(JSON.stringify(envelope), {
    status: 200,
    headers: {'content-type': 'application/json'}
  });
}, view => views.push(view));

await reader.refresh();
reader.dispose();

assert.equal(fetchCalls, 1);
assert.deepEqual(views.map(v => v.kind), ['loading', 'ready']);
const ready = views[views.length - 1];
assert.equal(ready.kind, 'ready');
assert.match(ready.documentFingerprint, /^[a-f0-9]{64}$/);
assert.equal(fetchOptions.method, 'GET');
assert.equal(fetchOptions.credentials, 'same-origin');
assert.equal(fetchOptions.cache, 'no-store');
assert.equal(fetchOptions.redirect, 'error');

const summary = summarizeProjection(ready.snapshot.document);
assert.equal(summary.kind, 'reported');
assert.equal(summary.path, fixture.path);
assert.equal(summary.segmentCount, 3);
assert.equal(summary.searches.length, 3);
assert.equal(canDiscloseProjection(ready.snapshot.document), true);
assert.equal(summary.modelReceipt, 'UNKNOWN');
assert.equal(summary.ownerReading, 'UNKNOWN');
assert.equal(summary.businessVerdict, 'UNKNOWN');
for (const key of ['freshness', 'execution', 'stop_barrier', 'quiescence', 'verified_completion']) {
  assert.equal(ready.snapshot.status[key], 'UNKNOWN');
}
const quote = ready.snapshot.document.searches[0].matches[0].excerpt;
assert.ok(quote.split(/\s+/).length >= 3);

const traversal = {...projection, path: '../private.txt'};
assert.equal(summarizeProjection(traversal).kind, 'unknown');
assert.equal(canDiscloseProjection(traversal), false);
const emptySegment = {...projection, path: 'docs//fixture.md'};
assert.equal(summarizeProjection(emptySegment).kind, 'unknown');
assert.equal(canDiscloseProjection(emptySegment), false);
const nestedSafe = {...projection, path: 'docs/fixture.md'};
assert.equal(summarizeProjection(nestedSafe).kind, 'reported');

const result = {
  fetchCalls,
  viewKinds: views.map(v => v.kind),
  documentFingerprint: ready.documentFingerprint,
  summary,
  disclosed: canDiscloseProjection(ready.snapshot.document),
  quote,
  scope,
  status: ready.snapshot.status,
  pathTraversalRejected: summarizeProjection(traversal).kind === 'unknown',
  emptySegmentRejected: summarizeProjection(emptySegment).kind === 'unknown',
  nestedSafeAccepted: summarizeProjection(nestedSafe).kind === 'reported'
};
await writeFile('./m05_result.json', JSON.stringify(result, null, 2), 'utf8');

console.log('PASS_M05_EXACT_TS_READER_LOADING_READY_FINGERPRINT');
console.log('PASS_M05_CURRENT_PR94_SUMMARY_PARSER_3_SEARCHES');
console.log('PASS_M05_PATH_TRAVERSAL_AND_EMPTY_SEGMENT_REJECTED');
console.log('PASS_M05_UNKNOWN_AUTHORITY_FIELDS_PRESERVED');