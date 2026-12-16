# R07 — M05 parser consumer recheck with reconstructed 1,569-byte projection

**Disposition:** `PASS_SCOPE_EXACT_PROJECTION_BLOB_625D` / `UNKNOWN_ORIGINAL_SYNTHETIC_PRODUCER_LINEAGE` / `PARK_CURRENT_PR94_PARSER_AND_UI`

## Question

Does the prior R07 parser-consumer compatibility suite pass against the exact 1,569-byte projection blob claimed by the original source pins, rather than only the 1,568-byte file present on the earlier evidence branch?

## Primary evidence and reconstruction

- Prior R07 evidence branch: `support/r07-m05-parser-consumer-20261216`, HEAD `18870a98bd0ff1e913357c06321a940d92503de6`.
- Exact prior file: `evidence/r07/m05-parser-consumer-20261216/m04-projection-small.json`, Git blob `2a2c6d24e9addab625fb6e48e0ee76c2543ef324`, 1,568 bytes.
- The source pin had claimed blob `625dff75b6504ee2163019c08ede64de42f892dc`, 1,569 bytes. The exact bytes are recovered by appending one LF byte to the 1,568-byte file. Recomputed Git blob SHA-1 is exactly `625dff75b6504ee2163019c08ede64de42f892dc`; SHA-256 is `d4d3635f114f55658348abd89e7a1638e55dc6177cec5c2380e70f1c82d02ae1`.
- The two JSON byte sequences differ only by that final LF and parse to equal JSON values. The prior 404 therefore reflected an unavailable Git object, not an irreconcilable payload.
- The recovered 1,569-byte file is included in this evidence branch so the exact object becomes addressable. The original source path/commit lineage remains `UNKNOWN`: the earlier pin described a synthetic output from the R07 binder witness, not a canonical project file.

## Exact tested sources

- Parser snapshot from the prior branch: `m05-consultation-summary.ts.gz.b64`, blob `a39d6329b4fb227ff7a872b71e46146463c840eb`, 6,864 bytes; snapshot SHA-256 `60a8e227d87386f7a4ea61f4817ff69fe4233963d453009a67bf91c739169c33`.
- Decompressed parser: Git blob `52728b0d74aa43760636970346a125f04741cfd2`, 18,900 bytes; SHA-256 `0a7a23de6ffa0522625b004e76d13ba1d7ee4632bdc7e6aa5c8fdeca470285f3`.
- Test: `r07-m05-bridge.test.mjs`, blob `b6477766190615a387c805901fabe0ea4b81242d`, 4,402 bytes; SHA-256 `dbb045355d77706363309ef770f75e1a50a1e7d6a7dee69341d6d0c355c63ca4`.
- Other exact fixtures: 52,412-byte projection blob `23ceecb840435bb2d10b76d58b74192d1b6ac917`; M05 two-segment fixture blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Executed result

Node.js `v22.16.0` ran:

```sh
node --experimental-strip-types --test r07-m05-bridge.test.mjs
```

**10/10 PASS**, 0 failures, exit 0. The suite imported the exact parser blob `52728...` and read the reconstructed exact 1,569-byte projection blob `625d...`, alongside the pinned prior R07 projection and M05 fixture. `terminal-output-transcript.txt` preserves the captured command output; its SHA-256 is `0ca06aa689d545c9c20b2d09633c3009b510e87c82519041788f672596026437`.

This recheck supersedes only the prior `UNKNOWN_ORIGINAL_PROJECTION_IDENTITY` for the bytes: the claimed 1,569-byte blob is reconstructed and tested. It does not recover the original producer path/commit or establish a canonical project-file lineage.

## Limits — not promoted

- The result qualifies only `summarizeProjection` and `canDiscloseProjection` on historical parser blob `52728...` with projection blob `625d...`.
- PR94 remains OPEN/DRAFT. Its current parser is blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`; this 10/10 result does **not** qualify that later parser.
- `receiveConsultation`, `isProofOpen`, `toggleProof`, React/Vitest/DOM, native renderer/app build, WebKit/Safari/iPhone, full package suite and strict TypeScript check were not run here. The separate M05 path-contract result 3/3 on parser blob `3731...` remains a distinct, already recorded result and was not repeated.
- No code, PR94, main, permissions, STOPs, services, network, credentials, real projects, Oracle, Quant, cost, activation or promotion changed. No independent review is claimed.

**Next action:** retain this PASS only for the exact historical parser/projection pair. M05 owns the current parser and UI qualification; M03/M04/M06 retain their separate ownership. Revisit original source lineage only if a concrete canonical path/commit is later supplied.
