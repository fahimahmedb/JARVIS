# M05 — consumer of reconstructed M04 producer projections (2026-12-16)

Verdict: `PASS_SCOPE_M05_RECONSTRUCTED_M04_PROJECTION_CONSUMER_5_5` / `NO_CHANGE_REQUIRED_FOR_THESE_CASES` / `UNKNOWN_ORIGINAL_PROJECTION_BYTE_IDENTITY` / `PARK_NATIVE_M05`.

## Identity and reuse

- Base main checked before branch creation: `ac0f098d81e931ec647296857dd318aac7a87965`; ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`. MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`, M05 contract `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d` (R03/R04), project-recovery and development skills read. Repository pull/push/admin reported true, not runtime admission.
- PR94 OPEN/DRAFT, unmerged, HEAD `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`. Full parser `3731b4306767f8c4592f65c8c0a6f54d77aedb56`, 19,570 bytes, SHA-256 `81b44ddac543194c8194be7c7e6fc5a1cc080b2d4d954fdbb32fc7c2fd91d57a`. Reconstructed locally from GitHub source text; exact git hash-object verified before execution. Type-only core import stripped by Node, core itself not executed.
- Prior M05 source-slice branch `d682f5aa47d9a90f92f74988eaa40338609fbd6b`, receipt `f5460f9d445f737128164f65c36e9f210ddf1282`, logs `789910ad8a44fd0980ae56eec90bce2d001ba92d` (Unicode) and `dde1bcae4b5abaf7a5ec9200c16aa15f1ddadc36` (ASCII). Both logs reconstructed byte-exact and checked with git hash-object. Original producer_slice.py and producer_unicode.py read, not executed. M05 #7770583992 and #7771029263 consumed; previous generic composition, reader, parser and strict checks not replayed. Last receipt specifically excluded these historical producer outputs from the R07 claim. Previous fil activity UNKNOWN; no shared product effect.

## Executed test

Node v22.16.0, PID 428, private local Linux scratch, no dependencies installed or network. Command: node --experimental-strip-types --test consumer-reconstructed-projections.test.mjs. Exit 0; 5/5 PASS; TAP 244.65379 ms (not a mobile performance measure).
- Reconstructed Unicode projection: 16,391 source bytes, cuts [16,383, 8], é at offsets 16,383–16,384; source Git blob and SHA-256 corroborated, hit excerpt bytes/column and query count independently checked, summary reported, raw detail eligible, business/model receipt/owner reading UNKNOWN.
- Reconstructed ASCII projection: 16,442 bytes, all three queries including ABSENT; source Git blob and SHA-256 corroborated, excerpt offsets and counts independently checked, same expected presentation semantics.
- Challenge: incorrect UTF-8 byte length, incorrect single-page attribution and legacy single-find shape all yield unknown and deny raw detail.
- Test blob `2a7f13f34ac4ef3c67a4b47aab8f5c878221c5fa`, SHA-256 `852889593f0b1da1b6b1920b691c5713347fc1cd7f41cf69efbbf7801db73198`.
- Execution log blob `bfb56dd258e60ce12aa9c0a87a356f83ea93c837`, SHA-256 `4f90cd9c587e8fa1a3adb34878aff19a51208772965bda773975a29dcdb5934c`.
- Reproduction: copy exact parser from PR94 evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts; copy both exact logs from evidence/lot-09/m05-m04-producer-source-slice-20261216 at the pinned producer receipt commit, and the published test into a private directory. Test validates all three input Git blob identities itself.

## Limits and decision

The original historical projection JSON files are not retained in the source receipt. Their *values* are reconstructed from exact logs and fixture definitions; original serialized bytes are UNKNOWN. The legacy shape is a synthetic negative built from the ASCII projection, not the original legacy JSON. The fixture corroboration is deliberately scoped, not a second producer implementation. No producer replay, live transport, core reader, React/DOM/Vitest, native package, renderer, Safari, simulator or physical iPhone test. No native qualification, approval, merge, or promotion. No product, main, ETAT, PR94, Oracle/Mac/Quant, permission, service, provider, STOP, cost or activation changed. Four M05 BLOCKs remain: BUILD_AUTHORIZED_PATH, LOCAL_BROWSER_POLICY, APPROVED_RENDERER_FIXTURE_HANDOFF, MOBILE_ENVIRONMENT_ADMISSION. C2 STOP / NON_EXECUTED. Keep exact original projection byte identity PARK unless original artifacts are recovered. Next useful native boundary remains normal admitted renderer/fixture handoff, then admitted bounded native test, without bypass.
