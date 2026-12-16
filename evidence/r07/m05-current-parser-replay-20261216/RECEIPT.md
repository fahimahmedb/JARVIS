# R07 — M05 current-parser consumer replay and projection identity

**Verdict:** `PASS_SCOPE_R07_M05_CURRENT_PARSER_CONSUMER_14_14` / `PASS_RECONSTRUCTED_GIT_BLOB_IDENTITY_625DFF` / `UNKNOWN_ORIGINAL_PATH_AND_COMMIT` / `PARK_M05_REACT_NATIVE_RUNTIME`

## Question and scope

Does the current M05 parser on PR94 accept the R07 M04 projections already used in the prior parser-consumer lot, and can the 1,569-byte projection named by the previous source pins be identified from primary content evidence?

This is an evidence-only R07 composition slice from M04 projection JSON into the current M05 parser. It is not a full mobile/UI or application E2E qualification.

## Exact source pins

- Main base at branch creation: `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`; `ETAT.md` blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`. The intervening main commit changed only `ETAT.md`; the pinned PR94 parser and fixtures remained unchanged.
- Consumer: PR94 remains OPEN/DRAFT, not merged; head `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`.
- Exact current parser: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts`, blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`, 19,570 bytes, SHA-256 `81b44ddac543194c8194be7c7e6fc5a1cc080b2d4d954fdbb32fc7c2fd91d57a`. The included parser snapshot's Git blob SHA was recomputed and matches exactly.
- Prior R07 evidence branch: `support/r07-m05-parser-consumer-20261216` @ `18870a98bd0ff1e913357c06321a940d92503de6`; its source pins blob is `53c05074467bbaa5af400866ccaba86a6daff697`.
- Exact fixtures: prior R07 M04 projection blob `23ceecb840435bb2d10b76d58b74192d1b6ac917` (1,150 bytes); previously tested binder copy blob `2a2c6d24e9addab625fb6e48e0ee76c2543ef324` (1,568 bytes); M05 two-segment fixture blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e` (1,141 bytes).

## Provenance resolution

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

## Limits and decision

This PASS is restricted to M04 JSON projection → current M05 parser compatibility. It does not qualify `receiveConsultation`, `isProofOpen`, `toggleProof`, React/Vitest, DOM, renderer, browser/WebKit/Safari/iPhone, app build, authentication, runtime, model, real project, Oracle, Quant, endurance, activation or production. M05's separately published parser/source suite and strict TypeScript results are not re-run or substituted by this R07 receipt.

No product source, parser, core, PR94, main, ETAT, permission, STOP, service, runtime, cost, activation or real project was changed. C2 remains `STOP / NON_EXECUTED`.

**Next consumer action:** M05 may reuse this exact parser-consumer result and the reconstructed 1,569-byte fixture; M05 retains ownership of React/Vitest, renderer and mobile qualification. R07 must not modify PR94 or claim native/mobile E2E.
