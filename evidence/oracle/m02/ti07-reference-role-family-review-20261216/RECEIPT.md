# M02 — TI07 integrated v3: reference-role and family-binding review

Date: 2026-12-16  
Role: M02 — Intelligence, separate-session source review  
Status: `UNKNOWN_TI07_N1_N3_REFERENCE_ROLE_MAPPING` / `UNKNOWN_TI07_FAMILY_TO_REFERENCE_BINDING` / `PARK_REAL_REFERENCE_PROVENANCE_AND_ADOPTION`

## Exact identities

- Review branch base: `main@6356945f1c1eaceee070718cdfd01ae03958f8aa`; ETAT blob `bd3b8069a00741b2b653a58931245c7cc0193c0b`.
- Candidate: `m02/ti07-integrated-guard-v3-20261216`, HEAD `536b0b315455279a0bcf7622c1da4eb175dcd985`.
- Candidate receipt blob: `eb4dc7c8a1d412b743eb4830a8e92d7d1cd5ff2c`.
- Candidate script blob: `8478b49e4f6204508488ba666257b5529151bd05`.
- Frozen strategy blob: `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- Frozen needs blob: `2fc4a35ce451dc95433289043df7932acb2cdc74`.
- Frozen SFD blob: `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.

## Facts from source

1. Candidate `source_check()` and `precheck()` require `claim.family` to be a non-empty string. Neither function binds it to a family field in the reference evidence. The reference object has no required `family` field; an extra `reference.family` value is not checked.
2. Both functions compute `required_role = {"N4": "senior", "N5": "domain_expert"}.get(level)`. Role equality is checked only when that mapping is non-None. For N1–N3, a missing or arbitrary `reference.role` is not rejected by this condition.
3. The candidate's nominal packet supplies `reference.role="qualified_human"` for N1–N3.
4. The frozen test strategy calls for a credible senior/junior reference. The SFD records domain, families, difficulty/human horizon, complete version and a qualified reference.

## Scope implications — not a real-reference finding

- **N1–N3 role mapping:** the candidate does not establish how `qualified_human` maps to the strategy's senior/junior reference requirement. It also does not reject missing/arbitrary roles for these levels. Whether a generic qualified-human role is sufficient is an OWNER policy question; no mapping is invented here.
- **Family binding:** the claim can name any non-empty family while the reference evidence is only bound structurally to domain/scope and hashes. The packet does not prove that the reference evidence is representative of the named family. A `representative=True` boolean is caller-supplied and is not an authenticated family-to-reference link.

These observations do not invalidate the candidate's prior 21/21 source scenarios, 8/8 mutations, 21/21 counterexamples, or 15/15 source false-pass reproductions. Those results were reused from the candidate receipt and **not rerun** in this review. No full module execution was performed.

## Required owner decision / next evidence

Before claiming the packet is complete for N1–N3 or family-specific:
- define the allowed reference-role mapping by level (including whether `qualified_human` is acceptable);
- decide whether the reference must carry an explicit family/case-family scope and how that scope is attested;
- bind the family and role to a trusted reference/custody record, rather than a caller-supplied boolean or unverified hash string.

Until then, keep `UNKNOWN_TI07_N1_N3_REFERENCE_ROLE_MAPPING` and `UNKNOWN_TI07_FAMILY_TO_REFERENCE_BINDING`; retain `PARK_REAL_REFERENCE_PROVENANCE_AND_ADOPTION`.

## Review identity and limits

This review was performed in a separate ChatGPT session from the candidate context. GitHub writes are recorded under the same connected GitHub principal; that does **not** prove a distinct human reviewer. Formal reviewer distinctness under OWNER's policy remains UNKNOWN.

No candidate/source patch, merge, PR, promotion, ETAT update, human reference, identity registry, final/holdout corpus, model, runtime, Oracle, Quant, project, permission, threshold, cost or activation was exercised. C2 remains **STOP / NON_EXECUTED**.
