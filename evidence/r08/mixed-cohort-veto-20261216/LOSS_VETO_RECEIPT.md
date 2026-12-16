# R08 — suppress conditional p-value when the result is VETO

**Disposition:** PASS_SCOPE_R08_SYNTHETIC_PRODUCER_REGRESSION / PARK_CONSUMER_INTEGRATION / PARK_ADOPTION_PENDING_DISTINCT_REVIEW.

## Trigger and ownership

M06's consumer boundary review (commit e420efe665f51d82172257ed97c5cf03d3ac821c; receipt branch m06/r08-mixed-cohort-veto-consumer-20261216) found that the loss-VETO path can return a numeric conditional_p alongside status=VETO. M06 explicitly requires consumers to gate on status first. R08 owns this evidence-only producer candidate and its synthetic tests; M02/M03 retain consumer behavior and integration responsibility.

## Exact basis

- Branch: support/r08-loss-veto-no-pvalue-20261216.
- Base: support/r08-mixed-cohort-veto-20261216 at 298a9658ccbe6b3f888354027f40c641e24c4ded.
- Baseline learning.pyfrag Git blob: b309c414a7574c3353586c3f979a07d4dd4b4063.
- Baseline evidence.pyfrag Git blob: 2017400e576fdba875828985c008c2f082e07ab8.
- Baseline strategy.pyfrag Git blob: b87b73c18389157c0b8dd3d2f1ace903921c953e.
- Candidate learning_loss_veto.pyfrag Git blob: 381a81fa8eada5d6c38cd30c004152b84f529ff2.
- Regression script Git blob: bb11434830eaa23d2ca887f9887ef4a3b289cfee.

## Minimal candidate change

Only the conditional-p eligibility predicate in validate changes: add `and not metrics["losses"]` alongside the existing critical-row exclusion. The metrics, VETO status, thresholds, training/holdout rows, and exact-tail calculation are unchanged. A loss still produces status=VETO, but no conditional p-value is emitted. A non-VETO positive result retains its prior conditional p-value.

## Tests actually executed

Command: `python3 -I -B -S loss_veto_regression.py`
Runtime: CPython 3.13.5; exit 0; 4/4 tests PASS.

1. Baseline counterexample: 59 avoided, one applied loss, status=VETO, numeric conditional p=0.048494525249423236 — reproduced.
2. Candidate same case: status=VETO, losses=1, conditional_p=None — PASS.
3. Positive control: one applied win, no losses; candidate retains exactly the baseline conditional p-value and status BELOW_5PCT_ON_ASSUMPTIONS — PASS.
4. Critical-VETO control: status=VETO and conditional_p=None — PASS.

The script pins the exact Git blobs of all three baseline fragments and the candidate fragment before executing the source-slice modules. The booleans independent=True and frozen=True are fixture inputs only, not evidence of custody or actual independence.

## Limits and decision

This is synthetic DEV evidence only. It does not establish true independence, validate source-family assignment, fix the consumer's obligation to treat VETO as a hard stop, prove scientific utility, integrate Astra, or qualify any model/runtime, Oracle, Quant, production, or promotion. The family-label guard is a separate candidate branch and is not included here.

**Decision:** retain this minimal producer candidate for M06/M02 review. M02/M03 must still check status before any p-value or decision. Keep source integration and adoption PARK until distinct review and consumer-side tests. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. No source owner file, main, ETAT, PR, threshold, permission, service, credential, cost, activation, Oracle, Quant, or STOP state was changed.

## Artifact checksums

LOSS_VETO_SHA256SUMS records SHA-256 values for the three baseline fragments, candidate, regression script, executed terminal log, and minimal diff. Manifest Git blob: 221dfc06e1c0608febf9c2e913185e8c43be6822; manifest SHA-256: f99111dad45cd98beebf6da4cdebf89bc427247910d6c2fec6b920ce6dcecab8.
