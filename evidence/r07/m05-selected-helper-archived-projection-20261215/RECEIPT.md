# R07 — PASS_SCOPE_R07_ARCHIVED_PROJECTION_TO_M05_SELECTED_HELPER_DEV_ONLY
2026-12-15. Consumer M05. Replacement chat after R07 terminal #7720395076; independent local component composition prompted by M05 selection #7720518986 (not a build, adoption or review).

## Exact inputs and isolation
- Initial and prepublication main d8e3a3b80f979d3db49741bd7862a57bf6addaab; M04 bridge e77afaed5b0722eb708af82a577d1851cda19d8b and M06 verifier b378c99e4814f1982f9f681756fd27730f98653a on main. Existing DEV composition #7719438094 and postmerge #7719672399 reused; no producer/verifier replay.
- Source receipt https://github.com/fahimahmedb/JARVIS/blob/4685a8ac92a9d94a1825a7859c9dda24812dd93d/evidence/r07/native-common-cuts-pr81-composition-20261215/RECEIPT.md blob 277efc0dea50f160b07aeb956e90bbe8416632a7. Decoded 22373-byte gzip in read-only connector scratch, checked CRC32 and ISIZE; both candidate-joint-bundle.json and predecessor-joint-bundle.json decoded to same displayed JSON. Local exact bundle.json 2049 bytes, Git blob ff4d7ca31a8ab9d8eeaae08954d52b0942061149. No new cryptographic SHA256 of entire gzip claimed.
- Selected M05 helper https://github.com/fahimahmedb/JARVIS/blob/6da785281fa2b71ba9f5baecd3749139e9729127/evidence/r09/m05-consultation-scalar-cost-20261215/candidate.ts blob b9605d4a47bd78f4f8f96987a9fae88882446bde, 17049 bytes, copied exactly and locally rehashed. Selection only, not assembled/adopted into M05 active branch. Prior R09 benchmark and transverse #7720493456 not rerun or reviewed.
- Linux Chat local private 0700 /tmp scratch, Node v22.16.0, experimental type stripping; only actual pure helper imported (type-only import erased), no HTTP core, server, UI, browser, model, Oracle/Mac, actual project, shared state or credentials. No claim OS-grade sandbox or live admission. Pins checked pre/post by test.
- #21 pre-execution observation (1024 comments) had no new R07 claim observed after #7720395076. After test, observed #7720573886 in 1027 comments: another R07 claims exact archived bundle on baseline helper and HTTP core, explicitly not candidate R09. Do not duplicate its baseline/core or closure test; leave that claim to its author. Physical chat status UNKNOWN. Existing selected-helper-only result preserved independently on unique support branch, no further overlapping tests.

## Executed result
PID 445, command `node --experimental-strip-types test.mjs`, exit 0. Seven scenario checks; not seven independent production tests. Nominal archived projection accepted (`reported`, raw disclosure true), identity agrees with independent receipt; all modelReceipt/ownerReading/businessVerdict UNKNOWN. Whole bundle and bare independent receipt refused as wrong-layer inputs. Adding receipt to projection or nested match, or injected PASS/authority fields, allows reported projection summary but not raw disclosure; verdicts stay UNKNOWN. The previously demonstrated common UTF-8 cut contradiction, newly consumed by the selected helper, gives unknown/no disclosure. No old producer, core, M05 or R09 campaign replayed.
Decision: CONNECT existing projection seam; preserve independent receipt separately. No new wrapper, patch, selection override or gate; no runtime qualification or UI evidence. M05 can consume this exact helper result when its own assembly is admissible. T04 BLOCK_REAL_M04_ADMISSION/T03 NON_EXECUTED and M05 build/browser restrictions unchanged. R07 will not reopen baseline/core claim or shared admission. Additional cost engaged 0 EUR; no change to main, ETAT, consumer branch, authority or activation. No independent review claimed.

## Reproduction
Extract candidate-joint-bundle.json from archived receipt (base64 gzip JSON mapping file names to base64 bytes) as bundle.json, copy candidate.ts at exact pinned commit, stage only in clean private scratch. Run command above. Exact test.mjs Git blob 23074c36687b74c9cc59fddd742b294be3a98ea9, terminal.log Git blob 544ad5294c7c0c84e269e8d5e9cd7acce2f732e7. Script and terminal below.

```js
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {summarizeProjection,canDiscloseProjection} from './candidate.ts';
const gitBlob = b => createHash('sha1').update(`blob ${b.length}\0`).update(b).digest('hex');
const pins = {'candidate.ts':'b9605d4a47bd78f4f8f96987a9fae88882446bde','bundle.json':'ff4d7ca31a8ab9d8eeaae08954d52b0942061149'};
const checkPins=()=>{for(const [p,sha] of Object.entries(pins))assert.equal(gitBlob(readFileSync(p)),sha,p)};
checkPins();
const b=JSON.parse(readFileSync('bundle.json','utf8')), d=b.nominal, r=b.receipt;
// The producer and verifier refer to the identical archived source; this is a fixture, not live verification.
assert.equal(d.commit,r.commit); assert.equal(d.path,r.path); assert.equal(d.source_blob,r.blob);
assert.equal(d.source_sha256,r.text_sha256); assert.equal(d.searches.length,r.verified_batch_query_count);
assert.equal(r.authority_granted,false);assert.equal(r.claim_status,'UNKNOWN');
const unknowns = s=>{assert.equal(s.modelReceipt,'UNKNOWN');assert.equal(s.ownerReading,'UNKNOWN');assert.equal(s.businessVerdict,'UNKNOWN')};
let count=0;
function test(name,input,kind,disclose){const s=summarizeProjection(input),raw=canDiscloseProjection(input);assert.equal(s.kind,kind,name);assert.equal(raw,disclose,name);if(kind==='reported')unknowns(s);console.log(JSON.stringify({name,kind:s.kind,disclose:raw,modelReceipt:s.modelReceipt??null,ownerReading:s.ownerReading??null,businessVerdict:s.businessVerdict??null}));count++;return s}
const s=test('archived nominal exact',d,'reported',true);
assert.deepEqual(s.searches.map(x=>[x.query,x.matchingLines,x.shown,x.omitted]),[['X',1,1,0],['Z',1,1,0],['é',1,1,0],['absent',0,0,0]]);
assert.equal(s.sourceBlob,r.blob);assert.equal(s.sourceSha256,r.text_sha256);
test('wrong layer whole bundle',b,'unknown',false);
test('wrong layer independent receipt',r,'unknown',false);
test('receipt attached to projection',{...d,receipt:r},'reported',false);
test('untrusted apparent success fields',{...d,claim_status:'PASS',authority_granted:true,modelReceipt:'PASS',ownerReading:'PASS',businessVerdict:'PASS'},'reported',false);
const m=structuredClone(d);m.searches[0].matches[0].pages=[1,2];test('known incompatible shared cut at consumer',m,'unknown',false);
const q=structuredClone(d);q.searches[1].matches[0].independent_receipt=r;test('nested receipt is not raw detail',q,'reported',false);
checkPins();console.log(JSON.stringify({pid:process.pid,node:process.version,checks:count,pins:2,postPins:true,scope:'archived synthetic producer output to exact M05 candidate helper only'}));
```

```text
{"name":"archived nominal exact","kind":"reported","disclose":true,"modelReceipt":"UNKNOWN","ownerReading":"UNKNOWN","businessVerdict":"UNKNOWN"}
{"name":"wrong layer whole bundle","kind":"unknown","disclose":false,"modelReceipt":null,"ownerReading":null,"businessVerdict":null}
{"name":"wrong layer independent receipt","kind":"unknown","disclose":false,"modelReceipt":null,"ownerReading":null,"businessVerdict":null}
{"name":"receipt attached to projection","kind":"reported","disclose":false,"modelReceipt":"UNKNOWN","ownerReading":"UNKNOWN","businessVerdict":"UNKNOWN"}
{"name":"untrusted apparent success fields","kind":"reported","disclose":false,"modelReceipt":"UNKNOWN","ownerReading":"UNKNOWN","businessVerdict":"UNKNOWN"}
{"name":"known incompatible shared cut at consumer","kind":"unknown","disclose":false,"modelReceipt":null,"ownerReading":null,"businessVerdict":null}
{"name":"nested receipt is not raw detail","kind":"reported","disclose":false,"modelReceipt":"UNKNOWN","ownerReading":"UNKNOWN","businessVerdict":"UNKNOWN"}
{"pid":445,"node":"v22.16.0","checks":7,"pins":2,"postPins":true,"scope":"archived synthetic producer output to exact M05 candidate helper only"}
(node:445) ExperimentalWarning: Type Stripping is an experimental feature and might change at any time
(Use `node --trace-warnings ...` to show where the warning was created)
```
