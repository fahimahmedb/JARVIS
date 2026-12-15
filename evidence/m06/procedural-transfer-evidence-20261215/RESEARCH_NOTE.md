# M06 — Procedural transfer: external evidence crosswalk

Date: 2026-12-15  
Status: `PASS_SCOPE_LITERATURE_CROSSWALK / NO_CHANGE_REQUIRED_IN_M06_ACCEPTANCE / MEASUREMENT_CLARIFICATION_ONLY`  
Base main at branch creation: `21bea668bde75ae85fdb42f1de5b0aac32fff471`  
Owner: M06  
Execution: research/read-only only; no JARVIS test, model, runtime, Oracle, project, or service executed.

## Decision

Keep the existing M06 I7.g/I7.h acceptance criteria unchanged. When the already-admitted F29 / expertise evaluation becomes possible, report transfer separately by task family and role rather than relying on a pooled score. Treat source-context improvement, held-out task transfer, cross-role transfer, and cross-model transfer as distinct dimensions. This is a measurement clarification, not a new gate, threshold, model requirement, or permission.

## Existing JARVIS contract

The current `docs/oracle/m06/BA_L10_EXPERTISE.md` (blob `1813c4fd3fd009ad108883f30754d21f74f4b8b8`) already requires I7.g to test transfer to unseen families, context changes, contradictory evidence and restoration, measuring quality, calibration, rework and effects on prior knowledge. I7.h requires net gain at equal budget/model, including human supervision, validation, coordination and correction time, with rollback and non-regression. It also requires an independent domain reference, novelty and reproduction for expert-level claims.

No threshold or criterion is changed here. The future test must preserve the existing M02/QA holdout, custody, independent oracle and freeze requirements; this note does not alter PR90 or the M02 family allocation.

## External primary research

Belikova et al., *Managing Procedural Memory in LLM Agents: Control, Adaptation, and Evaluation* (AFTER benchmark, arXiv:2606.23127, 22 June 2026): https://arxiv.org/abs/2606.23127

The paper describes 382 workplace tasks, six professional roles and 22 procedural skills, with controlled splits for local improvement, cross-task transfer, cross-role transfer and cross-model generalization. It explicitly separates partial task progress (M1) from complete task success (M2). Its reported experiments find that narrow trace-based refinement can improve the source setting while failing to generalize; role-specific transfer can reduce performance, while diverse multi-model traces improve cross-model transfer in that benchmark.

Relevance to JARVIS:
- A gain on the source task/family is not evidence of transfer to an unseen family.
- Cross-role transfer can be adverse; preserve in-role and cross-role results separately.
- Separate partial progress from complete task success; do not hide failures in a single aggregate.
- Cross-model results are informative research, but are PARK for this JARVIS lot until a second model is separately admitted within the existing one-active-model and 0 EUR constraints.

Limit: AFTER's tasks, models, skill system and budgets differ from JARVIS. Its reported figures are not JARVIS baselines, expected gains, or evidence that F29 works.

## New corroborating counterexample — R08 D04, consumed as evidence only

R08 D04 receipt: https://github.com/fahimahmedb/JARVIS/blob/support/r08-family-calibration-20261215/evidence/r08/family-calibration-20261215/RECEIPT.md  
Receipt blob: `5d3c2f43c0affea8d8ed864df35228696359ce9d`  
Witness blob: `957c5a300b5f2639150af6a635063ca402d1e8da`  
Terminal log blob: `d335944e6ae0a83d8950ca7c7edb9a34d352c9ae`

On constructed rows with two synthetic families and a frozen threshold, pooled Brier/risk/coverage remain 0.25 / 50% / 100% while post-period family risks are 10% and 90% (80 percentage-point gap). A separate abstention fixture shows pooled counts can hide which family bears false refusals. The source primitive itself need not change; the caller can partition rows and call it per family.

This is a finite synthetic counterexample, not observed model drift, independent family provenance, or a JARVIS result. The R08 receipt explicitly remains unreviewed and does not close R08 E03/D04 claim `#7736426917`; it is not a calibration qualification.

## Minimal future measurement layout (reuse existing criteria)

For the same frozen skill candidate and admitted model:
1. Baseline B on source tasks/family.
2. B + candidate skill on the same source tasks/family.
3. B + candidate skill on held-out tasks from the same family.
4. B + candidate skill on a held-out family and, where the existing corpus supports it, a different role.
5. Restore B and verify prior-knowledge/non-regression behavior.

Keep retrieval/skill selection fixed when isolating skill-content value; evaluate retrieval separately if it changes. Hold tools, permissions, model, budgets, task exposure and external guard constant. Keep the final corpus and independent reference inaccessible to the skill author and candidate. Record per-family/per-role N, partial progress, complete success, risk, Brier, coverage, false refusals, correct abstentions, rework, human minutes, prior-skill regressions and undefined-risk states. Pooled metrics are supplementary only.

Do not run this matrix until M02/QA has frozen the actual holdout/custody/oracle and the relevant runtime/admission exists. No current F29 test or gain is claimed.

## Challenge and limits

Counterexample considered: a family label supplied by the candidate, duplicated rows, or pooled aggregation could make a per-family table look precise without independent origin. Therefore family/role labels and holdout membership must be fixed by the independent corpus owner before execution, and the final oracle must remain outside candidate access. Equal row counts are not equal token/CPU/human budgets; use the existing M01/M02 cost contract.

## Scope and next action

- `NO_CHANGE_REQUIRED` to M06 I7.g/I7.h criteria and product code.
- `PARK` any cross-model experiment, real calibration, F29 activation and N4/N5 final qualification until their existing admissions and QA conditions are met.
- R08 E03/D04 `#7736426917` remains a separate pending lot; this note does not claim its terminal or review.
- F24 real restoration remains unexecuted; no remote effect, backup, key, storage, STOP, or runtime state was touched.
- No change to main, ETAT, PR28, PR90, thresholds, permissions, costs, or services.

Reviewer: not yet performed; independent review required before any adoption.