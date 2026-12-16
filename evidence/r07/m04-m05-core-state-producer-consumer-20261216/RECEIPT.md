# R07 — M04 projection → M05 core reader and disclosure state

Date: 2026-12-16

**Verdict:** `PASS_SCOPE_M04_PROJECTION_TO_M05_CORE_READER_AND_VIEW_STATE`  
**Disposition:** `PASS_SCOPE` / `NO_CHANGE_REQUIRED_PRODUCT_CODE` / `PARK_NATIVE_AND_REAL_STATUS`

## Objective

Extend the preceding M04→M05 summary-parser receipt by passing the same actual M04-produced projection through the exact M05 core reader/parser and the exact M05 disclosure-state functions. This is a separate DEV-only composition: it reuses the already generated M04 projection and does not rerun the M04 producer or repeat the earlier fixture-only M05 state tests.

## Collision and continuity check

- Prior R07 core/state receipt #7755741162 executed the exact M05 core and summary modules with a prebuilt fixture. This lot reuses those modules but supplies the M04 projection produced in R07 commit `718f04e08a7cf7ebfc6f1e0ddc9cd7348844b54a`.
- R07 #7756046557 exercised the M04 candidate project-binding controller with a stubbed `document_result`; this lot does not use that controller candidate. It consumes the actual M04 `document_result` output already pinned by the preceding receipt.
- Prior R07 publication #7756068713 remains the latest observed activity of the replaced R07 thread; actual chat activity remains `UNKNOWN`. No takeover is claimed.

## Pinned inputs

- Reused M04 projection: prior branch `support/r07-m04-m05-producer-consumer-20261216`, commit `fce17db3690ab2bb4b72da39bdd61b1cdc66e280`, `projection.json` Git blob `129280f50dea478622aa4d48d20126680db85eaa`, 960 bytes, SHA-256 `ff2bae91e892486e5370ac20c61494ba3603823fc55ee9b180fea0bdafc53c93`. The prior receipt pins M04 `document_result` to `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b` and its memory primitives to `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M05 core: PR94 OPEN/DRAFT head `a3ad687f4aa13044a0423ad173d0680d9429dc24`, `m05-consultation-core.ts` blob `3199bb1029367c2a2d446aaf3c827e304f358c06`. Local Git blob recheck matched exactly.
- M05 summary/state: same PR94 head, `m05-consultation-summary.ts` blob `52728b0d74aa43760636970346a125f04741cfd2`. Local Git blob recheck matched exactly.
- Publication base: `main@ff0c245efc52ba186ef590180c3d8ddd8d38bea1`, ETAT blob `568b31ee2e0a3c9aac78de2378b07b3bd6ddc49d`.

## Executed verification

Runtime: Node.js v22.16.0.  
Command: `bash run_all.sh`  
Result: **exit 0**.

1. Exact M05 core and summary source blobs and the reused M04 projection SHA-256 were checked before the test.
2. `createConsultationReader` executed with a deterministic synthetic fetcher returning a `SYNTHETIC_DEV_ONLY` status envelope. The fetcher observed exactly one `/api/status` GET with `same-origin`, `no-store` and `redirect:error`; no network call occurred.
3. The exact M05 `parseConsultation` accepted the synthetic envelope containing the actual M04-produced projection. The reader published `loading` then `ready`; its local fingerprint matched SHA-256 of `JSON.stringify(document)`.
4. The summary parser reported the projection and allowed the raw-detail state. `receiveConsultation` and `toggleProof` opened and closed the disclosure state.
5. A stale event handler was ignored. A changed document identity closed the previously open disclosure state.
6. An unknown nested/root extension preserved the summary but closed raw-detail disclosure.
7. Top-level and status authority fields remained `UNKNOWN` (`execution`, `verified_completion`, `stop_barrier`, `quiescence`). This test does not turn a synthetic status into a trusted M03 observation.

The exact command transcript is `terminal.log`; pins and local artifact hashes are in `source-pins.json` and `SHA256SUMS`.

## Limits

- The M04 projection was reused from the preceding verified receipt; M04 producer code was not rerun in this lot.
- The M05 fetcher is synthetic. No real `/api/status`, M03 status origin, session provenance, authentication, server, network or live source was exercised.
- M05 local fingerprinting is a decoded-JSON presentation identity, not a source signature or transport authenticity proof.
- PR94 remains OPEN/DRAFT and is not promoted. No React/Vitest, DOM, renderer, WebKit/Safari, simulator or physical iPhone test was run.
- No M04 controller/native Hermes registry, M06 verifier, live Hermes agent, model, Oracle, Quant service, real project, credential, installation, deployment, activation, spending or permission change was involved.
- This is a bounded M04-output → M05-core-reader/state composition, not a complete user journey or E2E qualification. No independent review is claimed.

## Decision and next gate

`PASS_SCOPE_M04_PROJECTION_TO_M05_CORE_READER_AND_VIEW_STATE` for the pinned M04 projection and exact M05 candidate modules only. `NO_CHANGE_REQUIRED_PRODUCT_CODE`: no incompatibility was observed. Keep M03 trusted-origin `UNKNOWN/BLOCKED`, `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, and all existing STOPs unchanged.

Native M05 renderer/mobile qualification remains parked until the existing approved renderer/fixture handoff and mobile environment admission are satisfied. No PR merge, promotion, or takeover of the still-UNKNOWN replaced R07 chat is implied.