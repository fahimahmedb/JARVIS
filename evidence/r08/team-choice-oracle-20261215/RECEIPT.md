# R08 G01 — Collective-team dominance oracle

**Verdict:** `PASS_SCOPE_G01_COLLECTIVE_DOMINANCE_ORACLE / NO_CHANGE_REQUIRED_IN_CHOOSE_PREDICATE / PARK_RESOURCE_AND_PRODUCT_QUALIFICATION`.

## Canon and source

- Main base observed before branch creation: `21bea668bde75ae85fdb42f1de5b0aac32fff471` (2026-12-15 14:23:30Z).
- Support branch: `support/r08-team-choice-oracle-20261215`, created from that exact main SHA. Evidence-only; no main, ETAT, Astra consumer or M03 branch mutation.
- Astra III source snapshot: `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Exact source: `research/astra-intelligence/phase3/astra3/team.py`, Git blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e`; `Evidence`, `_known`, and `choose` lines 10–105.
- Extracted fragment SHA-256 `c6ef441f36b0e589d9c36a00ae862d1d85970fac0f2f879f3dc432fe532c5648`; Git blob `e7bbdeb9a1a236c3cfe5f836f2ac756d1c638e23`.
- Existing `tests/test_team.py` blob `3985968787f4a633731955d0d07a0ab57d3c2005` contains four focused `choose` tests plus G02 corroboration cases. The exhaustive `cost_team.py` grid covers G02 corroboration, not the G01 team-choice dominance predicate.

## Question

Does the exact `choose` predicate suggest a multi-producer team only when its per-output quality vector strictly dominates **each** eligible complete solo producer, without arbitrarily choosing among multiple strong teams?

The source computes the coordinatewise upper envelope of all complete solo options, then requires a team plan to meet or exceed every coordinate and not equal any solo vector. The independent oracle checks each solo vector separately: no loss on any component and at least one strict improvement against that solo.

## Execution and result

Command: `python3 -I -B witness.py`.

Environment: CPython 3.13.5, isolated local Linux container, standard library only. The runner loads the exact extracted source fragment after checking its SHA-256. It compiles the source `_known` and `choose` functions with explicit test doubles for `assign` and `effort`.

- Exhaustive domain: two producers, two tasks, each producer's quality floor on each task in `{0,1,2}`: **81** combinations.
- Independent oracle agreement: **81/81**, zero divergence.
- Outcomes: 18 `CONSIDER_TEAM`, 63 `KEEP_SOLO`, 0 `PREFERENCE_REQUIRED` in the two-producer grid.
- Four-producer guard: four distinct strong team plans produce `PREFERENCE_REQUIRED`, never an arbitrary selection.
- Eight guards: independent reviewer required; overlapping producer origins return `RECONCILE_ORIGINS`; no complete solo returns `NO_SOLO_COMPARISON`; missing/adverse holdout stays `KEEP_SOLO`; STOP and stale state propagate.
- Every tested result preserves `execution_authorized=False`; promotion is false.
- Rerun is byte-exact against the stored terminal log.

## Decision and limits

No defect found in the **dominance predicate** over this finite domain; no source patch justified. Preserve the current conservative comparison. If several team plans dominate all solos, require a preference rather than selecting arbitrarily.

This is not a full G01 qualification:
- `assign` is a test double that enumerates Cartesian bid combinations and assigns a fixed cost; it does not exercise real capacity, dependency, handoff, envelope, reserve or reviewer-cost logic.
- `effort` is a test double that can return `CONSIDER` or `BLOCK`; it does not exercise the real held-out evidence/statistical gate.
- No real producer, reviewer, human work, mission, independent outcome, productivity gain or resource budget was measured.
- The evidence is synthetic and cannot establish that teams outperform solo producers in operation.
- No code patch, integration, dispatch, activation or promotion. S03 remains with M03; any adoption requires distinct review and the real resource/evidence implementations.

## Separation and review

This lot is separate from R08 G02 corroboration and the D04 family-calibration witness; it does not touch the pending R08 E03/D04 sequential-holdout claim `#7736426917`, M02's F7 transfer/restoration design, or the M03 S03 consumer.

No distinct reviewer has reviewed this candidate. R08 does not self-qualify it. No model, Oracle, Quant service, project runtime, credential, permission, cost, main, ETAT or consumer branch was changed. No STOP, blocked or masked operation replayed.


## Publication verification (2026-12-15 14:24Z)

- Current main still `21bea668bde75ae85fdb42f1de5b0aac32fff471`.
- Branch HEAD at verification: `b49f06098a33d6b98763b0e94b5620faec98e0f3`; compare main...branch = 4 ahead / 0 behind. The only four paths in the branch delta are the evidence files in this directory.
- Published fragment blob: `e7bbdeb9a1a236c3cfe5f836f2ac756d1c638e23`; witness blob: `15f81c86117fc536c2de847da0342eed13047612`; terminal log blob: `080b9a4beba5274aa7faa59f03b2fbf8bcced1cc`; receipt blob before this addendum: `18edea085be14b59def465f6403fb5b6b3faea6a`.
- Latest issue #21 comment observed at reconciliation: #7738071984 (14:20:42Z). No later G01 claim was present. Latest R08 claim remains E03/D04 #7736426917; no terminal observed. Physical activity of the inaccessible prior chat remains UNKNOWN.
- No rebase, merge, PR, main or ETAT mutation. The branch is evidence-only and not an integration candidate.
