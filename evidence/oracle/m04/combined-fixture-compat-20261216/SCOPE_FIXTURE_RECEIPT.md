# M04 — scope fixture correction, DEV evidence only

Date: 2026-12-16. Verdict: FINDING_M04_SCOPE_FIXTURE_REGRESSIONS / PASS_SCOPE_M04_TWO_FIXTURE_PATCH_AND_GUARD_PREFIX / PARK_FULL_CHECKOUT_AND_COMBINED_INTEGRATION.

## Exact subject
Controller candidate HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`. Its function-level witness was not a full package test; do not replay it or reinterpret it as one.
- `tests/test_m04_controller.py` blob `4aca563e93969bab07b9b9713072bf7b6648f237`, line 32: independent M03 fixture literal is `["fixture-root","fixture"]`.
- `tests/test_m04_github_reader.py` blob `a9bc739cba5fba73f6582f46c9c63b0e000487d9`, line 35: actual fixture grant project is `synthetic-p` (not the repository-name component `fixture`).
- `tests/test_m04_controller_size_recovery.py` blob `b66ce0aeb447189bcefd4687157b1fb298709522`, lines 30–32: direct caller lacks required `m03_scope`; its fixture derives from SizeRecoveryTests -> GitHubReaderTests.
All four source blobs were recalculated from connector-fetched bytes using UTF-8 Git blob hashing. An initial ASCII-only hash implementation mismatched the non-ASCII reader source; corrected UTF-8 recalculation matches the reported blob.

## Guard-prefix experiment (executed, not full suite)
CPython 3.13.5, fresh /tmp scratch, `python3 -I -B witness.py`, exit 0. Materialized four exact source fragments; `git hash-object` matched each expected identity before execution. Compiled original function signature and initial two guard statements only (decorator removed, body stopped before transport, dummy grant class and Refusal). Parsed actual literal grant/scope and direct call keyword set from source AST. No transport constructed or project read.
```text
PIN controller 4fdb8de7fea83a79fc429e35bc805d2a27a53e97
PIN scope e4978894a7f1be62a3a962932c897f002a026458
PIN recovery 7bb4739f467331ebaf28983a88c0452ddd7f082b
PIN grant 79c71ee3861fecf4d39eafa7bbfe4122ec8c1260
PASS_ORIGINAL_NOMINAL_FIXTURE_MISMATCH_REPRODUCED
PASS_ORIGINAL_RECOVERY_CALL_MISSING_REQUIRED_SCOPE
PASS_CORRECTED_CONTROLLER_FIXTURE_GUARD_PREFIX
PASS_CORRECTED_RECOVERY_CALL_BINDING_AND_GUARD_PREFIX
PASS_WRONG_PROJECT_STILL_REFUSED
5/5 PASS; exact guard prefix only, stub grant, no transport, no full suite
witness_sha256=2d4792a4faf3b973d20caf1f67440ac005cfa3550a656383ef8bab9fd601819e
cleanup=trap EXIT
```

## Exact patch experiment (executed)
Only change: correct independent project literal and supply required independent literal to size-recovery caller. No weakening or modification of controller guard. The two test files were fetched as base64 from the pinned candidate and decoded in scratch. The first hand-transcription attempt failed its precondition hash (controller local blob `4e37c9c6f539b02e77f1e528a9a3c23d7b02ca98`); no patch was applied in that attempt. The byte-encoded second transfer matched both expected input blobs; apply/check and compile were then executed. Patch is stored separately as `controller-scope-fixtures.patch` on this evidence-only branch, NOT applied to candidate or main.
```text
BEFORE tests/test_m04_controller.py 4aca563e93969bab07b9b9713072bf7b6648f237
BEFORE tests/test_m04_controller_size_recovery.py b66ce0aeb447189bcefd4687157b1fb298709522
PASS_GIT_APPLY_CHECK_EXACT_TWO_FILES
AFTER tests/test_m04_controller.py 357711f6773cada5f5a484919bb03e4f1174881f
AFTER tests/test_m04_controller_size_recovery.py 0ab6f9ee4f658d631357bc888690640f3dcec368
PASS_EXACT_PATCHED_FILES_PY_COMPILE
patch_sha256=2cd31e9f6f6e99cfa8d814fe4a443305bcef24511bd2ddc900d311a85c43d92f
cleanup=trap EXIT
```
Commands: `git apply --check controller-scope-fixtures.patch`; `git apply controller-scope-fixtures.patch` in isolated scratch only; `PYTHONPYCACHEPREFIX=<scratch>/pycache python3 -I -B -m py_compile tests/test_m04_controller.py tests/test_m04_controller_size_recovery.py`; exit 0. Resulting blobs independently computed on exact connector source and confirmed by local git hash-object. This is patch applicability and syntax, not imported/executed test-suite success.

## Additional PR93 fixture migration inventory (static, nonexhaustive)
Main `750e573d2d42a0fa229253eb722f3e03333820ee`. A directory listing exposed 26 maintained test_m04_* files. Broad parallel source request exceeded tool-call capacity; subsequent targeted reads established these extra affected paths without claiming exhaustive coverage:
- `tests/test_m04_live_owner.py` `af91024a7d34d1575c4e4c9061585596451689e7`: separate synthetic script fixture (lines 42–46); no real pilot executed.
- `tests/test_m04_cache_size_recovery.py` `21013b2d8c70711ef943dba0432f8eaf2670b358`: separate shell-script fixture (lines 110–138).
- `tests/test_m04_controller_size_recovery.py` `b66ce0aeb447189bcefd4687157b1fb298709522`: inherits cache-size process fixture; also direct missing scope fixed by proposed patch.
- `tests/test_m04_transport_boundaries.py` `9403c5426c54dcf934203cf04a8487764fc3e7a4`: inherits GhGetTests.executable; child/STOP semantics must be preserved in migration.
- `tests/test_m04_head_drift_latch.py` `98a717808ab0bd05e9416b3044074dfe0f35ab75`: inherits ControllerTests and modifies scratch fixture script for local Git drift; not solved by fixed JSON prototype.
- `tests/test_m04_projection_controller.py` `c866f6f65bff21f01abed3d7513b81d9db1de047`: inherits ControllerTests.
Together with controller and github-reader tests, at least eight modules are implicated by fixture migration, not merely two. No separate suite count or runtime verdict inferred from static dependency scan.

## Scope and next action
No candidate/main/test source mutation remotely, no PR merge/rebase, no ETAT change. Old chat physical cessation UNKNOWN; evidence-only patch allows nonoverlapping preparation without claiming handoff. No runtime, real credential, real project, Oracle, Quant, external cost, new permission or STOP change. No independent review claimed.
After ownership/effect reconciliation, use pinned patch for two scope fixture repairs, migrate native executable fixtures preserving each original assertion (including child/STOP/drift/recovery semantics), then execute maintained suites on an exact combined checkout. The fixed-JSON prototype is not a full replacement for those process fixtures. Preserve `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`.
