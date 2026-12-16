# R08 — Statistical unit versus transfer family

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_SYNTHETIC_DEPENDENCE_COUNTEREXAMPLE` / `UNKNOWN_CANONICAL_ORIGIN_CUSTODY` / `PARK_CONSUMER_CONTRACT_AND_ADOPTION`.

## Decision addressed

At branch creation, main was `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`. Final readback is main `02f760c83c50a233fc1bc28d3834181e04f21f9d`, with `ETAT.md` blob `34ade4164c8fcf334b68569cce63738964906c9f`; the intervening main commit only adds the M06 I7.f consumer receipt. The R08 section still leaves this next action open: R08/M02 must define the unit of independence and decide whether to require family uniqueness or justify independence by origin under the frozen protocol.

M06's consumer review #7757771880 records:
- `UNKNOWN_TRUE_FAMILY_INDEPENDENCE_AND_CUSTODY`;
- `BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION`;
- family-label uniqueness and loss-VETO producer candidates were consumed without rerunning their tests;
- source integration and adoption remain PARK.

This lot addresses only the statistical semantics. It does not change the consumer contract, source, thresholds, or owner decision.

## Existing evidence reused — no replay

- R08 family guard: `support/r08-mixed-cohort-family-guard-20261216` @ `57f964fe84b78744d0663a2fbe2df6eb98009208`; producer-reported 4/4 tests. It rejects repeated supplied family strings.
- R08 loss-VETO p suppression: `support/r08-loss-veto-no-pvalue-20261216` @ `c056552fe4ea478a0118250a14027a0cd8f9a52d`; producer-reported 4/4 tests.
- M06 consumer review: https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7757771880.
- R08 parent-versus-pair weighting witness: `support/r08-cluster-7722132358` @ `151c6af9bbb1762067d04fe631ba8db00ea8ddba`. It showed that repeated pairs from one parent must not be counted as additional independent parents; its three-parent fixture was synthetic.
- R08 family-calibration witness: `support/r08-family-calibration-20261215` @ `3ebd7f543132cdba2e2edcaec5b25e570d8feb77`. It showed that pooled calibration can hide opposing family-specific behaviour; synthetic only.
- R08 origin-alias witness: `support/r08-origin-alias-20261215` @ `c6a2354077a96c03e10b705cf58eb0290a65e11d`. It showed that distinct source names can alias the same evidence basis; its own receipt classifies it as a supplementary extension, not a new independent lot.

No previous test or witness was rerun.

## Separate concurrent R08 candidate — status not inferred

The branch `support/r08-mixed-cohort-combined-composition-20261216` currently points to `3decad81644b7a81b84af14bbef7fe82922a19c1` (03:22:19Z). Its parent `50472edec31201c32ab91903187f9bbaf662c02a` (03:21:49Z) changes only `combined_regression.py`, correcting the Git-blob NUL prefix and newline escapes in the exact-delta assertions; the current script blob is `ee260230590870b1ba6f9e0706615378f02e3c8e`. The latest documentation commit changes only the receipt. The `terminal.log` remains blob `24085a9ee0a61aef28e0ae6f0e4a35002c87486a`, unchanged across the harness fix. I found no terminal proving that the corrected harness itself was executed after this fix. Therefore the prior 8/8 is not promoted to a verified result for the current HEAD; current corrected-harness execution is `UNKNOWN`. This lot did not rerun or modify that branch. The previous chat's physical activity remains `UNKNOWN`.

## Method sources

1. Cochrane Handbook, version 6.5.1 (2026), Chapter 23, updated November 2026: cluster members can be correlated; treating them as independent can produce artificially small P values; analysis should be at cluster level or use methods that account for clustering. https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-23
2. CONSORT extension for cluster-randomized crossover trials, BMJ 2025: reporting should define the cluster (unit of randomisation), its composition, and the intended estimand. https://www.bmj.com/content/388/bmj-2024-080472

These are methodological references, not evidence that JARVIS data are clustered.

## Frozen synthetic counterexample

Let the marginal error probability be `q = 1/20` and let `n = 59`.

- Independent model: 59 Bernoulli observations are independent. The probability of zero errors is `(19/20)^59 = 0.048494525249423...`.
- Perfectly clustered model: all 59 observations share one Bernoulli parent. Each observation still has marginal error probability 5%, but the probability of zero errors is `19/20 = 0.95`.
- The fixture deliberately assigns 59 distinct `origin` strings and 59 distinct `family` strings while all observations share one latent dependence cluster.

Thus uniqueness of the supplied strings does not identify the joint dependence structure. This reproduces the numeric scale of the baseline conditional-p hazard recorded by M06, but it is not a JARVIS source test or a claim about real observations.

## Executed test

- Runtime: CPython 3.13.5.
- Command: `python -I -B -S independence_unit_counterexample.py`.
- Exit: 0.
- Result: 4/4 unittest methods PASS; zero failures and zero errors.
- The script uses exact `Fraction` arithmetic and the standard library only.
- Script SHA-256: `c52b26e16db009f4d0a292f59cdd3ae39ba65c047adb7335e64f336943d83e06`.
- Terminal SHA-256: `f237f904d31ea3e5c46acf849c295abd7cec7318e2e1a3f86467dfb4d764b366`.

This is a finite mathematical counterexample, not an execution of Astra, the complete package, a model, a corpus, a runtime, or a consumer.

## Proposed contract for M02/M03 — not adopted

Keep two concepts separate:

1. **`origin` — independent sampling/assignment unit.** It must identify the canonical independent parent, not an attempt or a caller-generated alias. Its lineage and independence must be attested by an existing trusted provenance source. A unique string is not that attestation.
2. **`family` — transfer/generalisation group.** Family disjointness is relevant when the claim is transfer to unseen families. It is not automatically the statistical sampling unit and must not be used as proof of independence unless its semantics and provenance explicitly establish that it is also the dependence cluster.

Consequences:

- The family guard may remain a conservative requirement for an out-of-family transfer claim.
- For an origin-level statistical claim, count independently attested origins, not attempts or unverified labels. Repeated observations within a true dependence cluster require cluster-level aggregation or a cluster-aware analysis; they must not be counted as independent Bernoulli cases.
- If trusted origin/family provenance is absent, keep the inferential result `UNKNOWN` and `conditional_p=None`; do not treat `independent=True` or `frozen=True` caller booleans as proof of custody or preregistration.
- If one observation per trusted origin is established by design, origin-level inference may be considered under the already frozen protocol. Whether family uniqueness is additionally required depends on the declared transfer estimand.
- Reuse existing provenance and consumer surfaces; this note proposes no new registry, memory, queue, schema field, architecture, threshold, or experiment.

M02/M03 retain consumer and protocol ownership. M03/M04 retain source-identity and provenance ownership. M06 retains distinct consumer review. R08 does not self-approve or integrate this proposal.

## Limits and safety boundary

- No real or hidden holdout, model, Oracle, Quant, project, service, credential, permission, or runtime was accessed.
- No source code, main, `ETAT.md`, PR, threshold, corpus, model, service, or integration was changed.
- No C2, R4, R8, or other STOP was lifted or exercised. No cost or activation occurred.
- The physical activity of the prior R08 chat remains `UNKNOWN`; this lot is on a separate support branch and does not claim that chat has stopped.

## Final canonical recheck

- Main HEAD: `02f760c83c50a233fc1bc28d3834181e04f21f9d`, commit `docs(M06): consume I7.f synthetic profile guard evidence`; the intervening diff is `ETAT.md` only. The R08 mixed-cohort section and its next action are unchanged.
- This support branch HEAD: `1abf3d290dcc664e2ae20343e613d706dcd5eb6a`; compare to current main: 5 commits ahead / 1 behind, merge-base `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`. The branch delta is exactly the four evidence files in this directory. No rebase or merge.
- No new issue #21 comments were present on pages 21–22 after the observed page-20 activity. This is not proof that the previous R08 chat has stopped; its physical activity remains `UNKNOWN`.
