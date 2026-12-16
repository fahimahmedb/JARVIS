# M05 — exact adjacent-cut candidate full source regression, 2026-12-16 relay 14:40 CET

**PASS_SCOPE_M05_ADJACENT_CUT_CANDIDATE_64_SOURCE_REGRESSION / PASS_SCOPE_M05_CANDIDATE_PATH_CONTRACT_3_OF_3 / PARK_SELECTION_AND_NATIVE_ADMISSION.**

## Reprise
Main ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03 rechecked. Previous M05 receipt 9d95ecedae89f2dc251f76db5186c3a76a529db2 / #7772728923 unrelated foreground latch. Exact adjacent-cut DEV candidate 61c4d3413f4d00c6d9e5e26f95e42fce819c1720, previous 33/33 and 4/4 geometry checks reused, not counted anew. Original selected parser 3731b4306767f8c4592f65c8c0a6f54d77aedb56 unchanged. The five historical fixture-corrected tests from receipt 87ed65f1d63f44c8e2e4457655ccde0954aa9245 were formerly executed against the original parser; this is regression after a source change, not a replay of unchanged subject. The 4 geometry tests are part of the 64 and not additional tests.

R07 actual producer composition [receipt](https://github.com/fahimahmedb/JARVIS/blob/a8486c34ef0a299af5517bac9b7b402bfa1cee1c/evidence/r07/m04-m05-geometry-relay1436-20261216/RECEIPT.md) blob 3594a761da0aa06fe8f190da7c3ab85c8428c096; 20/20 checkpoints on exact candidate, including 17 real M04 synthetic producer projections, archived wire, M06 receipt alignment and unknown extension refusal. Consumed without re-execution. Not a formal independent review of geometry proof or whole package. No R07 work modified.

## Executed on existing Mac scratch
Device MacBook-Air.lan preflight PID18883 EUID501 CPython3.13.7 Node24.22.3, /private/tmp free 11,302,080 KiB. No installs, no renderer, no browser. PID19038 terminal completed; two subprocess exits 0/0. /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin /usr/local/bin/python3 -I -S -B -c <materializer>; private TemporaryDirectory, clean HOME/TMPDIR and LC_ALL=C; exact inputs fetched via GitHub blob and rehashed with hashlib.sha1 over Git blob header plus bytes BEFORE Node invocation. Timeout 30 s per group. No network requested by harness; synthetic local tests only. Source pins unchanged after both runs, scratch removed.

Pins (local verified, 10/10):
- m05-consultation-summary.ts 920e255b6fe025a6c6880050775bdf6d9957e330 (20443 bytes)
- m05-consultation-core.ts b98e569f635597d8f5cf5a63660de4f85ee58592 (7630)
- fixture.json 979100eaf07db4b9183ea510e83e01c0e26cbf1e (1141)
- r07-projection.json 23ceecb840435bb2d10b76d58b74192d1b6ac917 (1150)
- summary.test.mjs ee3998b4483f6bfae130e4043579077d929c224c (4070)
- bounds.test.mjs 7e5cd2bf4f41d5c4aacefdd8aa8c95cca9d1a9e3 (2895)
- producer-contract.test.mjs c29ccbd295c0e8bb570a4ead1732a4b611b109cd (6119)
- segment-geometry.test.mjs e52522c7fe4de47d22d1c492994cbfcffa690e7e (1845)
- excerpt-window-lines.test.mjs 74e71ae6dbc3700212dfa94b749969d059b0b238 (15539)
- path-contract.test.mjs b987bf081fc69e0f15547f0f7fac106290346374 (1660)

Actual terminal summary (full subprocess outputs observed, hashes computed by materializer; full transcripts not stored; this is a summary, not their byte-exact archive):
```text
COMMAND regression-64 /usr/local/bin/node --experimental-strip-types --test --test-reporter=spec summary.test.mjs bounds.test.mjs producer-contract.test.mjs segment-geometry.test.mjs excerpt-window-lines.test.mjs
tests 64 | pass 64 | fail 0 | cancelled 0 | skipped 0 | todo 0
duration_ms 1455.204358
TERMINAL regression-64 exit 0 sha256 e8bd6c6b3ea2db0078adb45f6fb9d6a8aa5945d8fee849be9f94d932d4b5acfd
COMMAND path-3 /usr/local/bin/node --experimental-strip-types --test --test-reporter=spec path-contract.test.mjs
tests 3 | pass 3 | fail 0 | cancelled 0 | skipped 0 | todo 0
duration_ms 410.390374
TERMINAL path-3 exit 0 sha256 ab9d73d6bc05513b2aa766b3833390cc05c7432f021c2cb57e4923264d70987e
SOURCE_PINS_UNCHANGED True
SCRATCH_REMOVED True
```
The unchanged tests include positive and fail-closed controls for bounds, malformed counts, UTF-8/line/cut geometry, extension and path segment boundaries. No new mutation of product or test and no altered criteria. Negative path cases exercised by existing tests. The candidate's own earlier 3 adverse acceptance controls and 30 positive controls reused rather than rerun.

## Decision
No new regression in these two groups. No selection, integration or promotion; candidate remains distinct from selected R3 overlay and PR94. Formal independent review of necessary geometry proof and full selected native renderer execution remain due. Four M05 BLOCKs unchanged: BLOCK_M05_BUILD_AUTHORIZED_PATH, BLOCK_LOCAL_BROWSER_POLICY, BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF, BLOCK_MOBILE_ENVIRONMENT_ADMISSION. C2 STOP / NON_EXECUTED; F21/F22 PARK. No main/ETAT/PR94, service, runtime, stage, Oracle, Quant, real project, permissions, activation, spending or STOP change. Old chat physical cessation UNKNOWN; isolated scratch only. Next useful DEV check: complete existing real reader/presentation source regression on changed parser if no equivalent terminal, then distinct selection review and native admission.