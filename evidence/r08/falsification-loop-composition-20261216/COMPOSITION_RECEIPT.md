# R08 — F01/C11 linked-composition addendum

**Disposition:** PASS_SCOPE_R08_F01_C11_LINKED_COMPOSITION_DEV / POST_REVIEW_ADDENDUM / PARK_ADOPTION_PENDING_DISTINCT_REVIEW.

## Finding addressed

M06 #7755410987 found that the original witness called discriminate, predict and falsifiers separately, but supplied a static prediction dictionary to falsifiers. This addendum proves the data path from the design actually selected by discriminate, through predict for each compatible model, into falsifiers with the independent synthetic outcome. The placebo control is also predicted dynamically and passed to falsifiers; a failed placebo creates an aggregate VETO that overrides any primary survivor.

## Protocol chronology

- Original R08 commit: 248e699f4486f89b4c6bd152b27617f813a536cb.
- M06 #7755491589 found the original protocol, witness and terminal in one changeset; original preregistration chronology remains UNKNOWN. This addendum does not upgrade the original run or call it confirmatory.
- Follow-up protocol committed separately before final run: 7cd8bb9c6a1689d50b3fc7d4647b8f51031a9e73.
- Fail-closed challenge addendum committed before final run: 737f633934d8482a8b798283de3332bc4ff44712.
- An exploratory in-memory run passed the eight core cases; a challenge then found that omitting the placebo experiment could bypass the negative control. The wrapper was amended to fail closed. That exploratory run is not counted as final evidence.
- An intermediate harness refactor had two test errors because two tests still called a removed helper. This was corrected before the final fresh-process run; it was a harness authoring error, not a source-module failure.

## Exact sources

Astra snapshot: research/astra-intelligence-phase3@44661d5efa3892cd41492a4eeab87c9da9242ea4.
science.py Git blob: 71a281f1179d338ce9fe873266b0b865b94824fa.
strategy.pyfrag Git blob: 5b8fd8454c705130a9d716ef2e475f1df8c935d5; SHA-256 f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784.
The witness verifies these source pins before loading. The original source files are reused unchanged from the parent R08 evidence branch.

## Final execution

Command: python -I -B -S composition_witness.py
Runtime: CPython 3.13.5
Exit: 0
Result: 10 tests, 0 failures, 0 errors.

Cases passed:
1. Mediator truth: the selected queue_cut is read from discriminate; predict derives each model output; falsifiers contradicts only common_cause.
2. Common-cause truth: the same path contradicts only mediator.
3. Missing primary outcome remains UNKNOWN for both models.
4. Failed placebo contradicts both models; aggregate VETO overrides the primary survivor.
5. Placebo-only input yields no design and NO_WINNER.
6. Missing placebo outcome remains UNKNOWN.
7. Missing placebo control fails closed as UNKNOWN.
8. Multiple equivalent non-dominated designs yield UNKNOWN; no arbitrary first design is selected.
9. Incompatible baseline remains MODEL_MISS.
10. Zero budget yields no design and NO_WINNER.

Every returned path keeps execution_authorized=False and promotion=False. The synthetic truth function does not call science.predict.

## Interpretation and limits

The linked DEV composition requested by M06 is demonstrated for these bounded synthetic fixtures. This is not a real causal experiment, independent scientific replication, model-quality result, utility/gain measurement, native integration, F29 qualification, N4/N5 qualification or adoption. The witness and synthetic oracle have the same author; distinct review remains required.

No Astra source code, main, ETAT, PR, permission, model, runtime, Oracle, Quant, real project, cost, activation or STOP state was changed. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. Adoption remains PARK.
