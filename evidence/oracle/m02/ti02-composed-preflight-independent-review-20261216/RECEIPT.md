# M02 — independent TI02 composed quality/cost preflight review

Date: 2026-12-16  
Role: M02 — Intelligence, independent reviewer  
Status: `PASS_SCOPE_M02_TI02_COMPOSED_PREFLIGHT_CANDIDATE` / `PASS_SCOPE_TARGETED_NEGATIVE_CONTROLS_6_OF_6` / `PARK_FULL_SOURCE_INTEGRATION` / `UNKNOWN_REAL_LEDGER_COST`

## Exact identities

- Review branch base: `main@684126d24e3a11e02d1a8c5cb25d71789b87e7c2`; ETAT blob `d9c6d4f2be45b218d50dcf6ef2e840e56322243d`.
- Candidate branch: `m02/ti02-composed-quality-cost-preflight-20261216`, HEAD `e7424cacd3715e98a570dcb8234a8b9e4aacae44`.
- Candidate receipt blob: `796b3dcd13845e21f719aadbb7250640ab483475`.
- Candidate challenge script blob: `2a46bc6b5e02643d4c547b8aef65751cb0abf2f4`.
- Candidate run log blob: `ecf5ac6e6cedda23d4829ffa37d9494e7ff7be42`.
- Full cost-ledger source fixture branch: `m02/ti02-full-cost-ledger-contract-20261216`, HEAD `e9fa950ed6deedc376162b08376468345c5f4ff1`, source blob `5747a1a26a902e3fed55b94579002261f622943b`, receipt blob `5da0b6304351ca081850d92a6360724a1e46b5fd`.

## Independent checks actually executed

Environment: CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.

Six targeted source-derived controls were executed against the composed preflight logic:

| Case | Observed result |
|---|---|
| Nominal baseline/candidate pair | `PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM` |
| `budget.external_cost_eur=False` | `UNKNOWN_BUDGET_CAP` |
| Unhashable `quality.verdict=[]` | `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` |
| Unhashable `quality.oracle_kind=[]` | `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` |
| Nonzero numeric budget cost | `BLOCK_NONZERO_EXTERNAL_COST` |
| Malformed quality receipt hash | `UNKNOWN_INDEPENDENT_QUALITY_ORACLE` |

Result: **6/6 targeted controls matched the expected disposition**.

Five exact-source static assertions also passed:
1. Full cost-ledger source requires `total` and `budget` dictionaries.
2. Full source checks the total external-cost value's exact numeric type.
3. Full source finite-checks that value.
4. The composed candidate receipt explicitly discloses that it does not load/execute the full module byte-identically.
5. The composed preflight itself does not validate the `total` section.

The candidate's prior 20/20 suite was read and its blobs rechecked; it was **not rerun** in this independent review.

## Scope challenge: preserve the full-source total guard

The composed candidate is deliberately a composition of source-derived fragments, not a full-module integration. Its reduced `source_check_run()` fragment accesses `run["total"]["external_cost_eur"]` without carrying the full source's preceding shape/type guard. In that reduced fixture, malformed `total` values can pass or raise. This is not evidence that the full TI02 source has the same defect: the exact full cost-ledger source separately requires a dictionary and validates the total cost as an exact numeric, finite, nonnegative value before its zero-cost decision.

Therefore:
- do not treat the reduced fragment as a complete replacement for the full source predicate;
- do not copy it into the source module without preserving the full `total` validation;
- integrate the composed preflight before the original full `check_pair` / `check_run` path, then run the full suite against the actual module.

This scope limit is consistent with the candidate receipt's explicit statement that it is not full-module execution. No new full-source false-pass finding is raised from the reduced fixture.

## Independent decision

The composed preflight correctly closes the two recorded narrow defects in its stated scope:
- boolean `budget.external_cost_eur=False` is no longer treated as zero;
- unhashable verdict/oracle values are converted to structured UNKNOWN before the source fragment's set-membership operations.

The preflight also preserves BLOCK for nonzero numeric budget cost and UNKNOWN for malformed quality receipt hashes.

Decision: `PASS_SCOPE_M02_TI02_COMPOSED_PREFLIGHT_CANDIDATE`. The independent-review dependency is satisfied for this narrow fixture. Full-source integration remains PARKED pending a separate author, preservation of the complete total-ledger checks, and tests against the actual module. Real ledger cost and external-effect accounting remain UNKNOWN.

## Non-actions

No candidate/source patch, merge, PR, promotion, main/ETAT update, ledger, real cost, model, runtime, endpoint, network, Oracle, Quant, project, permission, threshold, service or activation was exercised. C2 remains **STOP / NON_EXECUTED**.
