# M05 — exact adjacent-cut candidate reader/presentation regression, relay 14:40 CET, 2026-12-16

**PASS_SCOPE_M05_ADJACENT_CUT_READER_PRESENTATION_6_OF_6 / NO_CHANGE_REQUIRED_IN_TESTED_SCOPE / PARK_SELECTION_AND_NATIVE_ADMISSION.**

## Reprise
Main ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03 rechecked. Candidate 61c4d3413f4d00c6d9e5e26f95e42fce819c1720 remains unchanged and unselected. Prior new regression 6d7023afd3c0575b72630ec5460fb1af22b26b55 / #7772789206 (64/64 + 3/3); R07 20/20 actual producer compatibility a8486c34ef0a299af5517bac9b7b402bfa1cee1c; both reused without replay. Previous reader/presentation 6/6 at 1f0bce35a90b5d35d7c5ece925bd3c83b2b2a714 used the original selected parser. New subject is the corrected candidate, so regression is justified. No product/test branch edited.

## Executed on existing Mac scratch
EUID501, CPython3.13.7 and Node24.22.3 from preflight PID18883. Mac PID19721 terminal completed; subprocess exit 0. Same isolated materializer pattern as previous receipt, /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin /usr/local/bin/python3 -I -S -B -c <materializer>, private TemporaryDirectory, clean HOME/TMPDIR and LC_ALL=C, 30s timeout. Four source/test objects fetched by exact blob, verified locally against Git SHA-1 over blob header and bytes BEFORE Node invocation:
- m05-consultation-summary.ts 920e255b6fe025a6c6880050775bdf6d9957e330 (20443 bytes)
- m05-consultation-core.ts b98e569f635597d8f5cf5a63660de4f85ee58592 (7630)
- fixture.json 979100eaf07db4b9183ea510e83e01c0e26cbf1e (1141)
- native-presentation.test.mjs f52d6bf8daa6ea5f17bb885a9eef7f6498d78de6 (7691)

Only deterministic pin replacement in the scratch harness: 3731b4306767f8c4592f65c8c0a6f54d77aedb56 -> 920e255b6fe025a6c6880050775bdf6d9957e330 (one occurrence, new pin previously absent, exact reverse substitution asserted). Executed harness blob b45b6fd55cebee965974b4c3faaa9cae764d9a58, SHA-256 b04bf1b7e078f858bd8f84534b0b9b0c9f7784f35e31bc29a9e2ad8615e12067, 7691 bytes. No change of assertions, fixtures, logic, thresholds or product files. Existing harness checks real Node WebCrypto and Response/JSON, synthetic injected fetch and manually controlled timers/clock; no network requested, no DOM/React/browser.

Actual terminal summary (full output observed, digest computed by materializer; transcript not archived byte-exact):
```text
COMMAND /usr/local/bin/node --experimental-strip-types --test --test-reporter=spec native-presentation.test.mjs
PASS real digest: same decoded content reopens only after fresh read; changed valid content closes with unchanged announced SHA
PASS scheduled recheck reopens same content but 401 clears disclosure; recovery is closed
PASS same bytes with changed scope or announced document identity cannot inherit previous disclosure
PASS unknown document extension keeps summary but disallows disclosure and clears prior preference
PASS without crypto local manual disclosure is possible but never automatically reopened
PASS suspend discards preference even with identical later content; old handler cannot reopen
tests 6 | pass 6 | fail 0 | cancelled 0 | skipped 0 | todo 0
duration_ms 487.917717
TERMINAL exit 0 sha256 330106e44ae94130b956c5751f9272617d793ad82314965cf1de13b808ed9381
SOURCE_PINS_UNCHANGED True
SCRATCH_REMOVED True
```
Existing negative cases include changed content with unchanged announced SHA, 401, scope change, unknown extension, no WebCrypto, suspend/stale handler and 503. Prior deliberate negative harness mutation not replayed; no new mutant or independent reviewer claimed. This is a new candidate source regression, not evidence of physical mobile or server auth.

## Decision
No observed regression in the reader/presentation seam; candidate remains separate from selected R3 overlay and PR94. Formal independent review of geometry proof and selection/integration remain due; R07 producer composition is supporting evidence, not formal review. Four M05 BLOCKs unchanged: BLOCK_M05_BUILD_AUTHORIZED_PATH, BLOCK_LOCAL_BROWSER_POLICY, BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF, BLOCK_MOBILE_ENVIRONMENT_ADMISSION. C2 STOP / NON_EXECUTED; F21/F22 PARK. No main/ETAT/PR94, service, runtime, stage, Oracle, Quant, real project, permissions, activation, spending or STOP change. Old chat physical cessation UNKNOWN; isolated scratch only. Next precise action: distinct reviewer examines candidate necessary geometry proof and exact 61c4d3413f4d00c6d9e5e26f95e42fce819c1720, then selection and coherent R3 composition if accepted; native only after existing admissions. Do not rerun these tests solely for more receipts.