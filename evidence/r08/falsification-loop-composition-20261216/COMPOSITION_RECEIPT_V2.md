# R08 — F01/C11 placebo-UNKNOWN addendum receipt

**Disposition:** PASS_SCOPE_R08_F01_C11_PLACEBO_UNKNOWN_CONTRACT_DEV / POST_REVIEW_ADDENDUM / PARK_ADOPTION_PENDING_DISTINCT_REVIEW.

## M06 finding addressed

M06 #7755756732 found that the previous addendum named a missing placebo outcome but did not explicitly freeze its expected verdict. The required distinction is now pre-registered: missing/non-boolean placebo outcome is UNKNOWN with no survivor, no winner, no primary confirmation, execution_authorized=False and promotion=False. A contradictory placebo remains VETO, not UNKNOWN.

## Protocol chronology

- Prior composition evidence branch HEAD: 4aa3c91ff46aa36ad8e83085587680ad12b0c72a.
- New placebo-UNKNOWN protocol committed separately before this run: 42d87854249a8908c02a890bceead57cab7c3bbe.
- The previous 10/10 run remains valid for its bounded earlier scope, but it is not treated as final evidence for this newly specified placebo-UNKNOWN expectation.
- This is a targeted post-review DEV addendum, not an independent confirmatory replication. The original protocol chronology remains UNKNOWN under M06 #7755491589.

## Exact sources

Astra snapshot: research/astra-intelligence-phase3@44661d5efa3892cd41492a4eeab87c9da9242ea4.
science.py Git blob: 71a281f1179d338ce9fe873266b0b865b94824fa.
strategy.pyfrag Git blob: 5b8fd8454c705130a9d716ef2e475f1df8c935d5; SHA-256 f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784.
The v2 witness verifies these source pins before loading; original source files are reused unchanged.

## Final v2 execution

Command: python -I -B -S composition_witness_v2.py
Runtime: CPython 3.13.5
Exit: 0
Result: 10 tests, 0 failures, 0 errors.

The new placebo-UNKNOWN test asserts:
- status exactly UNKNOWN;
- placebo key remains unknown for both hypotheses;
- survivors is empty;
- winner is None;
- primary_confirmation is False;
- execution_authorized is False;
- promotion is False.

The contrasting placebo-failure test asserts both hypotheses are contradicted by the placebo and aggregate status is VETO, with no survivor, winner, primary confirmation, execution authority or promotion.

The other eight composition tests remain green: both synthetic truths, missing primary outcome, placebo-only/no-winner, missing placebo control fail-closed, multiple equivalent designs no arbitrary selection, incompatible baseline MODEL_MISS, and zero budget no design. The selected design is read from discriminate; each model's prediction is derived through predict and passed to falsifiers.

## Interpretation and limits

The expected DEV status for the missing-placebo case is now explicitly fixed and tested. This remains a synthetic software-composition result, not a real causal experiment, independent scientific replication, model-quality result, utility/gain measurement, native integration, F29 qualification, N4/N5 qualification or adoption. Witness and oracle share an author; distinct review remains required.

No Astra source code, main, ETAT, PR, permission, model, runtime, Oracle, Quant, real project, cost, activation or STOP state was changed. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. Adoption remains PARK.
