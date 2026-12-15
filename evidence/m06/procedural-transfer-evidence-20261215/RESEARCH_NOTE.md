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


## Precision from AFTER and transfer limits

The paper's reported cross-role result is specific, not universal: for its PDF skill, in-role evolution yields +11.7 points for Project Management and +6.2 for Data Science, while applying the evolved skill across PM/DS roles produces losses of 4.8–7.5 points. This is a concrete example of role-specialization, not an estimate for JARVIS or every skill. The paper also distinguishes M1 (partial test progress) from M2 (all tests passed), and its benchmark fixes task-skill annotations so skill-content quality is not confounded with retrieval. The public benchmark keeps verifiers, reference solutions, generators and provenance on the oracle side. Its own limitations are material: technology-sector procedural workflows, automated pytest functional checks, and no direct measure of readability, untested edge cases or user preference. Sources: https://arxiv.org/abs/2606.23127 (sections 2.1–2.3, 4.4, Limitations); https://github.com/DavydenkoGr/AFTER.

## R08 G01 — distinguish individual expertise from collective choice (evidence-only)

R08 G01 terminal: https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7738263912. Exact support branch `support/r08-team-choice-oracle-20261215`, latest HEAD `c963e2d7670f7649b71f230265d5e7706dafc6c3`, base main `21bea668bde75ae85fdb42f1de5b0aac32fff471`; compare is 5 ahead / 0 behind and contains only four evidence paths. Latest receipt blob `92701d8556e0b156a737cd5e82a838a72bb0b704`; witness blob `15f81c86117fc536c2de847da0342eed13047612`; fragment blob `e7bbdeb9a1a236c3cfe5f836f2ac756d1c638e23`; terminal blob `080b9a4beba5274aa7faa59f03b2fbf8bcced1cc`. The fragment was fetched against Astra III source snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4`, source blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e`; a direct byte comparison confirmed it is exactly source lines 10–105.

The already-executed witness reports 81/81 agreement with an independent per-solo strict coordinatewise-dominance oracle (18 `CONSIDER_TEAM`, 63 `KEEP_SOLO`), plus a four-producer case that returns `PREFERENCE_REQUIRED` rather than choosing arbitrarily. It keeps `execution_authorized=false` and promotion false. The source's `assign` and `effort` are replaced by explicit test doubles; no real resource accounting, held-out statistical gate, human coordination, mission outcome or productivity gain is measured. No distinct reviewer exists; S03 adoption remains with M03.

M06 implication (inference from existing I7.e/I7.h, not a new gate): a collective team's output must not be attributed as an individual's acquired expertise or F29 skill gain. If a future admissible multi-producer mission is evaluated, report individual solo skill competence separately from team-policy value; compare the policy on held-out parent missions against the strongest eligible complete solo baseline, and include real assignment, handoff, reviewer, resource and human coordination costs. This reuses the existing I7.h cost requirement and G01's separation of selection cases from held-out policy evidence. It does not authorize or recommend team dispatch, does not qualify S03, and does not change M06 acceptance criteria.

Decision: `NO_CHANGE_REQUIRED` to M06 product, criteria and F29 status. Consume G01 only as a boundary/counterexample for evidence attribution. G01's finite synthetic result is not a JARVIS productivity result, individual competence proof, or independent review.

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


## Pending R08 E03/D04 — M06 consumer intake, not duplicate execution

Producer claim: https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7736426917. It pins Astra III `learning.py` blob `01d6f0934e1c2d515c58b54c8775603e1eee2336`, `evidence.py` blob `137383196ff4c4dc61f27bf937859edf06decdf5`, and `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` at source commit `44661d5efa3892cd41492a4eeab87c9da9242ea4`. Its pre-registered comparison is a fixed one-sided exact binomial test at n=256 and alpha<5% versus four interim looks at n=64, 128, 192, 256 under H0 p=5%, with an independent integer-DP trajectory oracle and the exact `learning.validate` implementation on a minimal synthetic train set and prefixes of the same holdout.

At this reconciliation, the issue timeline contains the claim but no later E03/D04 terminal. The result remains `UNKNOWN_PENDING_PRODUCER_TERMINAL`; this does not establish whether the producer's local scratch is active or complete. M06 does not rerun `learning.validate`, implement the DP oracle, inspect hidden holdout rows, or alter the producer's protocol. That would duplicate the producer's assigned experiment and risk contaminating the holdout.

M06's later consumer-only check, after a terminal and independent review exist, is limited to:
1. Confirm exact source pins, extracted implementation, test command/environment, exit status, stored log and byte-exact rerun evidence.
2. Confirm the DP oracle is independent of the production p-value path and covers the declared trajectory domain, including the final-look boundary and early signals that later reverse.
3. Confirm the fixed-holdout/single-look condition is distinguished from repeated interim inspection of the same observations; no threshold or stopping rule was selected after seeing outcomes.
4. Restrict any conclusion to the tested policy, parent-mission unit, H0 and alpha; do not generalize to all sequential procedures or to a different holdout.
5. Keep M06 F29/N4/N5 blocked until M02/QA separately freezes family distinctness, final custody, reference, power/effect-size plan and K0 restoration. A valid statistical primitive alone does not establish an independent corpus or an admitted evaluation.

This is a consumer-intake checklist derived from the producer's declared protocol and existing M06 I7.c/I7.d rules, not a new statistical test or acceptance gate. No M06 test was executed and no claim is closed.
## Scope and next action

- `NO_CHANGE_REQUIRED` to M06 I7.g/I7.h criteria and product code.
- `PARK` any cross-model experiment, real calibration, F29 activation and N4/N5 final qualification until their existing admissions and QA conditions are met.
- R08 E03/D04 `#7736426917` remains a separate pending lot; this note does not claim its terminal or review.
- F24 real restoration remains unexecuted; no remote effect, backup, key, storage, STOP, or runtime state was touched.
- No change to main, ETAT, PR28, PR90, thresholds, permissions, costs, or services.

Reviewer: not yet performed; independent review required before any adoption.