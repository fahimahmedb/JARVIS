# M02 — TI07 adjudicator input-binding challenge

Date: 2026-12-16  
Status: `PASS_SCOPE_TI07_ADJUDICATOR_INPUT_BINDING_CHALLENGE` / `FINDING_ADJUDICATOR_RATER_ID_INPUT_NOT_BOUND_TO_VALIDATED_RATERS` / `PARK_CANDIDATE_COMPOSITION_AND_REAL_REFERENCE_EVIDENCE`

## Scope and authority

Evidence-only negative challenge against the TI07 fail-closed type-guard candidate v2. The candidate branch and its source file are unchanged. This lot adds no product code, policy, threshold, corpus, model, runtime, permission, service, cost, Oracle, Quant, or activation.

JARVIS base: `main@4fbbea2cc2ca43ab8af93a67d1c401add810330d`. The challenge branch was created from that exact main commit.

## Exact candidate pin

Candidate branch: `m02/ti07-human-reference-candidate-failclosed-types-v2-20261216`  
Candidate HEAD: `1ac466ed98819fa6485bfa2ac348f2571d4ffef5`  
Source: `corrected_predicates_v2.py`, blob `479a92f544d2ce5149132dbba5d636347e3179bd`, SHA-256 `2d0c851ada311e4aa005c533160f7c164a5f38f6da5538ae8323c60aa9785970`.

The exact candidate file is copied into this evidence branch with the same Git blob. The challenge AST-loads only `good_sha`, `id_set`, `rater_guard`, and `adjudicator_guard`. It does not execute the candidate's existing 38-case fixture block again.

## New counterexample executed

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.

Commands:
- `python3 -m py_compile challenge.py` — exit 0.
- `python3 -I -S -B challenge.py` — exit 0.

Observed cases:
1. Valid rater registry `r1/r2`: `rater_guard=PASS`.
2. Third rater ID `r1`, with the actual validated rater IDs `[r1,r2]`: `UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION` (correct rejection).
3. Distinct third rater ID `r3`, with actual IDs `[r1,r2]`: `PASS` (positive control).
4. The same overlapping third rater ID `r1`, but with caller-supplied decoy IDs `[decoy-rater-a,decoy-rater-b]`: `PASS` (false pass reproduced).

## Finding and decision

`FINDING_ADJUDICATOR_RATER_ID_INPUT_NOT_BOUND_TO_VALIDATED_RATERS`: `adjudicator_guard()` validates the supplied `rater_ids` list, but does not bind that list to the evaluator records already accepted by `rater_guard()`. If a caller supplies a different list, an adjudicator whose ID duplicates an actual evaluator can pass this helper.

This is a helper input-contract gap, not proof that a current product/runtime caller supplies mismatched IDs. The candidate is a predicate fragment; no complete orchestration binding was present in the challenged file. The finding therefore does not establish a real-world identity collision or invalidate the prior 38/38 fixture result. It does mean that adoption requires the composition seam to be closed.

Minimal correction proposal (not applied): have the adjudicator predicate accept the validated rater records and derive their IDs internally, or provide one composition function that derives the IDs from the exact records it just validated and never accepts a caller-supplied substitute. Keep provenance/identity authority as UNKNOWN until a trusted registry is actually demonstrated.

- Existing 38-case candidate fixture: **not re-executed**.
- New challenge assertions: 4/4 expected outcomes matched.
- No candidate source, TI07 source, PR, threshold, real reference, human evaluator, final/holdout, model, runtime, endpoint, network, Oracle, Quant, or project was modified or accessed.
- `C2 STOP / NON_EXECUTED` remains unchanged.
- No distinct human reviewer or formal APPROVE is claimed.

## Evidence files

| File | Git blob | SHA-256 |
|---|---|---|
| `candidate_v2.py` | `479a92f544d2ce5149132dbba5d636347e3179bd` | `2d0c851ada311e4aa005c533160f7c164a5f38f6da5538ae8323c60aa9785970` |
| `challenge.py` | `1b3b2a0c62d10094fe1932dbb3ed12b3f9f460ba` | `cb3905be26078ecb0d2fd461366cdbb84fa141442cec5deb5156acd86ef1af24` |
| `run.log` | `a1778ab22380bf0abebc2cd69de89b0aef7759a7` | `007bae32ec3587a09c245146fc9c8764e3a1fd79b194a4c7fb57a9fc12cd19b6` |
| `SHA256SUMS` | `94ac2b58955cc2ef37d1a49d24c2c2a155faaed3` | `e5993db0a6f508c22951b0c9c0734e1e43a4fca281386606a62443843b237c76` |

No adoption, integration, or qualification promotion is claimed.
