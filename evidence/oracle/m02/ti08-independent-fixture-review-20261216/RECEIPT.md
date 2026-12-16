# M02 — independent TI08 deadline reference-fixture review

Date: 2026-12-16  
Role: M02 — Intelligence, independent reviewer  
Status: `PASS_SCOPE_M02_TI08_REFERENCE_CLASSIFIER_12_EDGE_CASES` / `FINDING_TI08_CROSS_AXIS_TEST_VACUOUS` / `PARK_CONSUMER_INTEGRATION_AND_PROVENANCE` / `UNKNOWN_REAL_CLOCK_AND_FINISH_PROVENANCE`

## Exact identities

- Review branch base: `main@5180e62048a2fb65d1dbe82f7bc005f4c1c039e2`; ETAT blob `47d08f752c5cb5b5982aabdd5b33fa00f40949db`.
- TI08 fixture branch: `m02/ti08-deadline-contract-fixture-20261216`, HEAD `2e60fe77a2b67d5dc7b495aae8cc15301e893ec5`.
- Module blob: `5715b61ab2f608c59db0961d247ef4b2e2e47dec`, SHA-256 `028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1`.
- Test blob: `dcd74cbc78fc0adcd17b20726136588e0bd9c48b`, SHA-256 `aa82668d37ad8b58577add8fdd62b9b5762c12078a1de0bd23b6a2df803e8c21`.
- Original run log blob: `dae13cac6e8cc4da6d1b55c44e2e817d3982c6a4`.
- M03 consumer review cited by current ETAT: receipt blob `a0c95fca3b6dc032b045c5dde2447eefa5d742bd`; its finding is that the actual T11 comparator does not preserve the hard/soft/unknown deadline semantics.

## Independent classifier edge checks actually executed

A source-derived extraction of the published classifier was exercised in CPython 3.13.5. Twelve edge cases produced the expected outcomes:

- Verified HARD miss: `FAIL_DEADLINE`.
- Verified HARD on-time and exact boundary: `PASS_DEADLINE`.
- Untrusted clock or unverified finish: `UNKNOWN`.
- Boolean, NaN and infinite timestamps: `UNKNOWN`.
- SOFT miss without a pre-registered penalty: `UNKNOWN_SOFT_POLICY`.
- SOFT miss with a pre-registered penalty: `SOFT_MISS_PRE_REGISTERED_PENALTY`.
- String `"true"` for the penalty flag: `UNKNOWN_SOFT_POLICY`.
- Unknown deadline kind: `UNKNOWN`.

Result: **12/12 targeted edge cases matched**. The fixture's original 8/8 test suite and run log were read and their blobs rechecked; they were **not rerun** in this independent review. The edge checks were source-derived function-level tests, not a byte-identical full-module test run.

## Finding — cross-axis test does not exercise a consumer

The existing test named `test_low_human_effort_does_not_mask_hard_miss` sets `human_minutes = 1`, calls `classify_deadline()` without passing `human_minutes`, then asserts the local variable is still 1 and the classifier returns `FAIL_DEADLINE`.

The classifier intentionally has no human-time input, so its independent deadline result is appropriate. However, the test does not exercise a combined comparator or demonstrate that a consumer cannot compensate for a hard miss using a low human-effort value. It is a vacuous cross-axis assertion, not an integrated non-masking test.

This does not invalidate the eight deadline classification cases. It limits the claim that the suite proves cross-axis non-masking. The actual consumer must be tested separately with both deadline evidence and human-effort evidence present.

## Provenance and integration boundary

The fixture correctly derives HARD/SOFT/UNKNOWN from `deadline_kind`, numeric `deadline_at` and `finished_at`, and the declared trust/verification flags. It does not authenticate those flags. The module itself states that `clock_trusted` and `finish_verified` are fixture inputs, not attestations.

No timezone, clock identity, monotonicity, drift, timestamp unit, collection latency, mission identity or signed clock/finish receipt is verified. Therefore the 12/12 result is semantic fixture qualification only.

The M03 T11 consumer finding remains separate: the actual comparator must consume typed deadline semantics, not a bare `deadline_met` boolean. This M02 fixture does not patch or integrate that comparator.

## Decision and next action

- `PASS_SCOPE_M02_TI08_REFERENCE_CLASSIFIER_12_EDGE_CASES`.
- `FINDING_TI08_CROSS_AXIS_TEST_VACUOUS`.
- Keep policy adoption and consumer integration PARKED until clock/finish provenance is independently bound and an integrated test proves that human-effort or CPU axes cannot mask a verified HARD miss.
- Do not infer that the fixture's booleans are authenticated evidence.

No source patch, merge, PR, model, runtime, real clock, human effort measurement, endpoint, network, Oracle, Quant, project, permission, threshold, cost or activation was exercised. C2 remains **STOP / NON_EXECUTED**.
