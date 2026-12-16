# R08 E03/D04 — fixed-holdout peeking experiment

**Verdict:** `PASS_SCOPE_E03_FIXED_HOLDOUT_PEEKING` / `NO_CHANGE_REQUIRED_IN_LEARNING_VALIDATE_SINGLE_LOOK` / `PARK_SEQUENTIAL_PEEKING`.

## Claim and frozen question

This terminal closes R08 claim [#7736426917](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7736426917). M06's intake checklist [#7738693665](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7738693665) explicitly awaited the producer terminal and did not rerun the experiment. The separate M06 D04 family-calibration review [#7751960610](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7751960610) does not close this E03/D04 claim.

Frozen preregistration: compare one exact lower-tail binomial inspection at n=256 with four inspections of the same holdout prefixes at n=64, 128, 192, 256 under H0 p(error)=5%; execute the actual `learning.validate`; compute the sequential crossing probability with an independent exact integer DP, not Monte Carlo. Include `independent=False`, `frozen=False`, an early signal later invalidated, and a final critical case. No thresholds changed and no sequential mechanism proposed.

## Source and execution

- Astra snapshot: `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `phase3/astra3/learning.py` blob `01d6f0934e1c2d515c58b54c8775603e1eee2336`; its Git blob SHA-1 was recomputed from the materialized source and matched exactly.
- `phase2/astra2/evidence.py` blob `137383196ff4c4dc61f27bf937859edf06decdf5`; `Episode`, `derive`, and `transfer` source slices used.
- `phase2/astra2/strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`; `require`, `natural`, and `label` source helpers used.
- `phase3/tests/test_learning.py` blob `827c428ea9885c7d107eb1bbe186a7202a163d05`; its minimal `train_set` pattern reused.
- `phase3/LEARNING.md` blob `b5f3148e1ada840e91f304f68c9958d967e27c85`.

The exact pinned `astra3.learning` module was imported in an isolated temporary package under CPython 3.13.5. The exact `Episode`/`derive`/`transfer` functions and strategy helpers were supplied from their pinned source. Only unused import dependencies `portfolio` and `seal` were fail-closed stubs; neither was called. This is a source-isolated module execution, not a full Astra package integration.

Command executed: `/opt/pyvenv/bin/python -I -B -S /mnt/data/r08_fixed_holdout_peeking_selfcontained.py`.
Exit: `0`; stderr empty. Repository `witness.py` is byte-identical to the executed self-contained wrapper (SHA-256 `c7a07fae7b1bbfa3a98656121b2a8de0ce2a393c98f9a7adb863326e3d536edf`). Its embedded payload SHA-256 is `8298c8695822fb660db2ad92811b917eb0ddac25a38fc6d796ee85affc40fcba`; the runner verifies that payload hash and requires no sidecar file.

## Results

The four look boundaries, independently derived by exact DP, were 0, 2, 4, and 6 errors respectively.

| Look | n | Errors in deterministic witness | `learning.validate` p | Verdict |
|---:|---:|---:|---:|---|
| 1 | 64 | 0 | 0.0375241392 | `BELOW_5PCT_ON_ASSUMPTIONS` |
| 2 | 128 | 7 | 0.6896151274 | `NOT_ESTABLISHED` |
| 3 | 192 | 7 | 0.2516938495 | `NOT_ESTABLISHED` |
| 4 | 256 | 7 | 0.0554442738 | `NOT_ESTABLISHED` |

The exact DP gives:
- One fixed inspection at n=256: actual type-I crossing probability `0.0262507940` (exact fraction retained in `terminal.log`).
- Four inspections of the same nested holdout at 64/128/192/256: probability of at least one crossing `0.0878148523` (exact fraction retained in `terminal.log`).
- Inflation ratio: `3.34522651999`; the four-look procedure exceeds the nominal 5% bound.

Controls passed:
- `independent=False` -> `DESCRIPTIVE`, no p-value.
- `frozen=False` -> `DESCRIPTIVE`, no p-value.
- One critical final episode -> `VETO`, no p-value.

## Decision and limits

`learning.validate`'s exact lower-tail calculation is correct for its stated contract: one independent, frozen holdout, inspected once. Repeated prefix inspection can inflate the family-wise false-positive probability above 5%; the deterministic witness also shows an early favourable result invalidated by the final sample.

**No source patch is justified for the fixed single-look contract.** Sequential peeking is `PARK`; no alpha-spending procedure, new registry, memory, or state store is introduced. The function is stateless and cannot itself prove that a caller has not reused a holdout; the single-inspection restriction remains a caller/protocol obligation. No admitted runtime consumer or caller-level enforcement was qualified here.

Synthetic Bernoulli data only; the DP assumes independent errors with p=0.05. This is not an empirical error-rate estimate, model evaluation, transfer claim, or production qualification. No model, Oracle, Quant, runtime, real project, credential, permission, spend, activation, merge, main, or ETAT was changed. No STOP, blocked, or masked operation was replayed.

Base for this evidence-only branch: main HEAD `a5126b37317daaf066ae5dfb632be0deaf2ae891` at publication time; current ETAT blob `1b52831ce67c2ef1f8e017af199a65b00282eb7f`. No product source change; reviewer/consumer acceptance remains distinct and pending.
