# M05 R3 — permanent regression test execution (2026-12-16)

Decision: `PASS_SCOPE_M05_R3_PERMANENT_REGRESSION_TESTS` / `PASS_SCOPE_M05_R3_BUILDER_SYNTAX_ONLY` / `BLOCK_M05_BUILD_AUTHORIZED_PATH` unchanged.

## Exact subjects

- Evidence-only branch: `dev/m05-r3-permanent-test-execution-20261216`.
- Base: `main` observed at `e8239282b9079ddfd8e842b8fc21d8a1805751b3`.
- Source candidate branch: `dev/m05-r3-stage-acceptance-guard-20261216` @ `924dbb48a6aae47e8d8f03d07be07bc9310ba695`.
- R3 builder exact blob: `cdd71b729870e45bba3776a525f11920918da024`.
- Permanent regression test exact blob: `d11c65bb1ca0955a21847c1ab8938f18a9ea8959`.
- Test journal: `r3-test.log`, blob `c3494bbdba7e0043b1d08890c8b01ec90b2dbb9a`, SHA-256 `fd22490eda0385b444d2a08c15c6bb9f83ab8c7c9c260df4d866e791e12ac141`.

Both source files were copied into an isolated scratch with their Git blob hashes verified before execution. No builder, child runner or stage writer was executed.

## Executed checks

Environment: Python 3.13.5, Linux, root in the disposable ChatGPT scratch container. No package installation, network, systemd, renderer, host stock, protected scratch, Oracle or Quant operation.

Permanent test command:

```sh
python3 -I -m unittest discover -s <r3-stage-acceptance-guard-dev> -p test_m05_r3_stage_acceptance_guard.py -v
```

Result: 12 tests, 12 passed, 0 failed, 0 skipped; 0.147 seconds. The tests use temporary synthetic files and AST-extract the exact committed helper functions/constants from the builder. They cover the positive sealed receipt, user-owned marker, symlink marker, root-receipt/source-hash mismatch, source-hash tampering/symlink, stage-log digest mismatch, phase receipt binding, wrong expected hash, missing/duplicate receipt fields, and child-runner compilation plus exact guard assertions.

Full-builder syntax command:

```sh
python3 -I -m py_compile <m05-native-consultation-build-tmpfs-r3.py>
```

Result: exit 0, no diagnostics. Empty stdout/stderr SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

## Limits

- This executes the permanent regression file in a minimal two-file scratch, not a full repository checkout.
- It AST-parses and compiles selected helpers, compiles the embedded child runner, and compiles the full builder. It does **not** execute the builder, stage writer, child runner, `systemd-run`, network access, package manager, registry, renderer, React/Vitest, DOM, WebKit/Safari, simulator or physical iPhone.
- It does not inspect or touch the protected host scratch, local stock, service, credential, auth or project.
- The source branch `dev/m05-r3-stage-acceptance-guard-20261216` and its builder/test files are unchanged. No main product code, PR94, permission, STOP, cost, deployment or activation was changed.

The earlier local 12/12 synthetic helper harness was not repeated; this is the first execution of the committed permanent regression test file. The result closes only the test-file execution and builder syntax UNKNOWN, not the native build or admission blockers.

Next action: only after the existing authorized build path and already-pinned local stock are genuinely accessible, verify the exact pins and run the R3 phases once under the existing envelope. Do not bypass EACCES, repeat prior staging preparation, or infer native qualification from this DEV test.
