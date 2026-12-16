# M03 — maintained Core/LeaseScope regression, isolated relay DEV

2026-12-16. Subject exact: m03/lease-backed-supervisor-bridge-dev-20261216 @ 5265c8c3e520ba7b9d5639aeebe05503b97afee4. Evidence base: main ac0f098d81e931ec647296857dd318aac7a87965.

## Verdict
- PASS_SCOPE_M03_MAINTAINED_CORE_REGRESSION_32_OF_32
- PARK_M03_CYCLE_INTEGRATION_PENDING_EXACT_CHECKOUT_AND_PACKAGE / NO_PROMOTION.

## Executed proof
The prior M03 maintained-Supervisor receipt (6a48f9350745309c17569a0b87ec6d68f897f991, receipt blob 21a3d3ad6d0481031b6c0b845a7ffecb341ef577) is REUSE, not rerun: 15/16 original PASS; one test API mismatch, local correction 1/1 PASS. The producer's eight maintained Core tests remained NON_EXECUTED in its receipt (blob 2683e497b4a8a8ca57bb4ca616e269dab13ce7bd). This lot runs the distinct maintained Core suite on the exact candidate.

Three complete files were copied from the authorized GitHub read connector to mode-0700 local scratch; Git blob hashes recomputed before execution, all matched:
- jarvis/__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51
- jarvis/core.py 8d94f837c7c40f39e9478fda6715012883c5c6fe
- tests/test_core.py fccd5edd90bbccb9e13f99ae159a18be4faf4953

CPython 3.13.5, SQLite 3.46.1, Linux x86_64; environment cleared, private HOME/TMPDIR, no site packages, bounded 60-second timeout. Exact maintained test file, no patch or mocks added. 32/32 PASS in 0.759s, exit 0; all eight LeaseScope tests pass (scope identity, mutation, malformed inputs, live project drift, expiry, completion, project/global STOP/RESUME in synthetic SQLite fixtures). Existing synthetic process-crash/recovery, concurrency, receipt, quota, priority and file-boundary regressions also PASS. No remaining TMPDIR entries. These are local synthetic tests, not real project or native M04 T03/T04.

Terminal Git blob d4d0cae7293e2c626bbd52f1301df7cec16de613; SHA-256 982a9b64c9d13b428ec5b98b25e8422fe9f13465a0ba7852f1847c89b7ebb3ce. The uploaded log was fetched and the exact local Git blob matched. Source SHA-256 and test names in terminal.log.

## Challenge and limits
Passing the legacy expired-lease retry tests does not establish protected-effect reconciliation; the known T7 ambiguous expiry path remains unresolved and no test in this lot claimed to close it. The tests execute a byte-verified package subset, not a complete checkout or full package regression. No actual M03/M04 live cycle callsite, binder, transport, model, protected effect, runtime, Oracle, Quant, real project, permission, service, budget change or activation. No STOP on an actual project touched; C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION and existing PARKs unchanged. No independent review or promotion claimed. Prior chat physical activity UNKNOWN; no shared code touched or exclusive takeover asserted.

Next: keep proof; do not rerun on unchanged blobs. Reconcile PR99/bridge and PR106 on authorized exact checkout, incorporate the already verified Supervisor test-only API correction, run maintained full package and distinct review before any integration. The scope of this lot does not authorize any native test.
