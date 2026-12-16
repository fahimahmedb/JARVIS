# R07 — M05 parser multi-fixture cross-check (redundant / no new qualification)

**Disposition:** `PASS_LOCAL_CROSSCHECK_14_14` / `NO_NEW_QUALIFICATION_EXISTING_R07_COVERAGE` / `PARK_REDUNDANT_EVIDENCE_BRANCH`

## Question and scope

Does the current M05 parser on PR94 accept the R07 M04 projections already used in the prior parser-consumer lot, and can the 1,569-byte projection named by the previous source pins be identified from primary content evidence?

This is an evidence-only local R07 cross-check from M04 projection JSON into the current M05 parser. Reconciliation against newer R07 receipts shows that the functional current-parser and disclosure-state qualification was already completed elsewhere. This branch is therefore retained only as a redundant cross-check, not as a new independent PASS or a consumer handoff.

## Exact source pins

- Main base at branch creation: `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`; `ETAT.md` blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`. The intervening main commit changed only `ETAT.md`; the pinned PR94 parser and fixtures remained unchanged.
- Consumer: PR94 remains OPEN/DRAFT, not merged; head `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`.
- Exact current parser: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts`, blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`, 19,570 bytes, SHA-256 `81b44ddac543194c8194be7c7e6fc5a1cc080b2d4d954fdbb32fc7c2fd91d57a`. The included parser snapshot's Git blob SHA was recomputed and matches exactly.
- Prior R07 evidence branch: `support/r07-m05-parser-consumer-20261216` @ `18870a98bd0ff1e913357c06321a940d92503de6`; its source pins blob is `53c05074467bbaa5af400866ccaba86a6daff697`.
- Exact fixtures: prior R07 M04 projection blob `23ceecb840435bb2d10b76d58b74192d1b6ac917` (1,150 bytes); previously tested binder copy blob `2a2c6d24e9addab625fb6e48e0ee76c2543ef324` (1,568 bytes); M05 two-segment fixture blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e` (1,141 bytes).

## Provenance resolution (reused, not newly discovered)

The prior source-pins file claims `current_R07_synthetic_binder_projection` has Git blob `625dff75b6504ee2163019c08ede64de42f892dc` and size 1,569 bytes, but gives no source path or commit. The prior R07 receipt reports that a direct fetch of that blob returned 404.

The reconstruction is already published by the preceding R07 evidence branch `support/r07-m05-projection-newline-recheck-20261216` @ `02caf5a884f8d9f5f28ece9f3c1f52270aa46e7c`, receipt blob `fdaae5fb535b2e77a71f44183059daaa66093503`. That receipt proves that appending one terminal LF to the 1,568-byte tested copy yields the exact 1,569-byte Git blob `625dff75b6504ee2163019c08ede64de42f892dc`, with equal parsed JSON values, and reports a 10/10 test on the historical parser blob `52728b0d74aa43760636970346a125f04741cfd2`. This lot reuses that reconstruction and rechecks its blob identity as a fixture; it does not claim a new provenance discovery or repeat the historical-parser suite. The original source path and source commit remain UNKNOWN; the two byte sequences differ only by the terminal LF.

## Executed test

Environment: Node.js v22.16.0.

Command:

```sh
node --experimental-strip-types --test r07-m05-current-parser.test.mjs
```

Result: exit 0; **14/14 tests passed**, 0 failed, 407.468641 ms. The Node type-stripping experimental warning is recorded in `terminal.log`.

The tests verify:

1. exact current PR94 parser Git blob identity;
2. exact Git blob identities of all pinned fixtures, including the reconstructed projection already published by the prior R07 branch;
3. acceptance of the prior 52,412-byte / four-segment R07 projection;
4. equality of JSON values between the 1,569-byte pinned reconstruction and 1,568-byte tested copy;
5. parser acceptance of both binder-projection byte forms;
6. acceptance of the current M05 two-segment fixture;
7. unknown-field closure for search, match and top-level evaluator extensions;
8. fail-closed handling of oversized source, duplicate query, omitted shorter query and out-of-range page.

The test is a new R07 harness derived from the prior test logic; it does not claim to execute the old test blob `b6477766190615a387c805901fabe0ea4b81242d` byte-for-byte. The exact current parser and fixture blobs are pinned and verified. The historical 10/10 test on parser blob `52728...` is reused from the prior R07 receipt, not repeated.

## Post-run reconciliation — no new qualification

The 14/14 run is a local cross-check only. Two earlier R07 receipts already cover the same functional current-parser scope: (1) `support/r07-m05-current-parser-projection-compatibility-20261216` @ `9b6e548381994415449cf7b3361af01e5142b846`, receipt blob `653822299d9386f1bdd14a110e3eb8ab8cac9d50`, ran the existing test blob `b6477766190615a387c805901fabe0ea4b81242d` against current parser blob `3731...` and the same 1,569-byte projection, 10/10 PASS; (2) `dev/m05-r07-current-parser-compat-20261216` @ `4c3b72018999ebd5a7157d29a5cf867daab14001`, receipt blob `410554288fb3f7f51b591bbe7125ff8ed0ed46d0`, ran current parser/core and disclosure-state tests 9/9 PASS. Those receipts cover the material functional result; this branch adds only redundant hash assertions and a second copy-form check. It does not change the decision and must not be consumed as a separate qualification. The existing receipts still do not qualify React/Vitest component tests, DOM, renderer, browser/WebKit/Safari/iPhone, app build, authentication, runtime, model, real project, Oracle, Quant, endurance, activation or production.

At the last reconciliation, current main is `894ee86dda7fe4d1d0f1e86893a7b74f097da100` with ETAT blob `eecdd2bac1930f16322747f3c2f1d73649492eec`. Before this final receipt-only update, this evidence branch was at `d61bf3fb5f4b745c88b1571818deec8ca587c4d3`; compare to main was 3 ahead / 8 behind with merge-base `23c222c0f35469c5dc1853d95865d6403aeaaad7`. This update adds one more evidence-only commit; no rebase or merge is performed. The branch is not for promotion or integration.

No product source, parser, core, PR94, main, ETAT, permission, STOP, service, runtime, cost, activation or real project was changed. C2 remains `STOP / NON_EXECUTED`. No issue #21 handoff is needed because the current-parser and UI results are already recorded there and in ETAT.

**Decision:** `NO_CHANGE_REQUIRED` for the M05 parser consumer; `PARK` this redundant branch. R07 resumes only when M03/M04 publish a real cycle/controller callsite or a newly admitted integration surface changes the evidence. M05 retains ownership of React/Vitest, renderer and mobile qualification.
