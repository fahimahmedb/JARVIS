# R08 D04 — Family-conditioned calibration counterexample

**Verdict:** `PASS_SCOPE_SYNTHETIC_FAMILY_STRATIFICATION_COUNTEREXAMPLE / NO_CHANGE_REQUIRED_IN_CALIBRATION_FUNCTION / STRATIFY_AT_CALLER / PARK_REAL_CALIBRATION`.

## Canon, source and ownership

- Main base observed before branch creation: `30a64a1281b82a456d6961f5c60f867a59c8fed1` (2026-12-15 14:08:24Z).
- Support branch: `support/r08-family-calibration-20261215`, created from that exact main SHA. Evidence-only; no main, ETAT, Astra consumer or M02 branch mutation.
- Astra II source snapshot: branch `research/astra-intelligence-phase3` at `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Exact source: `research/astra-intelligence/phase2/astra2/evaluation.py`, Git blob `12b8d1c297594f691a1350aa58c685b1d6af3fb7`; `calibration` lines 195–231.
- Extracted function fragment SHA-256 `dc2b5718f44da91823c6e42d13de5a030b2279461c15fffbebc08b55fe09b9a2`, Git blob `b635c79e5679249dc8d739fa4be8e6d8e4cf5bde`.
- Existing D04 inventory asks for Brier, risk and coverage **by family**. The pinned primitive accepts only `(probability, correct, answerable)` rows and returns one pooled Brier score and one threshold curve. It has no family key; the caller can reuse it once per family without changing the primitive.
- Existing `test_calibration` covers a three-row example, thresholds 0/0.5/1 and NaN rejection; it does not test opposite family-conditioned drift.

This lot is separate from R08 claim #7736426917 (fixed-look vs sequential binomial control in `astra3/learning.py` / `astra2/evidence.py`) and from M02 terminal #7737566519 (F7 transfer-cohort and restoration design). No shared source files, candidate branch or active experiment was modified. The old R08 chat's physical activity remains UNKNOWN.

## Hypothesis and frozen fixture

A pooled calibration summary can remain unchanged while risk moves in opposite directions across two source families. If the caller aggregates first, the risk shift cancels; if it groups first, the shift is visible.

- Two synthetic families A and B.
- 1,000 forced predictions per family in each period; all rows answerable.
- Every prediction is fixed at (p=0.5).
- One threshold only: (t=0.5), unchanged before/after. No threshold selection or tuning.
- Pre-period: each family has 500/1,000 correct.
- Post-period: A has 900/1,000 correct; B has 100/1,000 correct.
- Equal row count and fixed threshold are only a budget proxy; no token, CPU, wall-time or real inference budget was measured.
- These are constructed rows, not independent samples or real source-origin attestations.

## Executed result

| Period / family | Brier | Coverage | Risk | Calibration residual (accuracy − 0.5) |
|---|---:|---:|---:|---:|
| Pre pooled | 0.25 | 100% | 50% | 0 |
| Pre A | 0.25 | 100% | 50% | 0 |
| Pre B | 0.25 | 100% | 50% | 0 |
| Post pooled | 0.25 | 100% | 50% | 0 |
| Post A | 0.25 | 100% | 10% | +0.40 |
| Post B | 0.25 | 100% | 90% | −0.40 |

Pooled Brier and risk deltas are both zero. Family A risk improves by 40 percentage points while family B risk worsens by 40 points; the post-period family risk gap is 80 points. Both families retain 100% coverage and zero false refusals in this fixture.

A deterministic 101-point grid (family A accuracy 0–100% in 1-point increments, family B set to its complement) preserved pooled Brier 0.25, pooled risk 0.50 and pooled coverage 100% in every case. The largest family risk gap reached 100 points.

## Decision and minimal consumer guidance

No defect in the calibration primitive is demonstrated: it already computes the requested statistics for any supplied subset. The minimal requirement is **stratify at the caller**: partition forced labelled rows by independently attested family before calling `calibration`; preserve per-family (n), Brier, risk, coverage, false refusals, correct abstentions and undefined-risk states. Keep pooled results only as a supplement and never let a good pooled average hide the worst family.

**No code patch, no new model, no integration and no promotion.** The real calibration question remains PARK until M02/M05 admit and provide labelled forced predictions from distinct, independently attested origins, with a frozen threshold and an independent score/reference. No N4/N5, D04 completion, model calibration quality or real-world drift is claimed.

## Execution

Command: `python3 -I -B witness.py`.

Environment: CPython 3.13.5, isolated local Linux container, standard library only. The runner loads the exact extracted source fragment after checking its SHA-256, executes the pinned function, then compares pooled and family-separated reports. It also checks the 101-point cancellation grid. Exit status 0; stderr empty.

- Witness Git blob expected after publication: `957c5a300b5f2639150af6a635063ca402d1e8da`.
- Fragment Git blob: `b635c79e5679249dc8d739fa4be8e6d8e4cf5bde`.
- Terminal log SHA-256: `70b88c6776b742861642ab80901b73858d48c44a840472d265d3ca65754aff03`.
- Terminal log Git blob expected after publication: `d335944e6ae0a83d8950ca7c7edb9a34d352c9ae`.

## Limits and review

The test proves only a finite synthetic reporting counterexample. It does not show that any deployed model has drifted, that the two fixture families are independent, or that Brier score is generally uninformative. The calibration residual is a descriptive diagnostic, not a significance test. Threshold and sample sizes were fixed by construction, not selected from outcomes.

No distinct reviewer has reviewed this candidate; R08 does not self-qualify it. Integration remains with M02/M05. No changes to main, ETAT, runtime, models, Oracle, Quant, credentials, permissions, budget, services or projects. No STOP, blocked or masked operation replayed.


## Addendum — family-level abstention and refusal guard

A second fixture was added under the same frozen threshold (t=0.5), with 1,000 rows per family and (p=0.4) for every row:
- Family A: all rows answerable but abstained; 1,000 false refusals, zero correct abstentions, coverage 0%, risk `None`.
- Family B: all rows unanswerable and correctly abstained; zero false refusals, 1,000 correct abstentions, coverage 0%, risk `None`.
- Pooled output: 1,000 false refusals and 1,000 correct abstentions, coverage 0%, risk `None`. Without the family split, the aggregate does not identify which family bears the false refusals.

The witness now asserts that undefined risk remains `None` and that the family-specific refusal counts remain distinct. The exact local witness bytes were re-read and matched the published witness Git blob `957c5a300b5f2639150af6a635063ca402d1e8da`; the terminal log is Git blob `d335944e6ae0a83d8950ca7c7edb9a34d352c9ae`, SHA-256 `70b88c6776b742861642ab80901b73858d48c44a840472d265d3ca65754aff03`. Both execution and publication now refer to the same witness bytes.


## Current-state reconciliation after publication (2026-12-15 14:18Z)

- Current main observed: `bbf0a3dc1b418f46b023d0bb6896918c444699a7` (M05 status-summary update); current ETAT blob `6db3b820219be8db459262e390d91eb4220604d6`.
- Support branch HEAD: `3341e7d319686628c4e0a0785fae70ef7a2664a9`; comparison to current main: 8 commits ahead / 5 behind. The branch delta remains exactly the four evidence files in this directory. No rebase, merge, PR or ETAT edit; the evidence branch is not an integration candidate.
- Latest issue #21 comment observed: #7737978137 (14:17:32Z). Latest R08 work claim remains E03/D04 #7736426917; no R08 terminal for it is visible in the latest comments. The old chat's physical activity remains UNKNOWN; no exclusive takeover is claimed.
- M02 C2 remains NON_EXECUTED and the Hermes destination remains protected/inaccessible to this agent in current ETAT. This synthetic DEV lot did not touch D01, C2, Hermes, the M02 family-transfer PR90, or the pending E03/D04 sequential experiment.
- No new reviewer evidence exists yet. The candidate remains unreviewed and unqualified; M02/M05 own any D04 adoption decision.


## Latest reconciliation (2026-12-15 14:28Z)

- Current main observed: `21bea668bde75ae85fdb42f1de5b0aac32fff471`.
- Current comparison for this evidence-only branch: `support/r08-family-calibration-20261215` is 9 commits ahead / 7 behind; the branch delta remains only the four files under this directory. No rebase or merge; it remains a non-integration evidence branch.
- Latest R08 issue comment is #7738263912 (G01 terminal). The D04 synthetic family-stratification result is published at #7738024386. The older R08 E03/D04 sequential-holdout claim #7736426917 still has no terminal in the observed issue comments. Old chat activity remains UNKNOWN.
- Current ETAT continues to leave M02 C2 NON_EXECUTED and Hermes destination/bootstrap unresolved. This synthetic D04 witness does not alter those conditions and does not authorize D01 or N4/N5.


## Downstream reference without promotion (2026-12-15 14:27Z)

M06 comment #7738270762 cites this D04 witness as a synthetic counterexample in its procedural-transfer crosswalk and recommends keeping source/holdout, task/family/role, and partial/full success separate, with pooled metrics secondary. The same M06 comment explicitly states that R08 D04 remains synthetic and **unreviewed**. This is evidence of downstream documentary reuse, not an independent review, D04 completion, or adoption. Reviewer and M02/M05 consumer decision remain outstanding.
