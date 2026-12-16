# M03 T9 — PR99 ESCALATE / lower-tier continuation challenge

Date: 16 December 2026  
Verdict: `PASS_SCOPE_PR99_ESCALATE_CANNOT_SELECT_LOWER_TIER_B` / `FINDING_ESCALATE_CATALOG_IS_TOP_TIER_ONLY` / `PARK_T9_CONTROLLER_PATCH_PENDING_SEMANTIC_RECONCILIATION`.

## Purpose

Challenge whether PR99's new `ESCALATE` proposal can satisfy the M03 T9 requirement: when A requires preference clarification, an independent admissible lower-priority B must still be considered. This is a new cross-branch source challenge; the existing T9 7/7 witness was not rerun.

## Exact source pins

PR99 HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`, OPEN/DRAFT, not merged, no reviewers requested; GitHub mergeability currently UNKNOWN. At main `aabd0535aaa5f845c9394aa13d8b960a3ee2d485`, PR99 compares 5 commits ahead / 147 behind and changes ten paths, including:
- `jarvis/supervisor.py` PR99 blob `6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de`; current main blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
- `jarvis/model.py` PR99 blob `2e63ce8b891702331a06efe917f0c867a26dc73c`; current main blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.
- `jarvis/core.py` PR99 blob `287a1b9677028362e1f81f05ed6c474952ae3080`; current main blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.

The exact PR99 supervisor expressions are:
```python
candidates.sort(key=lambda x: (x[0], x[1]))
tier = [c for c in candidates if c[0] == candidates[0][0]][:20]
catalog = [{"task_id": c[1], "label": c[4].spec["label"]} for c in tier]
```
PR99's `validate_proposal` constructs `allowed` from `candidates_checked(candidates)` and refuses `ESCALATE.alternative_task_id` unless it belongs to that catalog. `admit_next` then resolves the selected ID only within `tier`.

## Executed source-slice challenge

Script: [pr99_escalate_reconciliation.py](pr99_escalate_reconciliation.py), SHA-256 `4b38eac32c4bc29b1df9cc1ad4ff9fada54c33728cf4a56a6e6ad7aeec046bc2`.  
Terminal: [pr99_escalate_reconciliation.terminal.log](pr99_escalate_reconciliation.terminal.log), SHA-256 `34206aca32e552349d7012762444f48a68dcc06a734f8a357bcb3c27ec60e263`.  
Runtime: CPython 3.13.5; six assertions executed.

- A priority 10 / B priority 1, same `last_served`: exact top-tier expression exposes A only; `ESCALATE(B)` is refused as `PROPOSAL_OUTSIDE_CATALOG`.
- A priority 10 / B priority 10: both are in the tier; the same validator accepts `ESCALATE(B)` and the selected lookup resolves B.
- Result: `ASSERTIONS 6/6 PASS`, `PASS_SCOPE_PR99_ESCALATE_CANNOT_SELECT_LOWER_TIER_B`, `PASS_SCOPE_TIER_FILTER_IS_CAUSAL`.

The script includes the exact bounded slices of `candidates_checked`, `validate_proposal`, `validate_escalation`, and the PR99 tier/catalog expressions. No full `Supervisor.admit_next`, Store, model transport, package suite, runtime, or real effect was executed.

## Decision and limits

PR99's `ESCALATE` can select an alternative only inside the highest-ranked tier already exposed to the model. It does **not** solve T9 continuation to an admissible lower-tier B when A is ambiguous. Equal-tier success is a control proving the failure is caused by tier filtering, not by a generic ESCALATE rejection.

Keep T9's existing `PARK_CONTROLLER_PATCH`. Do not reinterpret global PARK/STOP, widen authority, add a queue/controller/retry loop, or modify PR99. Next step only after PR99 semantic reconciliation and distinct BA/QA review: decide the bounded catalog/continuation rule, then a minimal candidate and full-package tests with independent oracle. Full T9 qualification remains UNKNOWN.

No product source, PR99, main, ETAT, permission, quota, STOP, runtime, Oracle, Quant, project, cost, or activation changed by this challenge.


## Publication readback correction (16 December 2026)

The first witness-file publication commit `852ce747a0937f0e3cb790c9276bb80333456e7f` contained an over-escaped regex anchor (`\\Z`) and was not treated as executable evidence. Immediate readback caught the discrepancy before finalization. The stored script was corrected in commit `90e04e94659ace9e06431d89060ab986a458f709`; current script blob is `8ad8e91912eb05670e898dfa47f9d28cf6998234`, 5,937 characters, with the intended single-anchor line `ID = re.compile(r"[0-9a-f]{64}\Z")`.

The corrected script was re-executed in CPython 3.13.5: 6/6 assertions PASS. Its terminal output is byte-identical to the already published terminal log (SHA-256 `34206aca32e552349d7012762444f48a68dcc06a734f8a357bcb3c27ec60e263`); the script SHA-256 is `4b38eac32c4bc29b1df9cc1ad4ff9fada54c33728cf4a56a6e6ad7aeec046bc2`. The original erroneous file was superseded, not executed or relied upon. This correction changes evidence only, not product code or PR99.
