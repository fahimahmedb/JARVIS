# Current HEAD reconciliation — R07 exact M04/Hermes/M06 observation

Date: 2026-12-16

- Current canonical main: `b84c863f432f7da73a81a3095f6ae2bc57520384`.
- Current `ETAT.md` blob: `cecc214312064bcb08e10562d7db8d4394f7d4ae`.
- Relative to this evidence branch's original base `eff2cf4c40ff88b32f75545bfcef0627fe662935`, main is 31 commits ahead. The changed paths are ETAT and M01/M06 evidence receipts only; no tested product source changed. No rebase or merge is warranted for this evidence-only branch.
- Current ETAT lines 577–580 explicitly preserve `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` and `PARK_NATIVE_BINDER_EXECUTION`; lines 492–498 preserve `BLOCK_M03_SCOPE_INTERFACE_NOT_EXPORTED`.
- The earlier `PASS_SCOPE` remains a factual description of a synthetic run only. The admission reconciliation in `ADMISSION_RECONCILIATION.md` supersedes any qualification or promotion interpretation.
- No test was re-executed for this reconciliation. No product code, owner branch, main, ETAT, permission, STOP, service or activation was changed.

Next admissible gate remains external to R07: M04 must provide a unique controller-owned registry scope with lifecycle exclusivity; M06 must explicitly admit the synthetic DEV binder test after that contract exists. Do not replay the native binder test before both conditions are met.
