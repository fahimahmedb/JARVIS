# R08 — combined mixed-cohort producer candidate

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_R08_COMBINED_SYNTHETIC_PRODUCER` / `UNKNOWN_CANONICAL_FAMILY_IDENTITY_AND_TRUE_INDEPENDENCE` / `BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

## Purpose and ownership

M06's latest consumer review required a combined candidate review, trusted family-unit semantics, and a consumer-side status-first regression. This R08 lot composes the two already-published producer-side candidate fragments in one source-slice witness. It does not modify the consumer branch or Astra source. M02/M03 retain consumer behavior and integration; M06 retains independent review.

## Canon and inputs

- Base main: `bff1548da6ca7d36b0fc1b0aaa97364b38924ea7`.
- ETAT at base: `e7cfc8a96f6107d26c5309d03c86716ce165f60f`.
- MANDAT: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS: `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- R08 role: `dca4f3642864aa91672afc2a27b417a28858fcbd`.
- M06 review: `m06/r08-mixed-cohort-candidate-consumer-review-20261216`, commit `af7b67f5cce3620cd354f9fca681173cd1f88f68`, receipt blob `b57384dabbd65e66c18b3e623102c0fd70a229e0`.
- Baseline fragments: `support/r08-mixed-cohort-veto-20261216` @ `298a9658ccbe6b3f888354027f40c641e24c4ded`; `learning.pyfrag` `b309c414a7574c3353586c3f979a07d4dd4b4063`, `evidence.pyfrag` `2017400e576fdba875828985c008c2f082e07ab8`, `strategy.pyfrag` `b87b73c18389157c0b8dd3d2f1ace903921c953e`.
- Family-guard candidate: `support/r08-mixed-cohort-family-guard-20261216` @ `57f964fe84b78744d0663a2fbe2df6eb98009208`; candidate blob `84131a1a887c6a8a907b7507bde96bb96c4a60a0`.
- Loss-VETO candidate: `support/r08-loss-veto-no-pvalue-20261216` @ `c056552fe4ea478a0118250a14027a0cd8f9a52d`; candidate blob `381a81fa8eada5d6c38cd30c004152b84f529ff2`.

## Combined artifact and test

- Branch: `support/r08-mixed-cohort-combined-composition-20261216`.
- Files: five exact pinned source fragments, `combined_regression.py`, `terminal.log`, `SHA256SUMS`, and this receipt under `evidence/r08/mixed-cohort-combined-20261216/`.
- Command actually executed: `python3 -I -B -S combined_regression.py`.
- Runtime: CPython 3.13.5; exit 0; **8/8 tests PASS**.
- The runner verifies all five Git blob pins and asserts both candidate fragments are exact minimal single-purpose deltas before loading the baseline and combined candidate modules.

## Results and challenge

1. Baseline acceptance of repeated holdout family labels is reproduced; the combined candidate rejects the duplicate label before returning a decision.
2. A distinct-family positive control remains accepted.
3. Baseline loss-VETO returns `status=VETO` with `conditional_p=0.048494525249423236`; a p-only consumer misreads this as below 5%. The combined candidate keeps `status=VETO` and returns `conditional_p=None`.
4. The positive-win control retains the baseline conditional p-value; critical VETO remains without a p-value.
5. **Counterexample retained:** `holdout-family` and `HOLDOUT-FAMILY` are accepted as distinct labels. The guard enforces exact-string uniqueness, not canonical family identity or provenance.

## Limits and decision

- Synthetic DEV fixtures only. `independent=True` and `frozen=True` are fixture inputs, not evidence of custody or actual independence.
- The producer-side composition is demonstrated only in this source-slice witness. No full Astra package, product-source integration, consumer-side status-first regression, or native runtime is demonstrated.
- True family-level independence, canonical identity, provenance, independent oracle, scientific utility, model-quality gain, expertise transfer, F29, N4/N5, and production qualification remain UNKNOWN/BLOCK/PARK as applicable.
- No model inference, inference-provider/runtime network call, real corpus/holdout, Oracle, Quant, real project, service, credential, permission, cost, activation, merge, PR, main, or ETAT was changed. GitHub was used only to publish and verify this evidence branch. C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`.
- Previous chat activity is not observable and remains `UNKNOWN`. No existing branch with this combined-composition name was found; this work was published on a new branch without overwriting existing R08/M06 artifacts.

**Decision:** `PASS_SCOPE_R08_COMBINED_SYNTHETIC_PRODUCER`; `UNKNOWN_CANONICAL_FAMILY_IDENTITY_AND_TRUE_INDEPENDENCE`; `BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION`; `PARK_SOURCE_INTEGRATION_AND_ADOPTION` pending M02/M03 consumer contract, trusted family-unit semantics, and distinct M06 review.

## Post-publication exact-harness verification

After the corrected `combined_regression.py` was committed, the branch was fetched at pre-run HEAD `3decad81644b7a81b84af14bbef7fe82922a19c1`. The fetched script Git blob was `ee260230590870b1ba6f9e0706615378f02e3c8e`, matching the local script bytes; its SHA-256 was `c1b81b2422934e3283c5727dd9b88bf9756c7ba1d47f0776a12da7d168a4269d` both before and after execution. All five source fragment Git blob pins were also rechecked and matched.

The exact command `python3 -I -B -S combined_regression.py` was then executed against those byte-identical script and source files: CPython 3.13.5, exit 0, 8/8 PASS. The refreshed `terminal.log` records the script SHA-256 before/after, all source Git blob pins, test names, and exit code. This supersedes the earlier terminal's weaker linkage to the corrected script and closes the `UNKNOWN` test-status caveat noted during cross-role review. No source or consumer integration was performed.
## Artifact SHA-256

- `combined_regression.py`: `c1b81b2422934e3283c5727dd9b88bf9756c7ba1d47f0776a12da7d168a4269d`.
- `terminal.log`: `0aaca51b56d4f997b2ee0435b38308b693511f3cb0b9d11d761667b04938253c`.
- `SHA256SUMS`: `5ace9526bf3c2618c368294a73c9dbdd6d62ee56de5df4ca668fe117a80c8de4`.
