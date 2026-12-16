# M03 — maintained Supervisor regression, isolated relay DEV

2026-12-16. Subject: `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`. Evidence branch base: main `ac0f098d81e931ec647296857dd318aac7a87965`.

## Verdict
- `FAIL_SCOPE_M03_MAINTAINED_SUPERVISOR_TEST_API_MISMATCH` — original 15/16 PASS, 1 error, exit 1.
- `PASS_SCOPE_LOCAL_TEST_ONLY_CORRECTION_1_OF_1` — corrected failing test PASS, exit 0.
- `PARK_M03_CYCLE_INTEGRATION_PENDING_EXACT_CHECKOUT_AND_PACKAGE` / `NO_PROMOTION`.

## Executed subject and environment
Six complete source files were copied from the exact subject through the authorized GitHub read connector to a new mode-0700 local scratch. Each file's Git blob was recomputed and matched before execution; see terminal.log for the six pins. This is a byte-verified subset, not a full checkout, and no product code was changed. CPython 3.13.5, SQLite 3.46.1, Linux x86_64, Git 2.47.3. Tests use synthetic local Git repositories and SQLite stores. Process environment cleared; temporary HOME/TMPDIR and Git template; system/global Git config disabled, interactive Git prompting disabled. No model or transport invoked. Command: python -I -S -B with explicit scratch path and unittest discover("tests", pattern="test_supervisor.py"), 30-second limit. Original: 16 tests, 1.365 s, exit 1.

## Finding and correction
Maintained test `test_claim_document_scope_claims_only_grant_project_and_returns_callback` reaches its synthetic STOP assertion then errors at line 194, calling a nonexistent Store.resume method. The other fifteen tests pass, including the two other new claim-scope tests. The original source-slice 18/18 and 8/8 evidence remains scoped and was not replayed. A single-line local test-only correction uses the existing Store API for the fixture's synthetic resume; no real STOP or project state is touched. Original test blob `5ee95fe0075f900a2ac626f638e7cb4040e69608`; local corrected test blob `a441c45383de05fb3deb4f878bd7734161906476`. Rerun only the changed test with unittest loadTestsFromName, same isolation, 1/1 PASS, 0.178 s, exit 0. No claim of a full 16/16 run on the corrected file. Zero fixture temp entries remained after both runs.

## Primary evidence
- terminal.log local Git blob `05b63e071d948e2d68c37deae77169491e31f176`; SHA-256 `d9e053f3f29e58df70edc5c89db50e0d0e005a73ecbdde4623bbd569eee32335`.
- correction.log local Git blob `cdae4e8929d16e8510c2587b094116c6f651de8e`; SHA-256 `ac3df1a462f96295710452a661ed149d4b850422e6c9c58bbfe8fcc8c24b1960`. Includes exact one-line diff.

## Continuity and limitations
The 12:25 UTC receipt #7770569304 already localized the two textual collisions between PR99 and bridge; the relay rechecked this before discovering the receipt and reclassified it REUSE, not a new lot. No branch or code of that subject modified. Previous chat physical activity UNKNOWN; no exclusive takeover claimed. Repo metadata push=true was observed, not runtime authority. No M04 binder, full package, native runtime, real project, Oracle, Quant, credentials, permissions, service, cost, deployment or activation. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK and existing PARKs unchanged. Next: reconcile both insertions on exact authorized DEV checkout and incorporate test-only API fix with the owning author, then maintained package tests and independent review. The live cycle callsite remains absent and no promotion is warranted.
