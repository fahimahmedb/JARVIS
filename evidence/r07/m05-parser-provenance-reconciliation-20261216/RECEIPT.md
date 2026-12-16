# R07 — M05 parser consumer provenance reconciliation

**Disposition:** `PASS_SCOPE_TESTED_COPY_IDENTITY` / `UNKNOWN_ORIGINAL_PROJECTION_IDENTITY` / `PARK_EQUIVALENCE_AND_REPLAY`

## Question

Does the prior 10/10 M05 parser-consumer result test the synthetic projection blob claimed by its source pins, or a different copy present on the evidence branch?

## Primary evidence re-read

- Prior R07 evidence branch: `support/r07-m05-parser-consumer-20261216`, HEAD `18870a98bd0ff1e913357c06321a940d92503de6`.
- Test file: `r07-m05-bridge.test.mjs`, blob `b6477766190615a387c805901fabe0ea4b81242d`; it reads `./m04-projection-small.json`.
- Exact file read from that branch: `evidence/r07/m05-parser-consumer-20261216/m04-projection-small.json`, blob `2a2c6d24e9addab625fb6e48e0ee76c2543ef324`, 1,568 bytes.
- The previous `source-pins.json` blob `53c05074467bbaa5af400866ccaba86a6daff697` instead records `current_R07_synthetic_binder_projection` as blob `625dff75b6504ee2163019c08ede64de42f892dc`, 1,569 bytes, without a path or source commit.
- A fresh GitHub blob fetch for `625dff75b6504ee2163019c08ede64de42f892dc` returned HTTP 404. Its content and relationship to the tested copy therefore remain unknown; no semantic or byte-equivalence is inferred.
- PR94 remains OPEN/DRAFT, HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`. Its parser path still resolves to blob `52728b0d74aa43760636970346a125f04741cfd2` (18,900 bytes), matching the prior pin.

## Result

The prior `10/10 PASS` remains reusable **only for the exact tested branch copy** `2a2c6d24e9addab625fb6e48e0ee76c2543ef324`. It does not establish that the unavailable blob `625dff75b6504ee2163019c08ede64de42f892dc` was tested or that the two blobs are equivalent.

This is a provenance correction, not a new parser test. The 10 tests were **not** replayed.

## Freshness and branch boundary

- Current main at reconciliation: `145d75fae0bf186dba8513878f3a77cf1e903da2`; current `ETAT.md` blob `e7b4d2e5138abc53c6dc7f12782d305ffbc0c684`.
- The old reconciliation pinned main `96195db35b1f5fdc9ee4fe76880913005af80ae5` and is stale.
- From the prior R07 branch base `3db2af768b15cf68b9a52549ce35c0429a7872cc`, current main has 25 commits and only two changed paths: `ETAT.md` and `evidence/m01/oracle-wake-stop-resume-review-20261216/RECEIPT.md`.
- Comparing the prior R07 branch to current main gives merge base `3db2af768b15cf68b9a52549ce35c0429a7872cc`; main is 25 commits ahead and the R07 branch is 9 commits ahead. The main-side changes are the two paths above. No parser/product source change was found.
- No rebase, merge, or mutation of the prior R07 branch was performed. This reconciliation is published on a separate evidence-only branch based on current main.

## Limits and decision

- Original projection blob identity/provenance: `UNKNOWN`.
- Equivalence between the unavailable original claim and the tested branch copy: `UNKNOWN`.
- Prior parser result: scoped to the exact copy, not promoted to full M05 or live-route compatibility.
- No test replay, product-code change, PR94 change, permission change, STOP change, service, network, credential, real project, Oracle, Quant, renderer, or activation.
- No independent reviewer is claimed.

**Next consumer action:** M05 may reuse the 10/10 result only for the exact tested copy. If the original 1,569-byte projection is later recovered, pin its path, commit, blob, and byte length before making any equivalence claim.
