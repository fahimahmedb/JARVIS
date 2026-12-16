# R07 — current PR94 parser compatibility with exact M04 projection

**Disposition:** `PASS_SCOPE_CURRENT_PR94_PARSER_3731` / `PARK_M05_UI_AND_NATIVE_RENDERER`

## Question

Does the current M05 parser in PR94 accept the exact 1,569-byte M04 synthetic projection after the path-contract guard was added?

## Source reconciliation

- PR94 remains OPEN/DRAFT, HEAD `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`, base `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Exact current parser path: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts`, blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`, 19,570 bytes, SHA-256 `81b44ddac543194c8194be7c7e6fc5a1cc080b2d4d954fdbb32fc7c2fd91d57a`.
- To avoid trusting a copied snapshot, the current parser was reconstructed locally from historical parser blob `52728b0d74aa43760636970346a125f04741cfd2` plus the exact GitHub diff. The delta is 16 added lines (`safeNameSegment`, `validDocumentPath`) and one replaced path predicate. The resulting local file's Git blob exactly matches current PR94 parser blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`.
- Type-only import `m05-consultation-core.ts` blob `3199bb1029367c2a2d446aaf3c827e304f358c06` is erased by Node's type stripping; no runtime core dependency was loaded.
- Test source is the existing R07 bridge test blob `b6477766190615a387c805901fabe0ea4b81242d`. Inputs are exact: projection blob `625dff75b6504ee2163019c08ede64de42f892dc` (1,569 bytes), prior M04 projection blob `23ceecb840435bb2d10b76d58b74192d1b6ac917`, and M05 fixture blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Executed result

Node.js `v22.16.0` ran:

```sh
node --experimental-strip-types --test r07-m05-bridge.test.mjs
```

**10/10 PASS**, 0 failures, exit 0. The suite exercised `summarizeProjection` and `canDiscloseProjection` against the current parser blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56` and exact projection blob `625dff75b6504ee2163019c08ede64de42f892dc`. The terminal output transcript is pinned in `terminal-output-transcript.txt` (SHA-256 `e74f8a2789deb7d6644edf8284179ecab451f39bc4fb67b732c8b0c2adbe2914`).

The previously recorded M05 path-contract test 3/3 on parser blob `3731...` is a separate result and was not repeated.

## Limits — not promoted

- This PASS qualifies only the current PR94 parser's summary/disclosure functions for the pinned R07/M04 and M05 fixtures.
- It does not qualify `receiveConsultation`, `isProofOpen`, `toggleProof`, React/Vitest/DOM, native renderer/app build, WebKit/Safari/iPhone, full package suite, or strict TypeScript typecheck.
- No code, PR94, main/ETAT, permissions, STOPs, services, network, credentials, real projects, Oracle, Quant, cost, activation or promotion changed. No independent review is claimed.

**Next action:** M05 retains ownership of the current UI/renderer and package qualification; independent review remains required before promotion. R07's parser-consumer integration slice is now demonstrated on the current PR94 parser.
