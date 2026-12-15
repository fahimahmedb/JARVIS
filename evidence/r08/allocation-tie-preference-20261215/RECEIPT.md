# R08 — Allocation terminal tie preference

Date: 2026-12-15
Disposition: `PASS_SCOPE_ALLOCATION_TIE_LABEL_DEPENDENCE` / `MINIMAL_FIX_CANDIDATE` / `PARK_ADOPTION_PENDING_M02_M03_REVIEW`.

## Scope and separation

Independent DEV-only challenge of the terminal-action selector in Astra III `astra3/allocation.py` (A01/A02/C07/G/H). It does not touch the active R08 E03/D04 sequential-holdout claim #7736426917 (`learning.py`), R08 G01 `team.choose` / Transverse equal-score challenge #7738789153, M03 S08 caller boundary, or any active M02/M03 lot.

Branch base: main `e54cdac764c8e4beafd311bc416219ef026c3173`.
Astra III source snapshot: `research/astra-intelligence-phase3` @ `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

## Exact source pins

- `astra3/allocation.py`: `5795b50a376c60c7147ca0478fb3d7b0c7f659f7`
- `prototypes/information.py`: `1427f314f6e9a252d89c5e34ab61c243d893ce49`
- `astra2/strategy.py`: `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`
- `astra2/reasoning.py`: `01077c32daca298831cd6ad26a8d795e6fe630c6`
- `prototypes/feedback.py`: `82e64aafaf7aa9032e69e126cecb8c3743c8e442`
- Existing `tests/test_allocation.py`: `50952da5eab9b9df7661f2a16df5c328e89a5952`

The existing equal-floor test only checks that a dominated route is removed; it does not exercise two incomparable maximin-optimal actions where minimax-regret has a unique common option.

## Counterexample

Three synthetic worlds; all terminal actions have zero resource cap and all resource budgets are available:

| Action | w1 | w2 | w3 |
|---|---:|---:|---:|
| A (riskier) | 1 | 10 | 7 |
| B (balanced) | 1 | 8 | 10 |

Independent finite-scenario oracle:
- maximin set = `[A, B]`, both with floor 1;
- minimax-regret set = `[B]`, regret A=3 and B=2;
- unique common option = `B`.

Observed exact allocator output:
`status=DEV_ADVICE, action=finish, choice=A, guarantee=1, execution_authorized=false`.

The allocator constructs the maximin set, then selects `undominated[0]`; the list is name-sorted. It ignores the unique intersection with minimax-regret. Renaming the same two utility profiles to `Z=riskier, A=balanced` still selects label `A`, thereby changing the selected underlying policy solely by renaming.

This is a deterministic label-dependence counterexample, not an execution or runtime failure.

## Self-challenge and corrected minimal candidate

The first candidate idea was to select the unique intersection of maximin and minimax-regret. That version was rejected during challenge: it would silently add minimax-regret as a secondary decision criterion even though the caller explicitly supplies `objective="maximin"`.

Corrected candidate:
- preserve maximin as the only declared objective;
- if exactly one non-dominated maximin option remains, select it;
- if multiple maximin options remain, return `action=preference` with both maximin and minimax-regret sets for inspection; do not choose by label or silently add a secondary preference.

Local candidate results after correction:
- the counterexample surfaces `action=preference`, maximin=[A,B], minimax-regret=[B];
- after renaming, it still surfaces `action=preference`, maximin=[A,Z], minimax-regret=[A];
- a second multi-tie case also surfaces preference;
- a unique maximin case still selects its sole option B;
- a nested two-branch probe case surfaces the child-level A/B tie as preference while retaining the other branch's unique C action (probe guarantee 4);
- `running=False` still returns STOP;
- every output retains `execution_authorized=False`.

No production source, Astra III branch, main, ETAT, PR, caller, model, runtime, Oracle, Quant, project, permission, cost or activation was changed. No STOP, blocked or masked operation was replayed.

## Executed evidence and reproduction

Actual local execution in the isolated Python 3.13.5 analysis kernel:
- allocator source reconstructed byte-for-byte; Git blob SHA-1 recomputed as `5795b50a376c60c7147ca0478fb3d7b0c7f659f7`;
- original counterexample and label-renaming counterexample executed;
- independent maximin/minimax-regret oracle executed;
- in-memory minimal correction executed against the same fixture;
- ambiguity and STOP guards checked;
- nested probe branch propagation executed: original child selected A lexically, corrected child returned preference for A/B, and the other child retained unique C.

`witness.py` is published as the clean-clone reproducer. It loads the five exact source blobs above with `git show`, verifies each Git blob SHA-1 before execution, and applies the proposed correction only in memory. The published script itself has not yet been executed from a local repository checkout in this session; do not treat that as a second run.

## Decision and next consumer

`PASS_SCOPE_ALLOCATION_TIE_LABEL_DEPENDENCE`: the current DEV selector can choose a maximin action that is not the unique common maximin/minimax-regret option, and its result is sensitive to arbitrary labels.

The minimal correction is a candidate only. M02/M03 must review the tie contract and any consumer expectations; R08 does not self-approve or integrate this change. Adoption remains PARK. No change to Astra III, main or ETAT is proposed by this receipt.


## Post-publication reconciliation

After the evidence branch was created, canonical main advanced from the recorded base `e54cdac764c8e4beafd311bc416219ef026c3173` to `18377efba072ab86415e91659278559b4da1b136` through two documentation commits: M01 read-only Quant recheck and M04 executable-path guard candidate. The support branch intentionally retains its original base; its only additions are the two evidence files in this directory. No rebase, merge, main write or ETAT write was attempted. It remains an isolated evidence supplement.


## Isolation checkpoint after delivery

The subsequent R08 claim #7739110020 targets Astra II `science.discriminate` and explicitly separates itself from E03/D04, G01 and this A01/A02 allocation lot. It is left to its author; no file, source path or effect from that claim was consumed or modified here. The physical activity of the inaccessible prior chat remains UNKNOWN. This evidence branch remains a standalone supplement awaiting M02/M03 review.
