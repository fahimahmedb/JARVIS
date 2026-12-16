# R08 V4 — historical science regression supplement

Verdict: `PASS_SCOPE_R08_V4_HISTORICAL_SOURCE_REGRESSION_4_OF_4` / `PASS_SCOPE_R08_V4_INPUT_SHAPE_PRE_FIX_CONTROL_2_OF_2` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

Parent: R08 V4 evidence commit `88f07e2726d75a5f8a3aa94e79da4fa3a829af3d`, based on main `145d75fae0bf186dba8513878f3a77cf1e903da2`.

## Decision addressed

The V4 runner verifies the original `source-test-science.py` blob but executes only the five-test committed input-shape regression. This supplement executes the pinned historical source test suite against the exact V4 candidate source, without replaying the V4 five-test suite or the V4 provenance runner.

## Exact inputs

- Baseline `research/astra-intelligence/phase2/astra2/science.py`: Git blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Candidate source: the single guard line from the pinned V4 candidate patch `220604f277f6cac1cae688257813daa7ed70a891` is inserted at the V4 runner's exact anchor; resulting Git blob `548e774afe5c9ec9e677b83931237bb3fd31220a`.
- Helper fragment: Git blob `b87b73c18389157c0b8dd3d2f1ace903921c953e`, matching the helper pin embedded in V4.
- Historical source tests: `source-test-science.py`, Git blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- The original V4 committed input-shape test blob `998177bdea81b9394afc038e593149516a89c6bc` was not rerun.

## Test actually executed

CPython 3.13.5, isolated local scratch package, command:

`python3 -I -S -B /tmp/r08-v4-source-regression/run_source_regression.py`

Result: 4 tests, 0 failures, 0 errors, exit 0. Tests: intervention, mutation, replication, temporal. All source/helper/test Git blob hashes were asserted before execution. See `source-regression.log`.

## Counterexample / patch relevance

A control reconstructed from the exact baseline blob (guard removed) reproduced two malformed-model inputs as `AttributeError: 'NoneType' object has no attribute 'keys'`. The exact candidate returned the controlled `ValueError: unrepresentable` for both. See `baseline-counterexample.log`.

## Scope and limits

- This is an additional local source-level regression, not a rerun of the V4 runner and not a rerun of its 5/5 committed regression.
- The helper fragment and science candidate were materialized in a minimal isolated package from exact pinned bytes. No complete Astra package, native runtime, model, network, Oracle, Quant, hidden corpus, holdout or real project was accessed.
- No Astra source, test, main, ETAT, PR, permission, service, STOP, quota, cost, activation or integration was changed.
- No independent reviewer or source-owner approval is claimed. Scientific validity, causal inference, model performance, N4/N5 and production suitability remain unqualified.

Decision: `NO_CHANGE_REQUIRED_TO_SCIENCE_SOURCE` for this bounded regression; retain `PARK_SOURCE_INTEGRATION_AND_ADOPTION` pending distinct review and authorized source-owner decision.
