# M04 DEV — scope fixture compatibility, independent relay

**Verdict:** `PASS_SCOPE_STATIC_M04_FIXTURE_COMPATIBILITY` / `PARK_FULL_PACKAGE_TESTS_AND_INTEGRATION` / `NO_REAL_ADMISSION`.

## Exact subjects and ownership

- Main observed `750e573d2d42a0fa229253eb722f3e03333820ee`, ETAT blob `4b344313e07b6df5be135bc492f6c2196671c619`. Compared with original branch base `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`: main 17 commits ahead, only ETAT.md changed.
- Existing candidate `m04/controller-m03-project-binding-20261216` at `5ae667f920f9b87b2d24045b61520e4eb854ec7d`; existing receipt blob `1c99ad518d92404ac68631d6b9a8078bc75ca69f`. The previous 11-case isolated witness and exact syntax check are reused, not rerun or attributed to this relay. Former chat activity is UNKNOWN, no quiescence claim.
- This relay uses a distinct branch from the pinned candidate, no changes to original branch, main, ETAT, role authority, permissions, controller product code, live routes or admission.

## Defects established before correction

At the candidate SHA:
1. `tests/test_m04_controller.py` blob `4aca563e93969bab07b9b9713072bf7b6648f237` line 32 supplies independent nominal project literal `fixture`; its reused GitHubReaderTests grant is `synthetic-p` (blob `a9bc739cba5fba73f6582f46c9c63b0e000487d9`, line 35). The actual controller compares the project values (blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, lines 34–36). The nominal fixture is therefore inconsistent. The projection and head-drift tests inherit this fixture.
2. `tests/test_m04_controller_size_recovery.py` blob `b66ce0aeb447189bcefd4687157b1fb298709522` line 30 calls the controller without its new required keyword `m03_scope`.
3. `tests/test_m04_mission_budget.py` blob `d121edabb9377af46eea9ad3a157428781b7ae31` lines 94–96 and 106 likewise omit the required keyword. Its independent grant literal is `synthetic-p` (line 40).

These are static source findings, not failures from an executed full package suite.

## Minimal fixture-only correction

All three nominal fixtures now supply a literal `["fixture-root","synthetic-p"]`, independent of the grant object. No negative cases, assertions, budgets, or product guard changed.

| File | Commit | Resulting blob |
|---|---|---|
| tests/test_m04_controller.py | 6649d173ad95738105b6e05943f6973b1ea15b4e | 357711f6773cada5f5a484919bb03e4f1174881f |
| tests/test_m04_controller_size_recovery.py | 7547ba00342eab052b7393a93cb36fe0212e4f7c | eba7bd5ff5f435ce9981d518fa1b503cf8bb5331 |
| tests/test_m04_mission_budget.py | d6c60ed65a39f521135bacfe16dd94e6f98ea59a | 9faf73a2296495c1a03f569c1b7bc83d62b0b526 |

GitHub compare from original candidate to fixture-only head `d6c60ed65a39f521135bacfe16dd94e6f98ea59a`: exactly three files, 3 additions/1 deletion, three commits. Re-read all six pre/post file blobs and verified byte-exact expected string replacements; controller source unchanged `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, reused grant source unchanged `a9bc739cba5fba73f6582f46c9c63b0e000487d9`. Projection controller `c866f6f65bff21f01abed3d7513b81d9db1de047` and head-drift latch `98a717808ab0bd05e9416b3044074dfe0f35ab75` unchanged; both inherit corrected options.

Static inventory at the fixture-only head: 21 scoped maintained M04 test files read, five have matching controller/scope identifiers (the three edited suites plus projection controller and head-drift latch), 16 do not. This is a textual inventory, not an exhaustive runtime call graph. Five other test files outside this inventory (live_owner, native_worker, hermes_bridge, transport_boundaries, github_reader) were excluded; github_reader grant identity alone was checked separately. No claim about arbitrary aliases or other roles' consumers.

## Executed independent evidence

Local isolated scratch, CPython 3.13.5, standard library only. Command `python3 -I -B witness.py`; captured terminal reaches final marker. The witness uses the exact signature excerpt with an empty body, AST and `inspect.signature.bind`, plus literal comparisons. It does NOT import the actual JARVIS package or call the controller body. Three RED findings and three GREEN binding/literal checks, six scoped checks; not six product tests. The shell pipeline completed and the complete printed terminal was retained; no standalone interpreter exit-code capture claimed.

- [witness.py](witness.py) Git blob `d9b487674c6c41afaca6d0a5347ddbadbfb346ef`, SHA-256 `aab246a75544059dd2c8cf2a1f207445cccd454ab740e5ef8927a2ee38566c34`.
- [terminal.log](terminal.log) Git blob `966b87b210b170c0ba8617992e0dc30df6098deb`, SHA-256 `0c478efb8de8eed7f5cbf70e86db5d8539b68703eabc19348c8eaa50d1660528`.
- Both published blob IDs match git hash-object of local files exactly.

## Remaining limits / next action

No complete checkout in this chat scratch, so maintained controller, controller_size_recovery, mission_budget, projection_controller and head_drift_latch suites remain NON_EXECUTED on this candidate. No independent review, merge, rebase or promotion. Reconcile this test-only delta with the original M04 candidate before the five suites are actually run on an authorized exact checkout; preserve original negative tests. The scoped correction is available for reuse and should not be duplicated.

T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION and BLOCK_M04_SOURCE_READER_COMPATIBILITY remain untouched. No native test, live project access, model, transport, service, Oracle, Quant, credential, privilege, STOP, cost, activation or real integration executed or changed.
