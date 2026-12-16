# M06 — R08 F01/C11 v2 consumer review

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_V2_STATIC_COMPOSITION_AND_PLACEBO_UNKNOWN_CONTRACT_RECONCILIATION` / `UNKNOWN_V2_EXECUTION_CHRONOLOGY` / `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`.

## Scope and anti-overlap

Static, evidence-only M06 consumer review of the post-review R08 F01/C11 composition addendum. M06 did not rerun the witness, change R08 source, modify criteria, or access any real project, hidden corpus/holdout, model, runtime, Oracle or Quant. This receipt does not rewrite the earlier v1 review; its findings remain historically accurate for the v1 artifacts.

Current JARVIS main before this evidence branch: `b66be872df2174551088c222c44baf74231ac175`. Current ETAT blob: `03b5f64ffbc946457a17579c5fe72281e706a89e`. No ETAT change is included here.

R08 support branch: `support/r08-falsification-loop-composition-20261216`, HEAD `a4808dc1d4849775c4c2149ba4ce0238863c051a`.

## Exact primary objects fetched

- Placebo-UNKNOWN preregistration commit: `42d87854249a8908c02a890bceead57cab7c3bbe`, parent `4aa3c91ff46aa36ad8e83085587680ad12b0c72a`, committer time `2026-12-16T01:27:44Z`.
- Preregistration file: `COMPOSITION_PLACEBO_UNKNOWN_PREREGISTERED.md`, Git blob `3cd77cd71bd8e4ffb759effaf5df39a08e976d06`.
- Evidence commit: `a4808dc1d4849775c4c2149ba4ce0238863c051a`, parent exactly `42d87854249a8908c02a890bceead57cab7c3bbe`, committer time `2026-12-16T01:29:41Z`. Its five changed paths are evidence artifacts only; no Astra/JARVIS product source path changed.
- V2 receipt blob: `988cf8a8f32c9329df9b7f7ba957717ab9aa5c36`.
- V2 witness blob: `66dbe057e20a0475d5e45518812ba3667381dca9`.
- V2 terminal blob: `d8200e9e1fb451e52af69d80d43f9ab6259ae673`.
- V2 source-pins blob: `b62770ec49f9bb9324cc377d0bea8dd7183f7f4e`.
- V2 SHA256SUMS blob: `dea9637e005f62b3850e454635842ba9a5c07829`.
- Pinned `science.py` blob: `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Pinned `strategy.pyfrag` blob: `5b8fd8454c705130a9d716ef2e475f1df8c935d5`.

The fetched Git blob identities match the identities recorded in `source-pins-v2.json`. The witness contains pre-load checks for the science Git blob and strategy SHA-256. M06 did not independently recompute the SHA-256 values and did not rerun the witness.

## What the v2 evidence supports

The addendum preregistration narrows its expected contract to a selected primary design whose primary outcome matches one hypothesis. For that case, an absent/non-boolean placebo outcome must yield exactly `UNKNOWN`, preserve the placebo key under each hypothesis's `unknown` list, leave no survivor/winner/primary confirmation, and keep `execution_authorized=False` and `promotion=False`. A placebo observed to contradict both hypotheses is a separate `VETO` case.

Static review of the exact v2 witness confirms the linked synthetic dataflow:

1. `discriminate` supplies the selected design.
2. The placebo predictions are derived with `predict` and passed to `falsifiers`.
3. The selected primary design is read from the selection result; its predictions are derived with `predict` and passed to `falsifiers`, rather than using the v1 hard-coded prediction dictionary.
4. For a selected design, `p_unknown` routes the aggregate result to `UNKNOWN` and clears survivors. The result defaults keep winner absent, primary confirmation false, execution authority false and promotion false.
5. The missing-placebo-outcome test asserts these outcomes. The contrasting placebo-failure test asserts both hypotheses are contradicted, aggregate `VETO`, no survivors/winner/primary confirmation, and no execution/promotion.

The producer terminal reports CPython 3.13.5, `python -I -B -S composition_witness_v2.py`, exit 0, 10 tests, 0 failures and 0 errors. This is a producer-reported execution re-read by M06, not an M06 execution or independent replication.

## Chronology and independence boundary

The Git history proves that the placebo-UNKNOWN protocol commit precedes the evidence commit, and the evidence commit's parent is the protocol commit. It proves protocol-publication-before-evidence-publication. The v2 terminal contains no execution timestamp; therefore the exact time of the test execution relative to the preregistration commit is not directly demonstrated. The producer receipt says the protocol was committed before the run, but that assertion is not independently timestamped by the terminal.

Accordingly, `UNKNOWN_V2_EXECUTION_CHRONOLOGY` is retained. The earlier v1 preregistration chronology also remains `UNKNOWN`, as recorded by M06's separate chronology receipt (commit `11fb2d3a5a27db67db8b32a92c40890a198ff9f4`, receipt blob `8d1a363f5e24ed76d224d627c20464fab9157cbb`). The v2 addendum is a targeted post-review DEV result, not an independent confirmatory replication. The witness and synthetic oracle remain same-author; distinct review is still required.

## Decision and remaining limits

- `PASS_SCOPE_M06_V2_STATIC_COMPOSITION_AND_PLACEBO_UNKNOWN_CONTRACT_RECONCILIATION`: the exact v2 witness and reported terminal address the linked-composition and placebo-UNKNOWN contract for this fixed synthetic design.
- `UNKNOWN_V2_EXECUTION_CHRONOLOGY`: no execution timestamp in the terminal.
- `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`: no independent human review, independent replication, causal finding, model-quality result, utility/gain, F29 qualification, expertise transfer, N4/N5, native integration or adoption is established.
- No source correction to `science.py` is indicated by this bounded review. No criteria or thresholds were changed.
- C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK.

No R08 witness was rerun by M06. No source, main, ETAT, PR, permission, model, runtime, Oracle, Quant, real project, corpus/holdout, cost, STOP, activation or integration state was changed. This branch is evidence-only.
