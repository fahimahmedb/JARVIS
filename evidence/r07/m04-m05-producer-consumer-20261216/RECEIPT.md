# R07 — M04 producer → M05 consumer composition

Date: 2026-12-16

**Verdict:** `PASS_SCOPE_M04_DOCUMENT_RESULT_TO_M05_SUMMARY_PARSER`  
**Disposition:** `PASS_SCOPE` / `NO_CHANGE_REQUIRED_PRODUCT_CODE` / `PARK_FULL_MODULE_RUNTIME`

## Objective

Verify one previously unclosed composition seam: the M04 document projection producer emits a result that the current M05 consultation summary parser can consume. This is a bounded DEV-only source-slice test. It does not resume the parked M03-origin/M04-controller runtime bridge and does not repeat the prior M05 fixture-only parser tests.

## Publication identity and ownership

- Evidence-only branch: `support/r07-m04-m05-producer-consumer-20261216`.
- Publication base: `main@145d75fae0bf186dba8513878f3a77cf1e903da2`.
- ETAT at publication base: blob `e7b4d2e5138abc53c6dc7f12782d305ffbc0c684`.
- R07 is the assembler only. M04 owns the producer, M05 owns the parser. No consumer branch, product source, PR, `ETAT.md`, mandate, permission, STOP, service or activation was changed.
- Prior R07 parser/core-state receipts are reused as background, not replayed: #7755618198 and #7755741162.

## Collision check against recent R07 work

- R07 #7756046557 (`support/r07-m04-m05-core-binding-20261216`, HEAD `6b4bcb0503a40da1d8bd78f8e81a72692231efcb`) executes the M04 candidate project-binding controller with a stubbed `document_result`, then the exact M05 **core** parser. Its receipt explicitly says the real M04 transport/reader/`document_result` were stubs.
- This lot instead executes the M04 main `document_result` function slice with the pinned memory primitives, then the exact M05 **summary** parser (`summarizeProjection` / `canDiscloseProjection`). No controller candidate, M03 scope fixture, or M05 core parser is re-executed.
- Latest observed R07 publication at reconciliation: #7756068713 (2026-12-16 01:41:05Z), read-only reconciliation of the preceding candidate-controller lot. No later R07 comment was found in the current #21 page; the old chat's actual activity state remains `UNKNOWN`, so no takeover is claimed.

## Pinned sources

- M04 producer: `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, source slice lines 22–87 (`_error`, `_request`, `document_result`).
- M04 document primitives: `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, source slice lines 12–197 (`DocumentGrant`, `PinnedDocument`, segmentation, page reconstruction, query matching).
- Minimal core import shim: `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` (`SAFE_NAME`, `MAX_BYTES`, `digest`, `Refusal`). The full core module was not imported.
- M05 parser: PR94, OPEN/DRAFT, head `a3ad687f4aa13044a0423ad173d0680d9429dc24`, file `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts`, blob `52728b0d74aa43760636970346a125f04741cfd2`. The local parser file's Git blob was recalculated and matched this exact blob.

## Executed verification

Runtime: CPython 3.13.5 and Node.js v22.16.0.  
Command: `bash run_all.sh`  
Result: **exit 0**.

1. The source-derived M04 `document_result(grant, args, reader, is_running)` function executed with the M04 memory helpers. It read one synthetic pinned document (80 bytes, one segment) and emitted a projection with two distinct literal queries.
2. The exact M05 parser file from PR94 accepted that M04-produced projection: `kind=reported`; `canDiscloseProjection=true`.
3. The consumer retained `modelReceipt=UNKNOWN`, `ownerReading=UNKNOWN`, and `businessVerdict=UNKNOWN`; `controllerCoverage=COMPLETE_VERIFIED` and `modelCoverage=EXCERPTS_ONLY` were preserved.
4. Duplicate `find_many` queries were refused by M04 before the reader callback.
5. An unknown root extension preserved the summary but closed raw-detail disclosure.
6. A malformed excerpt and invalid source-blob identity were rejected by M05.
7. A valid-format but altered `source_sha256` remained `reported` and detail-disclosable. This is an observed and expected boundary: M05 checks shape/geometry, not source authenticity or signatures. The M04 producer remains the upstream source of the projection; the client parser must not be described as an authenticity verifier.

The exact command transcript is `terminal.log`. Reproduction files and hashes are listed in `source-pins.json` and `SHA256SUMS`.

## Limits

- Source-derived Python function slices were executed; no full JARVIS package/module import or package suite was run.
- M04 `document_result` was executed, but not `guarded_document_controller`, the native Hermes registry, a GitHub transport, a live reader or a network GET.
- The M05 parser is the exact PR94 source file, but PR94 remains OPEN/DRAFT and is not promoted by this receipt.
- No trusted M03 origin, M04 controller admission, M06 verifier, live Hermes agent, model, Oracle, Quant service, real project, iPhone route, credential, installation, deployment, activation or spending was exercised.
- This is a single producer/consumer seam, not a full user journey or E2E qualification. No independent review is claimed.

## Decision and next gate

`PASS_SCOPE_M04_DOCUMENT_RESULT_TO_M05_SUMMARY_PARSER` for the pinned function slices and synthetic document only. `NO_CHANGE_REQUIRED_PRODUCT_CODE`: no incompatibility was observed. Preserve the hash-only tamper result as a parser-boundary limit, not a new integrity claim.

Keep `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, M03 trusted-origin `UNKNOWN/BLOCKED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, and all existing STOPs unchanged. Full-module/runtime retest remains parked until the exact checkout, current M04 reconciliation and trusted M03-origin evidence are admitted. No promotion or merge is implied.

**Consumer:** M04/M05 may reuse this bounded compatibility proof. R07's next lot must remain disjoint from active owner work and must add a different executed composition, not repeat this seam.