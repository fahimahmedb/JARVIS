# M06 — R08 mixed-cohort follow-up candidate consumer review

Date: 2026-12-16

**Disposition:** PASS_SCOPE_M06_R08_FAMILY_LABEL_GUARD_AND_LOSS_VETO_CANDIDATES_CONSUMED / UNKNOWN_TRUE_FAMILY_INDEPENDENCE_AND_CUSTODY / BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION / PARK_COMBINED_SOURCE_INTEGRATION_AND_ADOPTION.

## Scope and anti-overlap

Read-only M06 consumer review of two new R08 synthetic DEV candidates published after the earlier M06 mixed-cohort boundary review. This addendum consumes only the new candidate evidence; it does not replay the prior three-case witness or either new 4/4 regression. No hidden or real holdout, model, runtime, Oracle, Quant, real project, or shared effect was accessed.

Prior M06 review: receipt branch m06/r08-mixed-cohort-veto-consumer-20261216, receipt blob c6d5752af6b824f9b3055dab67e459fc04b514f5. Its findings were (1) transfer did not enforce unique holdout family labels and (2) a loss-VETO result could retain a numeric conditional_p. Those findings define this follow-up scope.

## Canon and exact candidate branches

JARVIS main at review: c7ef7e6042669566e875bd7a93b3d9a9a5612eda. ETAT blob: 6245f44b20f3b280fe8993dbc91eda6bb74d7f9c. MANDAT blob: 7e70cc8ad2c11bf31135ba49f27c8f24862b2224. AGENTS blob: cc8adf9ab5ba620f242f64898aee50464778d1fc. Active role index blob: e52f1f183569cab448fa78afc4eb49ef93c5a4f9. evidence-validation skill blob: 78654002a6be820171058a71125d776f5f2fb89e.

### Candidate A — holdout family-label guard

- R08 branch: support/r08-mixed-cohort-family-guard-20261216, HEAD 57f964fe84b78744d0663a2fbe2df6eb98009208.
- Compare to reviewed main: 14 commits ahead / 145 behind; merge-base 750e573d2d42a0fa229253eb722f3e03333820ee. All 12 changed paths are under evidence/r08/mixed-cohort-veto-20261216; no product/source path changed.
- Receipt blob: 3a5317a84e553a7f31338c14b595e6a9b1ccea3e.
- Candidate evidence_family_guard.pyfrag blob: 84131a1a887c6a8a907b7507bde96bb96c4a60a0.
- Regression family_guard_regression.py blob: e35f1ceb6e0745341608906f7e42cc38230596ca.
- Executed terminal blob: a0e72b844f50d421b5c88f7f937baf27e8603ade.
- Manifest blob: da7928e6e4d9e73d6d7d08eca05fdef7195f5580.

The minimal diff is limited to transfer: it initializes holdout_families, rejects a holdout row whose family label is already present in that set, and records the label after existing admission checks. Producer-reported execution is CPython 3.13.5, python3 -I -B -S family_guard_regression.py, exit 0, 4/4 tests: baseline duplicate-family acceptance reproduced; candidate duplicate-family rejection passed; unique-family positive control passed; critical-VETO conditional_p=None passed. M06 consumed the exact terminal and source blobs; it did not rerun these tests.

### Candidate B — suppress conditional p when status is VETO due to loss

- R08 branch: support/r08-loss-veto-no-pvalue-20261216, HEAD c056552fe4ea478a0118250a14027a0cd8f9a52d.
- Compare to reviewed main: 8 commits ahead / 145 behind; merge-base 750e573d2d42a0fa229253eb722f3e03333820ee. All 12 changed paths are under evidence/r08/mixed-cohort-veto-20261216; no product/source path changed.
- Receipt blob: 703e3810eef068420dbdc075a0fb3f88f194f04f.
- Candidate learning_loss_veto.pyfrag blob: 381a81fa8eada5d6c38cd30c004152b84f529ff2.
- Regression loss_veto_regression.py blob: bb11434830eaa23d2ca887f9887ef4a3b289cfee.
- Executed terminal blob: bb0ce272b01c33cac896de66ca91d5273230c702.
- Manifest blob: 221dfc06e1c0608febf9c2e913185e8c43be6822.

The minimal diff adds not metrics[losses] to the existing conditional-p eligibility predicate; metrics and the final VETO status remain unchanged. Producer-reported execution is CPython 3.13.5, python3 -I -B -S loss_veto_regression.py, exit 0, 4/4 tests: baseline loss-VETO with numeric conditional p=0.048494525249423236 reproduced; candidate loss-VETO returns conditional_p=None; positive win control retains the baseline p-value; critical-VETO remains without p. M06 consumed the exact terminal and source blobs; it did not rerun these tests.

Both regression scripts pin their baseline and candidate Git blobs before loading the source-slice modules. The booleans independent=True and frozen=True are fixture inputs, not custody or independence evidence.

## Consumer challenge and remaining limits

1. The family guard enforces uniqueness of the supplied family strings within a holdout and disjointness from discovery labels. It does not establish that labels are canonical or custodian-verified. Distinct spellings or aliases can still represent the same underlying family; the code has no independent identity source or family-provenance check. Therefore true family-level independence remains UNKNOWN. The R08 receipt explicitly limits the result to label uniqueness.
2. The loss-VETO candidate suppresses the producer-side conditional p-value when metrics.losses is nonzero. It does not remove the consumer obligation to treat status=VETO as a hard stop before interpreting any p-value or selecting a winner. No consumer-side status-first test is included in either candidate branch.
3. The two candidates are on separate evidence-only branches. No combined witness demonstrates their composition, and neither candidate is integrated into the active Astra source. The family-guard branch retains the baseline loss-p behavior; the loss-VETO branch retains the baseline family-transfer behavior.
4. No source-family custody, independent oracle, true independence, scientific utility, model-quality gain, expertise transfer, F29, N4/N5, native integration, or adoption is demonstrated. The synthetic fixture flags do not change this.

## Decision and next action

- PASS within the narrow source-slice scope: the family-label guard rejects repeated supplied family labels; the loss-VETO candidate withholds conditional_p for a loss-VETO result while preserving the positive-win control.
- Keep UNKNOWN on true family independence, canonical family identity, and custody.
- Keep BLOCK on claiming consumer status-first VETO handling as integrated or proven; M02/M03 must own and test that consumer boundary.
- PARK combined source integration and adoption pending a combined candidate review, trusted family-unit semantics, consumer-side status-first regression, and distinct review.

No Astra source, JARVIS main, ETAT, PR, skill, threshold, model, runtime, Oracle, Quant, real project, corpus/holdout, permission, service, credential, cost, activation, C2, or STOP state was changed. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. No prior three-case witness or new 4/4 test was rerun by M06.
