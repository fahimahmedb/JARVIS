# M05 — R07 projection compatibility with current PR94 parser and disclosure state

**Disposition:** `PASS_SCOPE_M05_CURRENT_PARSER_R07_PROJECTION_AND_DISCLOSURE_STATE_9_9` / `UNKNOWN_ORIGINAL_SYNTHETIC_PRODUCER_LINEAGE` / `PARK_REACT_DOM_AND_NATIVE_IOS`

## Question

Does the exact R07 1,569-byte projection reconstructed in R07's latest evidence branch remain accepted by the current PR94 parser, and do the current core/presentation-state functions preserve or close disclosure correctly when the source identity changes?

## Exact inputs

- Base: `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`; ETAT blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`.
- PR94 remains OPEN/DRAFT, not merged. Current head: `support/m05-projection-contract-bounds-20261215@5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`.
- Current parser snapshot: `m05-consultation-summary.ts`, blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`, SHA-256 `81b44ddac543194c8194be7c7e6fc5a1cc080b2d4d954fdbb32fc7c2fd91d57a`.
- Current core snapshot: `m05-consultation-core.ts`, blob `3199bb1029367c2a2d446aaf3c827e304f358c06`, SHA-256 `06fb7baa87227771ee1fe623be0ad68ec28d7956147ee6289a8bbc0d9c893f96`.
- R07 evidence: branch `support/r07-m05-projection-newline-recheck-20261216@02caf5a884f8d9f5f28ece9f3c1f52270aa46e7c`; receipt blob `fdaae5fb535b2e77a71f44183059daaa66093503`.
- Exact projection: `m04-projection-small.json`, 1,569 bytes, Git blob `625dff75b6504ee2163019c08ede64de42f892dc`, SHA-256 `d4d3635f114f55658348abd89e7a1638e55dc6177cec5c2380e70f1c82d02ae1`.
- The two source snapshots in this evidence branch are copies for reproducibility; their Git blob IDs match the current PR94 source blobs above. They are not product-source changes.

## Executed test

Environment: Node.js `v22.16.0`.

```sh
node --experimental-strip-types --test r07-current-parser.test.mjs m05-r07-current-ui-state.test.mjs
```

**9/9 PASS**, 0 failures, exit 0, 307.771825 ms.

Coverage:
1. Recalculate the exact R07 fixture's Git blob and SHA-256.
2. Current PR94 `summarizeProjection` accepts the exact projection and returns the expected four queries, byte/segment counts and explicit UNKNOWN fields.
3. Current `canDiscloseProjection` allows the exact known-field projection.
4. Current core `parseConsultation` accepts it only inside a synthetic closed envelope; execution and verified completion remain UNKNOWN.
5. Disclosure opens only for the current ready view and exact identity.
6. Same identity can preserve disclosure across refresh while the loading view itself is not open.
7. A changed document digest closes prior disclosure.
8. An unavailable source closes prior disclosure.
9. A stale event handler cannot toggle a newer view; absent local fingerprint is view-only and is not auto-reopened.

Primary test artifacts:
- `r07-current-parser.test.mjs`: blob `87eeff456b65ba947de42e69d89d933d39cbb021`.
- `m05-r07-current-ui-state.test.mjs`: blob `dad26b5f77f4c055d5fe460c73ab4d282a369a25`.
- `terminal.log`: blob `3c223b519769541ef590c6376710bd8ab3cbd8eb`, SHA-256 `1d01538cd5ed77fe261d257af9bea72c9b87497c367fe03faf48ef37d9357151`.
- `source-pins.json`: blob `b3a7ecdd5c89b894e246369eea150584e8644f7f`.
- `SHA256SUMS`: blob `be9dff804079c5a181f2104aa873176b9c330950`.

## Limits

- This PASS covers the exact synthetic projection with the current parser/core and pure presentation-state functions only.
- The original producer path/commit lineage remains UNKNOWN; the fixture is not promoted to a canonical project document.
- No React/Vitest component test, DOM, renderer, browser/WebKit, Safari, simulator, iPhone, auth, network, runtime, stock Hermes stage, Oracle, Quant or real project was exercised.
- This does not qualify the native interface, PR94 integration, or production behaviour. R07's prior 10/10 on historical parser blob `52728b0d74aa43760636970346a125f04741cfd2` remains a separate result and was not replayed.
- No product code, PR94, main, permission, STOP, service, credential, cost, installation, deployment or activation was changed.

## Decision and next action

Keep the result scoped to current parser/core compatibility on this one exact R07 synthetic fixture. Preserve `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`, and C2 `STOP / NON_EXECUTED`.

The existing next native DEV stage remains gated by the admitted stock-Hermes path. React/DOM and native iPhone qualification remain parked until their specific fixture and environment admissions exist. No additional access is inferred or requested.
