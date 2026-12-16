# M05 — exact summary-preservation assertion (DEV evidence only), 2026-12-16

Verdict: `PASS_SCOPE_M05_PARSER_SUMMARY_EQUALITY_4_OF_4` / `PARK_DOM_PATCH_UNAPPLIED` / `BLOCK_NATIVE_DOM_EXECUTION`.

## Finding and scope

The Transverse review identified `FINDING_SUMMARY_CONTENT_NOT_ASSERTED` on M05's nested-disclosure DOM tests: the helper `visible()` checks only that the summary container exists. It does not prove that the summary text is unchanged after an unknown field is rejected. This is a test-coverage gap, not evidence of a parser or view defect.

This lot is independent and evidence-only. No parser, core, view, product, PR94, main, ETAT, workflow, service, permission, STOP, cost, deployment or activation was changed.

## Exact inputs and execution

- Main base observed before publication: `965fd532576aacb581225a3f67f13af385ddea27`; ETAT blob `151016fb7a3c13b97ead1e23d7ae1e4ae3411fb3`.
- Exact parser blob: `52728b0d74aa43760636970346a125f04741cfd2`.
- Exact fixture blob: `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.
- Both source files were copied into an isolated scratch and their Git blob IDs verified before execution. The initial fixture reconstruction did not match the pinned blob and was discarded; the corrected byte-exact fixture matched `979100...` before the accepted run.
- Runtime: Node.js v22.16.0.
- Command: `node --experimental-strip-types --test summary-preservation.test.mjs`.
- Actual result: exit 0; 4 tests, 4 passed, 0 failed, 0 skipped/cancelled/todo.
- Test blob: `7f3b65c5588b2510d04e37d8b0ab1a79030f91e1`.
- Run log blob: `fa709b0db633d0b5ef839cdf323a51407a45acfd`; SHA-256 `e51b95ba659a2daf892c9bad8124d079d152558ec7f47fac507bb835ed85b710`.

The executed test compares the complete sanitized summary to the baseline using both deep equality and serialized JSON equality, while also asserting that raw-detail disclosure closes and the injected sentinel is absent. Cases cover unknown root, search and match fields, plus an own enumerable JSON-style `__proto__` property.

## DOM correction prepared, not applied

The proposed patch `dom-summary-content.patch` targets the exact M05 DOM-test blob `b18e9cbed061e8b9dd2af21a575239427af1b141` on `dev/m05-nested-disclosure-guards-20261216` @ `dbe365fcf97bb5cfdb3e628881709d1f4432d82f`. It captures `textContent` after the nominal mount and compares it after each root/search/match unknown-field refresh.

The patch is stored for the M05 owner to apply when appropriate; it was not applied to that branch. The DOM tests remain `NOT_EXECUTED`. This parser-only run does not qualify React/Vitest, DOM rendering, renderer build, WebKit/Safari, simulator or physical iPhone.

## Boundaries and next action

The four existing M05 BLOCKs remain unchanged: `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`. No protected stock was accessed, no EACCES was bypassed, and no prior staging/preparation was replayed. PR94 remains a separate OPEN/DRAFT candidate. The predecessor chat's physical activity remains UNKNOWN; no exclusive takeover is claimed.

Next admissible step: after the distinct fixture handoff and mobile admission, apply the test-only text comparison on the M05-owned candidate and execute the native React/Vitest test in the admitted environment. Until then, retain this as parser-level evidence only.

## Readback correction

The first published `run.log` blob `188ddafaa0e2989afa72966f12b100da053dd46c` included the shell-only `exit=0` line printed after the redirected log was read; it was not part of the captured file. That artifact was superseded without rerunning the test. The final `run.log` is the exact redirected file, blob `fa709b0db633d0b5ef839cdf323a51407a45acfd`, SHA-256 `e51b95ba659a2daf892c9bad8124d079d152558ec7f47fac507bb835ed85b710`. The source-pins file already references this final blob.

## Current-main reconciliation

After publication, main advanced to `488a80de47675f3c0417a439c7649a3936df4e3b` (ETAT blob `60a5cd4da04e7f121ec2d0b432bde04a0c236009`). The three commits since this branch's exact base `965fd532576aacb581225a3f67f13af385ddea27` modify only `ETAT.md` (+13/-0). Branch comparison is 2 ahead / 3 behind; no parser, fixture, M05 DOM test or product path changed. Decision: `NO_REBASE_REQUIRED_EVIDENCE_ONLY_BRANCH`; no rebase or merge performed.

The current ETAT also records Quant state as `UNKNOWN` and C2 as `STOP / NON_EXECUTED`. This lot made no host/service read and does not claim that Quant services remained unchanged.

## Latest canonical reconciliation

A further read of main found `cdb380437c373daea4896c822f0574681f5c49ec`, ETAT blob `8204a09578ecf3001e8a1cb75dbd47b4f0ae49cc`. Since this branch's base `965fd532576aacb581225a3f67f13af385ddea27`, main is 5 commits ahead / 0 behind and changes only `ETAT.md` (+14/-0). This branch remains evidence-only and requires no rebase; no M05 source or test pin changed.

The latest ETAT keeps all four M05 BLOCKs unchanged and records C2 as `STOP / NON_EXECUTED`. Quant's current state is `UNKNOWN`; this lot did not inspect or mutate host services.

## Latest canonical reconciliation

Main is now `c3683769ee88a2584a68eeabab6b7382f268b166`, ETAT blob `82f3b96ee2381cc44c48a4d0c6234e6e61ef48a0`. Since this branch's exact base `965fd532576aacb581225a3f67f13af385ddea27`, main is 6 commits ahead / 0 behind; the only changed path is `ETAT.md` (+24/-0). No M05 source, parser, fixture or test pin changed. The evidence-only branch remains unrebased by decision.

Latest ETAT still records all four M05 BLOCKs unchanged and C2 as `STOP / NON_EXECUTED`; Quant state remains `UNKNOWN`. No host/service check or action was performed in this lot.

## Latest canonical reconciliation

Main is now `e4373a1986740002761918d61172fc97a9f10b08`, ETAT blob `6916379d4598845ad57ef650789ada15c0a07fb0`. Since this branch's exact base `965fd532576aacb581225a3f67f13af385ddea27`, main is 7 commits ahead / 0 behind; the only changed path is `ETAT.md` (24 additions / 0 deletions). No M05 source, parser, fixture or test pin changed. The evidence-only branch remains unrebased by decision.

Latest ETAT still records all four M05 BLOCKs unchanged and C2 as `STOP / NON_EXECUTED`; Quant state remains `UNKNOWN`. No host/service check or action was performed in this lot.

## Latest canonical reconciliation

Main is now `37baa78e1c466d5f7b3d5f63fb926f6ed2ec6e23`, ETAT blob `bfd9db842e6dd3d472f8bb37165f40b45ee32c6e`. Since this branch's exact base `965fd532576aacb581225a3f67f13af385ddea27`, main is 8 commits ahead / 0 behind; the only changed path is `ETAT.md` (25 additions / 0 deletions). No M05 source, parser, fixture or test pin changed. The evidence-only branch remains unrebased by decision.

Latest ETAT still records all four M05 BLOCKs unchanged and C2 as `STOP / NON_EXECUTED`; Quant state remains `UNKNOWN`. No host/service check or action was performed in this lot.

## Latest canonical reconciliation

Main is now `059bfa670144366c278465c1e60e6671f3ae15f0`, ETAT blob `50e397483ff73ee6eae71ddfe8896f7911f1c40a`. Since this branch's exact base `965fd532576aacb581225a3f67f13af385ddea27`, main is 9 commits ahead / 0 behind; the only changed path is `ETAT.md` (26 additions / 0 deletions). No M05 source, parser, fixture or test pin changed. The evidence-only branch remains unrebased by decision.

Latest ETAT still records all four M05 BLOCKs unchanged and C2 as `STOP / NON_EXECUTED`; Quant state remains `UNKNOWN`. No host/service check or action was performed in this lot.
