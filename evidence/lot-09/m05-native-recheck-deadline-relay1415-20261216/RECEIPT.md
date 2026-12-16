# M05 — native reader recheck lifecycle and deadline (16 December 2026)

Verdict: PASS_SCOPE_M05_NATIVE_RECHECK_DEADLINE_5_OF_5 / NO_CHANGE_REQUIRED_TO_NATIVE_CORE_FOR_THIS_SCOPE / PARK_NATIVE_ADMISSION.

## Recovery and exact subject
Main observed ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03; MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224; AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc; ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80; role register e52f1f183569cab448fa78afc4eb49ef93c5a4f9; M05 contract b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d R03/R09. PR94 OPEN/DRAFT, HEAD 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c, not merged. Latest dashboard correction b3ccd63e970f0e6541444d7a23cf487147bedbd7 and native reader differential 75d4fb81185f33f7e03f201c41270fd01505f36f reused without replay. Previous reader 7/7 async and 6/6 real WebCrypto on stale evidence core 3199bb1029367c2a2d446aaf3c827e304f358c06 not replayed. Prior chat status UNKNOWN, no exclusive claim; distinct local scratch and evidence-only branch. No dashboard/parser/PR modifications.

Subject: full native core at dd8eeda88b8d786dbd979040a754cfd74d7266d0, evidence/lot-09/m05-native-ui-preserving-composition-relay-20261216/m05-consultation-core.ts, Git blob b98e569f635597d8f5cf5a63660de4f85ee58592, 7630 bytes, SHA-256 ecf441f55021c5971b8e66fba4f0ffeec4d5eb4f0d4b7df177e1046b39f714a1. Read exact GitHub source, transcribed in isolated scratch, git hash-object concordant before run and after negative control. Harness checks full Git blob before import execution; no fragment or substitute source in positive run.

## Actual execution
Node v22.16.0, PID 429, private Linux scratch, node --experimental-strip-types --test native-recheck.test.mjs, EXIT=0, 5/5 PASS, 0 fail/skip/cancel. Deterministic manually driven monotonic clock and timer queue (including deliberate dispatch of stale callbacks), injected fetcher, synthetic response envelopes and optional synthetic digest. No external network, no browser/React/WebKit, no real authorization or model. The envelope is not a qualified M04 projection. Time constants are existing DEV bounds, not Safari measurements or production SLAs.

1. Scheduled recheck from ready A clears old view; synthetic 401 leaves signed-out, unread body aborted, zero timers/automatic retry; separate explicit read displays B.
2. Suspend cancels scheduled recheck; stale callback before/after resume cannot fetch or replace new ready B.
3. Explicit refresh at 7999 ms supersedes scheduled recheck; stale callback at 8000 cannot abort or replace new read; B ready, new cadence scheduled.
4. JSON received at 7900 ms, digest resolves at 8000 with old timeout callback deliberately delayed: request deadline wins; unavailable, aborted, no ready publication, no timers.
5. Digest at 7999 ms is accepted; stale previous deadline callback after next epoch is inert; new 503 unavailable and no retry.

Request options asserted outside the injected fetcher: GET /api/status, same-origin, no-store, redirect:error, AbortSignal. No assertion of actual browser transfer cancellation. No new product change needed for tested native core.

## Challenge
In scratch only, changed the exact single monotonic request deadline guard to if (false); mutant blob 8111042f8cb2a289889ccb6a272d862499e858b0. Updated only expected pin in negative.test.mjs (blob 483243deba6f71d00730d91b2260b33c892f4160). node --experimental-strip-types --test --test-name-pattern='request deadline dominates digest' negative.test.mjs, PID 468, EXIT=1 expected, 0/1 PASS, actual ready versus expected unavailable. The negative control is not a product failure, regression or sixth PASS. Source restored and rehashed exactly after run; mutant never committed. Reproduce in a separate scratch by applying the indicated one-line change and replacing the expected pin in a copy of the test; no install or native stage.

## Evidence
- native-recheck.test.mjs blob 2115cefa7f73cb65347c9c12cabe2c02b13b8ebb, SHA-256 3f9b279f233539bfc16eb6878a120766b55d8f308bd0ef70ee064f05c507d6fc.
- terminal.log blob 4bdb22fd19112bd0bb7d3d643282650ca62705a6, SHA-256 3ae0e44fb8631768750a7d0d04edfe0760e67276e16090a187658d646c936bcf.
- negative.log blob 60db22c3ebeda6634cbcf55582c2c1c600288d9e, SHA-256 931be279d47c40057fcb8cec1d0dc0642881fbbca1d8d8721e240bfa7c3acd75.
All three created Git blob IDs match local git hash-object. Reproduce positive run by copying the pinned full native module as native.ts and the test in same private scratch.

## Limits and next step
Four M05 BLOCKs unchanged: BUILD_AUTHORIZED_PATH, LOCAL_BROWSER_POLICY, APPROVED_RENDERER_FIXTURE_HANDOFF, MOBILE_ENVIRONMENT_ADMISSION. C2 STOP / NON_EXECUTED. PR94 remains PARK integration; native pin kept, no full suite or renderer qualification. No source authorization, token/session revocation, actual Safari lifecycle, device performance, HTTP or product runtime proven. No permission, service, network admission, Oracle, Quant, project, cost, installation, deployment, STOP, activation, merge or ETAT changed. Independent review not claimed. Next native step remains exact stock access by approved M05 path + admitted renderer/fixture and environment, never replay a refused operation. This scoped recheck witness does not replace those gates.
