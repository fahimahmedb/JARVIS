# R08 — mixed-cohort holdout family guard

**Disposition:** PASS_SCOPE_R08_TARGETED_DEV_REGRESSION / PARK_SOURCE_INTEGRATION / PARK_CONSUMER_CONTRACT_REVIEW.

## Trigger and ownership

M06's consumer boundary review, commit e420efe665f51d82172257ed97c5cf03d3ac821c, found that the existing transfer fragment rejects a holdout origin already used in discovery and a family already present in discovery, but does not reject a repeated family label within the holdout itself. The same review identified a missing dedicated critical-VETO test and required the consumer to treat status=VETO as a hard stop before interpreting any conditional p-value.

R08 owns the candidate code fragment and its targeted DEV tests. M02/M03 retain consumer behavior and integration responsibility. This branch is isolated from the existing R08 and M06 branches.

## Exact basis

- New evidence branch: support/r08-mixed-cohort-family-guard-20261216.
- Base branch: support/r08-mixed-cohort-veto-20261216.
- Base commit: 298a9658ccbe6b3f888354027f40c641e24c4ded.
- Existing baseline fragments, verified by Git blob:
  - learning.pyfrag: b309c414a7574c3353586c3f979a07d4dd4b4063.
  - evidence.pyfrag: 2017400e576fdba875828985c008c2f082e07ab8.
  - strategy.pyfrag: b87b73c18389157c0b8dd3d2f1ace903921c953e.
- Candidate evidence_family_guard.pyfrag: Git blob 84131a1a887c6a8a907b7507bde96bb96c4a60a0.

## Minimal candidate change

Only the transfer fragment changes:

1. Initialize a holdout_families set.
2. Reject a holdout row if its family is already present in that set.
3. Add the family after the row passes all existing admission checks.

The learning.pyfrag, strategy.pyfrag, and VETO/p-value calculation are unchanged. The candidate does not aggregate repeated rows; it conservatively rejects them. This enforces label uniqueness only and does not prove that distinct labels represent scientifically independent origins.

## New targeted tests actually executed

Command: python3 -I -B -S family_guard_regression.py
Runtime: CPython 3.13.5
Exit: 0

- Baseline counterexample: the old fragment accepts two distinct origins with the same holdout family — reproduced.
- Candidate negative case: the same repeated family is rejected with ValueError("leakage or drift") — PASS.
- Positive control: two distinct holdout families are accepted and counts remain coherent — PASS.
- Critical-VETO case: status=VETO, critical=1, conditional_p=None, promotion=False — PASS.
- Total: 4/4 new targeted tests PASS.

The existing three-case witness was not replayed. Existing historical 4/4 and V4 5/5 suites were not replayed. No thresholds, criteria, training rows, or source-owner artifacts were changed.

## Consumer contract still outstanding

The existing loss-VETO path can return a numeric conditional_p alongside status=VETO. This candidate deliberately does not change validate. M02/M03 must check status first and treat VETO as a hard stop; no p-value may override or soften that status. A separate consumer-side test remains required before integration. The critical-VETO test above covers the critical branch only.

## Limits and decision

This is a synthetic, evidence-only DEV candidate. It does not establish true independence, validate source-family assignment, prove novelty or utility, integrate into Astra, or qualify model/runtime, Oracle, Quant, production, or promotion. No source file, main, ETAT, PR, service, permission, cost, activation, C2 state, or STOP state was changed. C2 remains STOP/NON_EXECUTED.

**Decision:** retain the minimal family-label guard as a candidate for distinct M06/M02 review. Keep source integration and adoption PARK until consumer status-first handling, family-unit semantics, and independent review are explicit. Do not replay the prior three cases.

## Artifact manifest

FAMILY_GUARD_SHA256SUMS records SHA-256 values for the three pinned baseline fragments, candidate fragment, regression script, terminal log, and minimal diff. Manifest SHA-256: d21f46f0c4427b89c01f672b488c7a88c614cf29f096db82fd418eb8a0084137.
