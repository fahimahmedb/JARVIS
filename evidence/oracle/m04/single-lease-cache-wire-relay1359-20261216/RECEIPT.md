# M04 — single existing lease / cache / wire / binder CAS — DEV_SYNTHETIC
Date: 2026-12-16. Relais M04 13:59 CET; cessation physique ancien fil UNKNOWN. Scratch indépendant, aucune opération concurrente interrompue.

## Disposition
PASS_SCOPE_M04_SINGLE_LEASE_CACHE_WIRE_16_OF_16 / PASS_SCOPE_SINGLE_CLAIM_DOCSTRING_RECONCILIATION / REUSE_EXISTING_TEST_ONLY_CORRECTIONS / PARK_NATIVE_REGISTRY_CYCLE_AND_COMBINED_PACKAGE / NO_PROMOTION.

## Identity and reuse
Main checked before and after lot: ac0f098d81e931ec647296857dd318aac7a87965; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Candidate base b711a1e058d23dd4bea56aad767bfe472f56ce06, tree cfe9cf7f6e9d67f1c1d67830aa529eb617dca0c5, source branch unchanged at readback. Prior 14 reader + 8 consumer + 15 unchanged recovery + 1 corrected recovery methods: 38 distinct passing methods, not one full-suite run. Earlier composition 46/46 and lease witness 5/5 not rerun. The 25 projection rows are not extra test methods.
Compare cache source aa9efd3e03d226e6ff78ee88270ecd0d8b41492b to b711a1e058d23dd4bea56aad767bfe472f56ce06: 18 ahead, 0 behind, 15 evidence files and exactly 3 modified tests; product reader/controller/binder blobs unchanged. The original three test blobs match main and single-claim base b4c5439e80d24cf275572865b45d49ea4310e940; corrected blobs inherited here:
- tests/test_m04_controller_size_recovery.py b66ce0aeb447189bcefd4687157b1fb298709522 -> 65605da29e03648c6dc5775c210325faf962ce31
- tests/test_m04_mission_budget.py d121edabb9377af46eea9ad3a157428781b7ae31 -> 7c2f522dad29ba7aa74f07b54816f2c66f6ae93c
- tests/test_m04_projection_controller.py c866f6f65bff21f01abed3d7513b81d9db1de047 -> a98b2df4a4f84367f0e97fc4d358eeb48ceea913.
These fixture/budget tests belong to the cache + CAS candidate, not an isolated patch to main (main reader and binder differ).

## Real execution
Optional Mac, private scratch mode 0700, Python 3.13.7; env -i, scratch HOME/TMPDIR, no real token; local synthetic Git with protocol.allow=never and hooks disabled. Materialization: PID 6908, exit 0, 11/11 exact Git blob hashes. Witness: PID 6926, exit 0, wrapper 2.243 s, `python3 -I -S -B witness.py`. Exact modules from b711a1e058d23dd4bea56aad767bfe472f56ce06 except core and supervisor from M03 bridge 5265c8c3e520ba7b9d5639aeebe05503b97afee4. Pins:
| Path | Git blob |
|---|---|
| jarvis/__init__.py | 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51 |
| jarvis/core.py | 8d94f837c7c40f39e9478fda6715012883c5c6fe |
| jarvis/supervisor.py | 1abc6f00e0433c47b7ce999c20a2a374989b14cb |
| jarvis/model.py | 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4 |
| jarvis/memory.py | 74fe8113f3512d58450d3342d33ed8cdaebd8d56 |
| jarvis/github_document.py | 2f217d42895268b0c5db85541fe0c1342349d387 |
| jarvis/hermes_document.py | c23e7d688a330862a7617a2e52765e6b1a83c19a |
| jarvis/m04_controller.py (executed) | b0c5134c6f6ba021173e894953e874b3056a29ab |
| tests/test_m04_projection_controller.py | a98b2df4a4f84367f0e97fc4d358eeb48ceea913 |
| tests/test_m04_github_reader.py | 2ef949d8ada1b226f8c357cbaad5feada4faac18 |
| tests/test_m04_controller.py | 43f6e9932978bd11615ab3aac63110edcd11d27c |

Actual Store SQLite and Supervisor.admit_next; one explicit claim then Store.scope_for_lease on that same lease, not Supervisor.cycle. Real M04 controller, reader, projection and binder code; only GhReadOnlyGet replaced by local Git API fixture, and existing single-thread NativeDouble models registry CAS. One cold find_many wire matches local Git oracle (5 GET calls), one warm page matches (2 HEAD only); no second LEASED event; synthetic STOP invalidates callback and controller; no GET after STOP, escaped handler refuses, registry entry and private scope cleaned, fixture Git unchanged; STOP stays set in scratch until cleanup. 16 assertions PASS. No real gh executable, HTTP, Hermes native registry, model, cycle, real project or credential.

## Minimal correction
Cache controller retained stale docstring advising supervisor.claim_document_scope(grant). Consumed accepted single-existing-lease contract b4c5439e80d24cf275572865b45d49ea4310e940, blob de0d668b85daef6db8ce9d16c974874a0a70fe00. Transplanted only exact accepted function docstring, no logic. Reconcile PID 7033 exit 0: AST identical except target docstring, cache flag preserved, compile PASS. Corrected controller blob 9d1e9bd4fe39be6a7fac0cf6a6d4a2e1a5f27561; witness ran original b0c5134..., not a new execution of corrected blob. No replay of 16 assertions.

## Exact artifact custody
Each artifact uploaded in base64 and resulting remote Git blob matched local Git SHA-1.
| Artifact | Git blob | SHA256 |
|---|---|---|
| materialize.py | 77117afb3ea41a901a93c6778396f1abaf804ca7 | ee51716e03bfbd6cb5222d9de842278b3e8c1b87c401fdcc6b5a92e63a41d5ab |
| materialize.log | b30fd6c80e941c59445456ead347f0c5fd285b20 | c7097dbcbdf2766376a1dae81579077cd30e92f5938b5e6d66d720c255c109f1 |
| witness.py | e0318c4a6b556bf0b8252169a4c244b65b211df1 | a2d0be9efabceeb14fbc9235202169f0d8a8c85d796cce8caa8d19fa1740400e |
| terminal.log | dcf290d81c61784674de7444791653756cd6aff9 | 122978682a2773f8c7ffa25bdf8fde4b6507858b20cf8f4742d0a83fc8f97e69 |
| reconcile.py | 3196c52b5d50a85c0bffb788c10065976969adbb | 5b6ab39eede29e755f4719cf5de62ea5e3d4d99f6dbd27086b8dc1119b7f447a |
| reconcile.log | dcc3a82a8a9a85b3d9145f36101ee673f0c6d09a | b9bf71aa3be82a4b1dcde1b49922e9114297f34463599d3f4459f0b964b6c08d |
| controller-docstring.patch | 1e54418022e765b847673c7069aeb34b748677e6 | 3b4b61fcb3ac87835ee8c645c050d5d812b05edf63e8c6acc44fca478e169dcb |

## Limits and next step
No integration, merge, rebase or promotion; no change to main, ETAT, PR93, permissions, real STOP, service, runtime, Oracle, Quant, external project, cost or installation. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; BLOCK_M04_SOURCE_READER_COMPATIBILITY and BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE unchanged. Actual M03 cycle wiring and origin/version remain M03 scope. Actual native registry CAS and integrated package remain unqualified; independent reviewer still required. Next independent M04 lot: consume current candidate exact fixture corrections in a discriminating native-registry-compatible isolated test only if admitted, or reconcile package dependency/test inventory without replaying prior results. No real credential handoff.
