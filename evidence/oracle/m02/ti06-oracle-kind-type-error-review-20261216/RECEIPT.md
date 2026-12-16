# M02 — TI06 nested oracle-kind type-error review

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: `FINDING_TI06_UNHASHABLE_ORACLE_KIND_ESCAPES_UNKNOWN` / `PASS_SCOPE_TI06_ORACLE_KIND_TYPE_GUARD_SCRATCH` / `PARK_SOURCE_INTEGRATION_PENDING_NESTED_TYPE_REVIEW` / `UNKNOWN_REAL_CACHE_MEMORY_QUALITY`

## Scope and exact identities

- Review branch base: `main@02c8193e69596c64cacf727afa2d8d5aa2dc4de7`; ETAT blob `019e369de27d5b934a55b28d5988cce8be19c92d`.
- Exact TI06 source fixture: branch `m02/ti06-context-cache-memory-evidence-contract-20261216`, HEAD `8974c53e76245f7ddee287c9dbf49cb68de9e79d`, `challenge.py` blob `d6d6b04428c594b593fa32596186c685f57ad604`, SHA-256 `082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4`.
- Combined shape/single-mechanism probe: branch `m02/ti06-combined-guards-challenge-20261216`, HEAD `a4aa99733ccb4a7d21ff8a140331279bd352ce53`, receipt blob `e1756c4a87920495b91be5e92b814ab4b1ac5b72`, probe blob `f9c4d34d62249ed07a2805c0c581353fb1a75482`, run log blob `aed174104e7128dc3f0f2f3e3bc2cdb93585de7b`, source snapshot blob `d6d6b04428c594b593fa32596186c685f57ad604`.
- Run-shape/single-mechanism helper v2: branch `m02/ti06-malformed-run-shape-candidate-v2-20261216`, HEAD `44ee964f297e937e8518c4e155d5e3d04725d911`, helper blob `50b7118abd7e79166bd5be1214a9332f1dddf66f`.

This review is read-only. It does not change the TI06 source branch, either candidate, `main`, `ETAT.md`, model, runtime, backend, cache, memory, Oracle, Quant or C2.

## Finding

In the exact TI06 source, `check_run()` verifies that `quality` is a dictionary and `quality.verdict` is a string, then compares `quality.oracle_kind` directly against a set:

```python
or q.get("oracle_kind") not in {"deterministic_test", "blind_human", "primary_source"}
```

There is no preceding string-type check. If `oracle_kind` is a list or dictionary, Python set membership raises `TypeError` instead of returning the structured `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` verdict.

The four replacements in the combined probe address run/pair shape and cache/memory exclusivity; neither that probe nor helper v2 adds a type guard for `oracle_kind`. The scoped 15/15 source cases, 7/7 mutations and 15/15 combined cases remain valid for their stated scope. This is an additional nested-field failure path not covered by those cases.

## Verification actually executed

Environment: CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.

A targeted scratch extraction of the source-derived `check_run()` / `check_pair()` logic, with the same four documented combined guards, was executed:

- Nominal cache pair: `PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM`.
- `oracle_kind=[]`: `TypeError: unhashable type: 'list'`.
- `oracle_kind={}`: `TypeError: unhashable type: 'dict'`.
- `oracle_kind=None`: structured `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`.

A minimal scratch correction added a type check before set membership. Its targeted cases returned:

- List, dictionary, None, missing field and unregistered string: `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`.
- Allowed `deterministic_test`, `blind_human`, `primary_source`: nominal PASS preserved.
- Nominal cache pair: PASS preserved.

Result: **2/2 original malformed-type exceptions reproduced; 9/9 corrected-guard expectations passed**. The first result-aggregation attempt had a test-label typo and raised `KeyError`; no PASS was claimed from that attempt. The corrected rerun returned `all_expected=True`.

The scratch reproduction was source-derived from the exact pinned functions; it was not a byte-identical execution of the published combined probe or a live backend/runtime test. The prior combined probe's 15/15, 7/7 and 15/15 results were re-read, not rerun.

## Minimal correction

Before set membership, require:

```python
not isinstance(q.get("oracle_kind"), str)
```

and return `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` when the field is missing or not a string. Keep the existing allowlist check after that guard. This correction was tested only in scratch; it was **not** applied to source or candidate branches.

## Decision and limits

- `FINDING_TI06_UNHASHABLE_ORACLE_KIND_ESCAPES_UNKNOWN`.
- `PASS_SCOPE_TI06_ORACLE_KIND_TYPE_GUARD_SCRATCH`.
- Keep source integration/adoption PARKED until the nested type boundary is corrected and the full contract suite is rerun.
- No real cache/memory backend, served context, quality oracle, performance, model, Hermes, Qwen, endpoint, network, Oracle, Quant, final/holdout corpus or human reference was accessed or executed.
- C2 remains **STOP / NON_EXECUTED**. No permission, service, threshold, cost or activation changed. No source/candidate patch, merge or PR was made.

No model level or performance claim is made.
