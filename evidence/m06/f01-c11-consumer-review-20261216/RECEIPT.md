# M06 — F01/C11 consumer review (16 December 2026)

**Verdict:** `PASS_SCOPE_M06_F01_C11_SOURCE_AND_PREREGISTRATION_RECONCILIATION` / `FAIL_SCOPE_M06_F01_C11_END_TO_END_COMPOSITION_NOT_DEMONSTRATED` / `PARK_ADOPTION_PENDING_LINKED_COMPOSITION_AND_REVIEW`.

## Scope and authority

M06 consumer review of R08 issue comment [#7755274482](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7755274482), on the evidence-only branch `support/r08-falsification-loop-20261216`, HEAD `248e699f4486f89b4c6bd152b27617f813a536cb`.

This review is static and evidence-only. M06 did not rerun the R08 witness, change source code, modify criteria, or access any real project, model, runtime, Oracle, Quant, hidden corpus, or holdout. No permission, STOP, cost, activation, or integration state changed.

## Exact primary objects fetched

- R08 receipt: `evidence/r08/falsification-loop-20261216/RECEIPT.md`, blob `f7e7b5bd707864c2489dee3e4e792eaa16c63034`.
- Preregistration: `PRE_REGISTERED.md`, blob `dfab745da99159ed5b634f74dacd4026544cdfc3`, SHA-256 committed by the witness `96c684648811f3ea5f5e9f56de8aac752efe3f19e7625d7ccd650590e3705bd9`.
- Witness: `witness.py`, blob `4f7d43df545fa0827412e3824c2cd06375ee032c`.
- Terminal: `terminal.log`, blob `74e0b23fc5480f51fd588278225138253b0117ae`.
- Pinned science source copy: `science.py`, blob `71a281f1179d338ce9fe873266b0b865b94824fa`, matching the Astra II source pin at snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Imported helper fragment: `strategy.pyfrag`, Git blob `5b8fd8454c705130a9d716ef2e475f1df8c935d5`; the R08 terminal records SHA-256 `f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784`.
- The R08 commit changes six paths, all under `evidence/r08/falsification-loop-20261216/`; no product source path is changed.

The R08 terminal reports CPython 3.13.5, 9 tests, 0 failures, 0 errors, exit 0. This is a producer-reported run re-read by M06, not an M06 execution.

## What the evidence supports

The preregistration fixes two structural rivals (mediation vs common cause), the `do(queue=False)` diagnostic, a negative placebo, and seven criteria before the confirmatory run. The witness verifies the pinned science blob, helper-fragment SHA-256, and preregistration SHA-256 before loading the exact fragments.

The tests separately demonstrate:
- `science.discriminate` selects `queue_cut` with partition `False=[mediator]`, `True=[common_cause]`, and `execution_authorized=False` (witness lines 90–98).
- `science.predict` agrees with the hand-coded synthetic truth function for the two fixed models and two interventions (lines 100–106).
- `science.falsifiers` reports the expected contradiction for each fixed synthetic truth, marks the delayed outcome unknown, and marks a failed placebo as contradicting both models (lines 108–141).
- Placebo-only selection, incompatible baseline, and zero budget do not produce a design (lines 144–164).

## Material composition gap

The witness does **not** pass the output of `discriminate` into `falsifiers` through a single linked dataflow:

1. `test_primary_design_separates_rivals` calls `science_mod.discriminate` and asserts its result (line 91).
2. The falsification tests call `science_mod.falsifiers(self.predictions, outcomes)` (lines 113 and 123).
3. `self.predictions` is a hard-coded dictionary created in `setUp` (line 68); it is not derived from `science_mod.predict` or from the design returned by `discriminate`.

**Static counterexample:** because the falsifier tests consume the fixed dictionary, those assertions remain detached from whichever design or predictions the selection path actually produced. The current suite therefore verifies the primitives separately, not the claimed end-to-end composition `discriminate → selected design → predict → falsifiers`.

A related limit: the placebo-failure test verifies that `placebo_late` appears in both contradiction lists. It does not exercise a protocol-level aggregation/veto that emits an explicit no-winner decision. The primitive returns per-hypothesis `contradicted/unknown/tested` fields, not a final winner status.

## Minimal next proof

No source correction is established by this static review. The minimal additional witness should, without changing preregistered criteria:
1. call `discriminate` and take its selected design;
2. derive each rival's predicted readout for that selected intervention using `predict`;
3. obtain the synthetic observed readout from the separately written truth function;
4. pass those derived predictions and outcomes to `falsifiers`;
5. assert the expected rival contradiction, missing-evidence UNKNOWN, placebo veto/no-winner behavior, and `execution_authorized=False`.

Keep the placebo's no-winner semantics explicit at the consumer/protocol layer if no such aggregator exists in the source primitive. Preserve the existing same-author-oracle limitation: the receipt acknowledges that the witness and synthetic oracle have the same author. This M06 consumer review is not a formal independent human approval.

## Decision and remaining limits

`NO_CHANGE_REQUIRED_TO_SCIENCE_SOURCE` / `PARK_ADOPTION_PENDING_LINKED_COMPOSITION_AND_REVIEW`. The current R08 result remains a deterministic synthetic DEV result only. It establishes no real-world causal relation, model quality, novelty, F29 gain, expertise transfer, N4/N5, native integration, or adoption. M03/R08 remain owners of any source/test changes; M06 can reconsume a new exact receipt after the linked proof exists.

C2 remains STOP/NON_EXECUTED. N4/N5 remain BLOCK. No STOP, permission, threshold, corpus, model, runtime, Oracle, Quant, project-real, cost, activation, or integration state was changed.
