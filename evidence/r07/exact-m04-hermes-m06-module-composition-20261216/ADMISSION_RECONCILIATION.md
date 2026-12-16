# Admission reconciliation — M06 unique registry scope gate

Date: 2026-12-16

**Current disposition:** `OBSERVED_ONLY_NOT_ADMITTED` / `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` / `PARK_NATIVE_BINDER_EXECUTION`.

## Supersession

The original `RECEIPT.md` and `terminal.log` accurately record that the exact relevant M04, Hermes and M06 modules composed under a synthetic caller-supplied scope. The original tool output `PASS_SCOPE_EXACT_M04_HERMES_M06_MODULES` remains a factual observation, but it is **not an admissible qualification under the later M06 gate**. Do not count it as a native binder PASS.

## New canonical blocker

Current main: `f9f1b0ac3b14474915c5c4e118fb3c31600e6024`.

M06 decision commit: `295c7fdeb27115f677236290044d326201dc8fb4`, 2026-12-16T02:24:20Z. Receipt blob: `58eb4ebacbd17b7f529c5c7ebd616925b186696c`.

The M06 review establishes:

1. The M04 candidate does not receive, create or own a unique Hermes registry scope.
2. The binder receives `scope` from its caller and enters `native.session_tool_scope(scope)`.
3. The M06 CAS candidate protects a captured entry against some later replacements; it does not provide atomic `register-if-absent` or prove exclusivity before the first capture.
4. The M04 candidate does not itself call the binder or guarantee scope exclusivity for the binder's lifetime.

The earlier exact-module witness passed a synthetic scope string directly to the binder. It did not prove scope ownership, exclusivity, or same-scope re-registration safety. Its worker-context and project-mismatch controls remain observations only.

A separate M06 review remains in force: `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED`; actual M03 `Store.status/_snapshot` and `Supervisor.admit_next` outputs do not expose trusted `m03_scope`.

## Required handling

- Reclassify the earlier `PASS_SCOPE` as `OBSERVED_ONLY_NOT_ADMITTED`.
- Do not rerun, extend, or promote native binder execution.
- Wait for M04 to supply a unique, controller-owned scope whose exclusivity is guaranteed for the full context lifetime.
- M06 must explicitly admit the next synthetic DEV test after that contract exists.
- Do not derive trusted scope from a grant, model output or mobile caller.

The related R07 `find_many` observation is preserved separately at `support/r07-m04-hermes-m06-find-many-semantics-20261216@219233dc6eb768fa6814a71ab8af77c250a37c5e`; its native-binder execution is likewise marked `NOT_ADMITTED`.

## Branch integrity and handoff

This evidence branch was based on `main@eff2cf4c40ff88b32f75545bfcef0627fe662935`. Current main is 29 commits ahead; the observed changes are ETAT and M01/M06 evidence receipts only, with no tested product source change. No rebase or merge is warranted for this evidence-only branch.

No product source, owner branch, main, ETAT, PR, skill, permission, STOP, service or activation was changed. C2 remains STOP. No independent reviewer is claimed.

The previous R07 chat's activity remains `UNKNOWN`; separate remote activity in another scratch directory was observed at 03:23 CET. No exclusive takeover is asserted.
