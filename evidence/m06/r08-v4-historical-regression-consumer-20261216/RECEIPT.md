# M06 — consumer reconciliation R08 V4 historical source regression (2026-12-16)

Verdict: `PASS_SCOPE_M06_R08_V4_HISTORICAL_SOURCE_REGRESSION_CONSUMER` / `NO_CHANGE_REQUIRED_TO_R08_CANDIDATE_FOR_THIS_TEST_SCOPE` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION_PENDING_DISTINCT_REVIEW_AND_SOURCE_OWNER`.

## Scope and anti-overlap

Read-only M06 consumer review of the R08 V4 historical-source regression supplement. No test, runner, model, hidden corpus/holdout, source integration, or producer computation was replayed. This is separate from the already published M06 F01/C11 v2, E03/D04, F29 find_many, and R07 binder receipts. No prior M06 branch was overwritten.

## Canon and exact objects

- JARVIS main at review: `aabd0535aaa5f845c9394aa13d8b960a3ee2d485`; ETAT blob: `6a43b2fc956741b75f088814ac70684a0151c7a6`.
- R08 support branch: `support/r08-v4-historical-regression-20261216`, HEAD `4e196d26931e34e6f558ac0e582d7436c1609e4c`.
- R08 support commit adds five files only under `evidence/r08/v4-historical-source-regression-20261216/`; no product source, tests, main, ETAT, PR, permission, or runtime file is changed.
- Parent V4 evidence commit: `88f07e2726d75a5f8a3aa94e79da4fa3a829af3d`; parent base main: `145d75fae0bf186dba8513878f3a77cf1e903da2`.
- R08 receipt blob `e06fa2d5e43397f2b6f3c5aac190abb8263dae26`; source-pins blob `5ffcd48d2e9ff767ae939ac34beb7f081571538b`; SHA256SUMS blob `0b15543e8ce8bff2651e4e99f4cd3979969a987e`; source-regression log blob `aff962f64f97d40edbb0c381a7bf6b9be189fd58`; baseline counterexample log blob `9710d309fe7e59e50497d53e7d9ac2510d7eaebd`.

## M06 checks actually performed

- Re-fetched exact baseline `science.py` from Astra snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4`; recomputed Git blob SHA-1 `71a281f1179d338ce9fe873266b0b865b94824fa`, matching GitHub and R08 pins.
- Re-fetched exact candidate patch; recomputed Git blob SHA-1 `220604f277f6cac1cae688257813daa7ed70a891`.
- Re-fetched exact historical `source-test-science.py`; recomputed Git blob SHA-1 `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Re-fetched exact `strategy.py`; recomputed Git blob SHA-1 `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Independently reconstructed the candidate by inserting the single guard line from the patch at its unique source anchor. The resulting candidate Git blob SHA-1 is `548e774afe5c9ec9e677b83931237bb3fd31220a`, exactly matching the R08 candidate pin.
- Inspected the exact `require` helper: a false condition raises `ValueError("unrepresentable")`. The guard is before `next(iter(models.values())).keys()`, so non-dict model entries are rejected before the former dereference. The remaining model structure is still validated downstream by `predict`; the patch does not authorize execution.
- Recomputed Git blob SHA-1 for the fetched receipt, pins, source-regression log and baseline counterexample log; all four match their GitHub blob identities.
- The historical source file contains exactly four tests: `test_intervention`, `test_mutation`, `test_time`, and `test_replication`. The published 4/4 terminal lists those same four tests and reports zero failures/errors, exit 0.
- The separate V4 terminal reports the committed input-shape regression 5/5 PASS. These are two distinct producer runs; M06 did not combine their counts or rerun either suite.

## Challenge and limits

- The V4 runner's original 5/5 input-shape suite is distinct from this 4/4 historical source suite. The supplement closes the specific gap that the V4 runner had verified but not executed the full historical source-test file.
- The baseline counterexample log reports two malformed-model cases producing `AttributeError` without the guard and controlled `ValueError` with the candidate. M06 hash-verified the log and confirmed the guard/helper semantics; M06 did not independently execute those cases.
- The source-regression log has no execution timestamp and the temporary runner used for that supplemental run is not committed. Therefore M06 consumes the producer terminal; it does not claim independent execution attestation or exact run chronology.
- No full Astra package, native runtime, model, network, Oracle, Quant, real project, hidden corpus, holdout, credential, or external evaluator was accessed. No source owner approval, distinct QA approval, scientific validity, causal inference, model performance, N4/N5, production suitability, integration, or adoption is established.

## Decision and next action

`NO_CHANGE_REQUIRED_TO_R08_CANDIDATE_FOR_THIS_TEST_SCOPE`. Retain `PARK_SOURCE_INTEGRATION_AND_ADOPTION` pending distinct review and authorized source-owner decision. No merge, source mutation, promotion, or activation. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. Do not rerun the 4/4 or 5/5 tests absent a material source/receipt contradiction.
