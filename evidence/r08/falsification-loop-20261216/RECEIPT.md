# R08 — F01/C11 synthetic falsification-loop receipt

**Verdict:** PASS_SCOPE_SYNTHETIC_FALSIFICATION_LOOP / CANDIDATE_DEV_ONLY / PARK_ADOPTION.

## Scope and pins

- Support work is evidence-only, based on main 528c6ca1be91f5f0eca3da1a8bba093647d27aad.
- Astra research source snapshot: research/astra-intelligence-phase3 at 44661d5efa3892cd41492a4eeab87c9da9242ea4.
- science.py: source blob 71a281f1179d338ce9fe873266b0b865b94824fa; the included copy is byte-identical by Git blob hash.
- strategy.py: source blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e; only the imported helpers require, natural, label, impact, and frontier are extracted as strategy.pyfrag (Git blob 5b8fd8454c705130a9d716ef2e475f1df8c935d5, SHA-256 f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784).
- Preregistration SHA-256: 96c684648811f3ea5f5e9f56de8aac752efe3f19e7625d7ccd650590e3705bd9.
- The witness checks all three pins before importing or running tests.

## Execution

Command: python3 -I -B witness.py  
Runtime: CPython 3.13.5.  
Result: 9 tests, 0 failures, 0 errors, exit 0.

The tests cover:
1. Selection of queue_cut as the sole discriminating design with a 1/1 partition.
2. Model prediction parity against a separately implemented synthetic truth oracle.
3. Mediator truth falsifying the common-cause hypothesis.
4. Common-cause truth falsifying the mediator hypothesis.
5. Placebo failure invalidating both hypotheses.
6. Missing/non-boolean primary outcome remaining UNKNOWN.
7. Placebo-only design rejection.
8. Incompatible baseline returning MODEL_MISS.
9. Budget exhaustion returning no design and no execution authority.

## Interpretation

The existing science.discriminate and science.falsifiers functions compose correctly for this bounded synthetic protocol. The placebo is not selected as discriminating; a placebo failure invalidates both models; missing evidence remains unknown. discriminate continues to return execution_authorized=False.

## Limits and next consumer

This is a deterministic DEV witness, not a real causal experiment. The oracle and witness have the same author; independent review remains required. It does not establish real-world causality, model quality, novelty, utility, F29 gain, N4/N5, native integration, or adoption.

Consumer: M03/M06/M01 for the C11/F01 boundary and independent review. No source code was changed. No main/ETAT, C2, model, runtime, Oracle, Quant, project-real, permission, cost, or STOP state was modified. Adoption remains PARK pending consumer review.
