# M02 — independent TI06 combined-guard review: oracle_kind TypeError remains

Date: 2026-12-16  
Role: M02 — Intelligence, separate-session source review  
Status: `FINDING_TI06_COMBINED_GUARD_OMITS_ORACLE_KIND_TYPE_GUARD` / `PASS_SCOPE_MINIMAL_ORACLE_KIND_GUARD_SCRATCH` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`

## Exact identities

- Review branch base: `main@22ed1108a04bf80a55bad7a49c53e1d81c4f40a1`; ETAT blob `f539efdde7fb0f2830c7418d7920b199f2a80343`.
- Combined candidate: `m02/ti06-combined-guards-challenge-20261216`, HEAD `a4aa99733ccb4a7d21ff8a140331279bd352ce53`.
- Candidate receipt blob: `e1756c4a87920495b91be5e92b814ab4b1ac5b72`.
- Candidate probe blob: `f9c4d34d62249ed07a2805c0c581353fb1a75482`.
- Exact source snapshot blob: `d6d6b04428c594b593fa32596186c685f57ad604`, SHA-256 `082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4`.
- Independent counterexample script blob: `44fc4243669abb4da25c74f763fd8458701a6a99`.
- Run log blob: `eee4f6e1d910692a48900cc796229afe46b98ca8`.

## Finding

The combined candidate applies four source replacements:
1. run dictionary guard;
2. baseline/candidate dictionary guard;
3. cache excludes memory;
4. memory excludes cache.

It does **not** add a type guard to the source quality-oracle predicate. The source still evaluates:

`q.get("oracle_kind") not in {"deterministic_test", "blind_human", "primary_source"}`

after checking that `verdict` is a string. An unhashable `oracle_kind` therefore raises `TypeError` during set membership. The candidate probe contains no replacement for this quality predicate and no test for an unhashable oracle kind.

## Counterexamples actually executed

Using a source-derived copy of the exact `check_run()` quality predicate from the pinned source snapshot:

- Nominal valid run: `PASS_EVIDENCE_COMPLETE`.
- `oracle_kind=[]`: `TypeError`.
- `oracle_kind={}`: `TypeError`.
- `oracle_kind=None`: structured `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`.
- `oracle_kind=1`: structured `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`.
- `verdict=[]`: structured `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` because verdict already has an explicit string check.

A scratch-only guard requiring `isinstance(q.get("oracle_kind"), str)` before set membership converts both unhashable cases to structured UNKNOWN and preserves the other controls. Result: **2/2 TypeErrors reproduced; 5/5 minimal guard controls matched**.

This confirms the earlier source-level TypeError remains open in the combined candidate. It does not invalidate the candidate's prior 15/15 source cases, 7/7 mutations or 15/15 combined shape/mechanism counterexamples; those cases simply did not cover this quality-oracle type boundary.

## Minimal next correction

Before set membership, require `oracle_kind` to be a string (and retain the existing allowlist). Return `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` for malformed/missing values. Add list, dict, None, integer and unknown-string cases to the combined probe. Do not patch the source or candidate from this review.

## Limits

- Source-derived function-level reproduction; the full module was not executed in this review.
- No model, backend, cache/memory runtime, quality oracle, final/holdout corpus, endpoint, network, Oracle, Quant, project, permission, threshold, cost or activation was exercised.
- No candidate/source patch, merge, PR, promotion or ETAT update was made.
- This is a separate ChatGPT session from the candidate context, but GitHub writes use the same connected principal; a distinct human reviewer is not proven.
- C2 remains **STOP / NON_EXECUTED**.

Decision: `FINDING_TI06_COMBINED_GUARD_OMITS_ORACLE_KIND_TYPE_GUARD`; `PASS_SCOPE_MINIMAL_ORACLE_KIND_GUARD_SCRATCH`; `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.
