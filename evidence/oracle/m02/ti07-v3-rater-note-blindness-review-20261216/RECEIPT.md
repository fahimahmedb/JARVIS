# M02 — independent TI07 v3 rater-blinding contract review

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: `PASS_SCOPE_TI07_V3_SOURCE_COPY_EXACT` / `PASS_SCOPE_TI07_STATIC_ASSERTIONS_6_OF_6` / `FINDING_TI07_RATER_NOTE_BLINDNESS_NOT_BOUND` / `PARK_V3_ADOPTION_PENDING_BLINDNESS_AND_REAL_REFERENCE_PROVENANCE` / `UNKNOWN_REAL_HUMAN_REFERENCE_CUSTODY`

## Scope and exact identities

- Review branch base: `main@881833bdc61f3c2ba280eb3d455889241faa8d4d`; ETAT blob `44b2b3a369911e146c2d50186f1a567b0c45b3c0`.
- Candidate branch: `m02/ti07-integrated-guard-v3-20261216`, HEAD `536b0b315455279a0bcf7622c1da4eb175dcd985`.
- Candidate receipt blob: `eb4dc7c8a1d412b743eb4830a8e92d7d1cd5ff2c`.
- Candidate script `candidate_v3.py`: blob `8478b49e4f6204508488ba666257b5529151bd05`, SHA-256 `7e608f9e32c629ae9b3d5c5bcda4dd6ac7304ac712390312b4a9196891173f75`.
- Candidate prior run log blob: `f88320aeb863b2277df732cf09dab8847abd7c8a`, SHA-256 `1c88039dae0d4abb7b4fa7c6dd3b9ce1866fcd8d3d36237e1431d6379abf93c0`.
- Original source fixture `challenge.py`: commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, blob `079714c2f8ec08310618782478ffa3f857bc25f4`.
- TI quality strategy: `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`, § “Qualité des évaluateurs et des oracles”, especially the requirement that raters be blind to the other raters' notes.

The candidate branch compare against its declared base `45d4028abe1119cb02ad0800a9e8a98b8293af18` is 3 commits ahead / 0 behind and adds exactly three files, all under `evidence/oracle/m02/ti07-integrated-guard-v3-20261216/`. No product/source file is changed.

## Independent checks actually executed

A read-only exact-source review script fetched the candidate, original source and strategy from their pinned GitHub commits and executed six assertions:

1. TI07 strategy explicitly requires blinding to other raters' notes — PASS.
2. Candidate has a general `blind` flag — PASS.
3. Candidate separately checks `identity_hidden` and `variant_order_hidden` — PASS.
4. Candidate contains no field/predicate for other-rater-note blinding — PASS.
5. The packet fixture contains no explicit other-rater-note blinding field — PASS.
6. Candidate `source_check()` is byte-for-byte identical to original `check()` after normalizing the function name — PASS.

Result: **6/6 static assertions PASS**.

The candidate's previously recorded Python suite (21/21 source cases, 8/8 mutations, 21/21 new counterexamples) was read and its blobs rechecked; it was **not rerun** in this review.

## Finding — required blinding dimension is not bound

The frozen strategy requires each of at least two qualified human raters to be blind to:
- model identity;
- candidate variant;
- presentation order; and
- the other raters' notes.

The candidate checks `blind`, `identity_hidden`, `variant_order_hidden`, `human`, `qualified` and a syntactically valid qualification-receipt hash. It has no field or predicate representing whether a rater could see the other rater's notes. The nominal packet fixture has the same omission.

Consequently, a packet can assert all currently checked flags while the underlying process exposes one rater's notes to another; the current validator has no evidence field with which to reject that condition. This is a source-derived contract gap, not proof that any actual rater saw another's notes.

**Counterexample proposed, not executed:** preserve all nominal fields, set an explicit note-visibility condition to visible (or omit the required note-blinding attestation), and require `UNKNOWN_INDEPENDENT_BLIND_RATERS`. The current candidate has no corresponding predicate. No claim is made that this proposed fixture was executed against the published script.

## Minimal correction and decision

- Bind the missing requirement explicitly, e.g. a required `other_rater_notes_hidden is True` attestation per initial rater, or a versioned protocol receipt whose defined semantics explicitly include that condition.
- Add negative tests for visible and unspecified other-rater notes, plus a positive test for the blind protocol.
- Do not infer this property from a generic `blind=True` flag unless that flag's contract is explicitly defined and tested to include every blinding dimension in the frozen strategy.
- Keep candidate v3 **PARKED** until this gap and real reference provenance/custody are addressed. The all-zero SHA-256 and caller-supplied identity/qualification fields remain syntax only; they do not prove artifact authenticity or human identity.
- No source patch, candidate patch, merge, PR, human evaluation, final/holdout access, model/Hermes–Qwen runtime, Oracle, Quant service or shared effect was performed.
- C2 remains **STOP / NON_EXECUTED**. No hidden or refused lot was accessed.

## Test status

- Executed: six exact-source static assertions, 6/6 PASS; exact source-copy comparison PASS.
- Reused without rerun: candidate v3's prior 21/21, 8/8 and 21/21 results.
- Planned but not executed: synthetic counterexample for cross-rater note visibility.
- Runtime/human qualification: UNKNOWN.

Decision: `FINDING_TI07_RATER_NOTE_BLINDNESS_NOT_BOUND`; `PARK_V3_ADOPTION_PENDING_BLINDNESS_AND_REAL_REFERENCE_PROVENANCE`.
