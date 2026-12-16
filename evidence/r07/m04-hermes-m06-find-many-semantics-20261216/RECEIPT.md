# R07 — M04/Hermes/M06 find_many semantics (historical observation; NOT ADMITTED)

**Observed result:** `PASS_SCOPE_EXACT_M04_HERMES_M06_FIND_MANY_SEMANTICS`  
**Current disposition:** `OBSERVED_ONLY_NOT_ADMITTED` / `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` / `PARK_NATIVE_BINDER_EXECUTION`

## Purpose

This witness was prepared as a distinct counterexample for the M06 F29 `find_many` review. It checks the exact M04 document reader/result modules and exact M06 verifier against multiple occurrences on the same line, multiple matching lines, and the last-three-lines selection rule.

## Primary execution

- Run: 2026-12-16 03:23:24 CET (02:23:24 UTC), PID 88566, 335 ms.
- Runtime: CPython 3.13.7, macOS/Darwin, UID 501.
- Command: `python3 -I -B -S integrated_exact_m04_m06_find_many.py`.
- Process tool reported `process_exit`; numeric exit code was not exposed.
- Exact script, output transcript and source pins are preserved alongside this receipt.

## Observed behavior

The witness used a synthetic document with five matching `alpha` lines and two `beta` lines. Each `beta` line contains two textual occurrences.

| Query | Matching lines | Shown | Omitted | Returned lines |
|---|---:|---:|---:|---|
| `alpha` | 5 | 3 | 2 | 4, 5, 7 |
| `beta` | 2 | 2 | 0 | 6, 7 |

The two returned `beta` match records contain four textual occurrences in their excerpts. Thus `omitted=0` means no matching **lines** were omitted; it does not mean all occurrences were separately enumerated. The exact M06 verifier accepted the matching M04 projection and kept the quote bound to `alpha`.

This is a factual observation about the tested source versions. It does not establish an admitted native binder integration.

## Admission reconciliation — later M06 gate supersedes the test

The primary run preceded the current M06 unique-scope review by 56 seconds:

- Test: 02:23:24 UTC.
- M06 decision commit: `295c7fdeb27115f677236290044d326201dc8fb4`, 02:24:20 UTC.
- M06 receipt: `evidence/m06/f29-unique-registry-scope-consumer-review-20261216/RECEIPT.md`, blob `58eb4ebacbd17b7f529c5c7ebd616925b186696c`.

That review sets `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` and `PARK_NATIVE_BINDER_EXECUTION`:

1. The M04 candidate does not receive, create or own a unique Hermes registry scope.
2. The binder receives `scope` from its caller and enters `native.session_tool_scope(scope)`.
3. The M06 CAS candidate protects a captured entry against some later replacements; it does not provide an atomic register-if-absent operation or prove exclusivity before the first capture.
4. The M04 candidate does not itself call the binder or guarantee scope exclusivity for the binder's lifetime.

This witness invoked the native binder with a caller-supplied synthetic scope. It did not prove scope ownership, exclusivity, or same-scope re-registration safety. Under the later M06 gate, the execution is **not admitted and must not be counted as a PASS**. Do not rerun or extend it until M04 provides the unique-scope contract and M06 admits the DEV test.

A separate M06 review also establishes `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED`: real M03 status outputs do not export trusted `m03_scope`. That blocker remains independent.

## Concurrency and handoff

The remote Mac history also records a separate R07 process using `/tmp/jarvis-r07-hermes-exact-callback-20261216` at 03:23:23 and 03:23:42 CET. This branch used a separate scratch directory and did not modify that work. The old chat's activity remains `UNKNOWN`; no exclusive takeover is claimed.

## Limits

- Synthetic GET/JSON transport only; no network, credential or real project.
- Synthetic M03 tuple and caller-supplied registry scope; no trusted M03 origin.
- No proof of unique registry scope ownership or exclusivity.
- No production, Oracle, Quant, model, M05 UI, iPhone, installation, deployment or activation.
- No product source, owner branch, main, ETAT, skill, permission or STOP changed.
- No independent reviewer is claimed.

## Decision

`OBSERVED_ONLY_NOT_ADMITTED`. The `find_many` line/occurrence semantics are documented, but the native binder execution is parked by the later M06 scope gate. Keep C2 STOP and all M03/M04/M06 admission boundaries unchanged.
