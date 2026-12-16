# M03 — isolated lease/STOP composition and merge rehearsal (2026-12-16)

## Verdict
- PASS_SCOPE_M03_THREE_CANDIDATE_TEXT_RECONCILIATION
- PASS_SCOPE_M03_LEASE_STOP_COMPOSITION_8_OF_8
- FINDING_BRIDGE_LEGACY_RESUME_TEST_INCOMPATIBLE_WITH_PR106
- PARK_M03_CYCLE_INTEGRATION_PENDING_EXACT_CHECKOUT_AND_PACKAGE
- PARK_T7_FULL_ADOPTION_PENDING_LEASE_EXPIRY_AND_PROTECTED_EFFECT_RECONCILIATION
- NO_PROMOTION; no actual STOP changed.

## Reused evidence and exact inputs
Main `ac0f098d81e931ec647296857dd318aac7a87965`; ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`; MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`. Existing Core 32/32 (bridge receipt branch HEAD `ac321a0cddf8eec37d70cc3929c7fd9a1bb9f073`), PR106 Core 24/24 (receipt HEAD `2b5ade1fab4c0e41e72402f6585afbb38eb247ca`), and bridge Supervisor receipts `b2f0d66fd46dac29329e7f384386d55b09b7b285` reused, not rerun. They are separate candidates, not a prior combined test.

| Path | main | bridge `5265c8c3e520ba7b9d5639aeebe05503b97afee4` | PR99 `a1b8c0c180a0661059223985c967eef91091ef9b` | PR106 `146085b8dd14e7615c3d11513d5d74e46ef8b8a1` |
|---|---|---|---|---|
| jarvis/core.py | c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 | 8d94f837c7c40f39e9478fda6715012883c5c6fe | 287a1b9677028362e1f81f05ed6c474952ae3080 | 4d34003bc6218bf993a6ebe2a93743733f6a1cf5 |
| jarvis/supervisor.py | d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea | 1abc6f00e0433c47b7ce999c20a2a374989b14cb | 6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de | d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea |
| tests/test_core.py | 0303c29c02013be95ea3c1a92c299d8961d25855 | fccd5edd90bbccb9e13f99ae159a18be4faf4953 | 0303c29c02013be95ea3c1a92c299d8961d25855 | 57cc43a41a8cb89f79dcac57ae86bfb9c5503cbe |
| tests/test_supervisor.py | 8ff2f7673efe28be32c85a1069fddba304b82c66 | 5ee95fe0075f900a2ac626f638e7cb4040e69608 | 5de086d0a2a88b1ff8a2855fd8d571ed348b704e | 8ff2f7673efe28be32c85a1069fddba304b82c66 |

## Lot A — executed textual rehearsal, no source changes
Read all 16 exact file snapshots via authorized GitHub connector. Deterministic LCS line-diff from main, reconstruct each candidate from its own hunks: 12/12 roundtrips exactly equal to fetched content. Cross-candidate intervals compared. This is a main-relative textual rehearsal, not git merge or complete ancestry reconciliation.
- core.py: bridge adds dataclass import, LeaseScope and scope_for_lease; PR99 adds validate_escalation and changes submit; PR106 changes stop. One same-offset insertion conflict at main line 49 (0-based offset 48): LeaseScope class vs validate_escalation function. Both are separate top-level definitions; retain both in a future admitted checkout. No shared changed method body.
- supervisor.py: bridge changes memory import and adds claim_document_scope; PR99 changes admit_next. No interval collision; in-memory concatenation 153 lines, original 118.
- tests/test_core.py: bridge changes import and adds eight scope tests; PR106 changes two STOP tests. No interval collision; in-memory concatenation 432 lines, original 340. Semantic conflict below means a text-only combination is insufficient.
- tests/test_supervisor.py: bridge and PR99 append distinct test methods at the same main offset 166 (before module ending). Preserve both groups and the prior API test-only correction in a future admitted checkout.
The four main files and candidate pins above remained unchanged during this rehearsal. PR99's trusted request A provenance remains unresolved; no T8 adoption.

## Lot B — executed combined source-slice witness
Local mode-0700 scratch; private HOME/TMPDIR; clean environment; Python -I -S -B, 30-second timeout, CPython 3.13.5 / SQLite 3.46.1. All DBs are :memory:, seeded with synthetic rows only. Ten normalized source slices verified by length/FNV-1a against connector-extracted strings before execution; SHA-256 printed per slice. Whole local witness Git blob equals uploaded blob `32d402fa1ed964a1be3bb88b0b6129dd6ee705c8`, SHA-256 `71b0b70b1cfcf5731ba9bf178e56db2c9602ecc77db7fdaf8c84930950ced5fb`. Local terminal Git blob equals uploaded `f3c63b390354635564c761e527073dd4b25212e8`, SHA-256 `5eaa252f7e3b86afdeddfd389aeb2fbfbb5871cb14c0a0142864ae3f16fcae2c`. FNV is a transcription check, not a cryptographic proof of the complete source files. Source slices plus harness are archived in witness.py.
- Launcher first failed exit 127 (wrong Python executable); then source transcription check failed before tests (events.task_id nullability). Corrected path and exact schema line; all ten checks then matched. Final terminal 8/8 PASS, 0 failures, 0 errors, 0.012s, exit 0.
- Legacy STOP requeues same task; old scope remains revoked.
- PR106 STOP/RESUME refuses re-claim of same task, records BLOCK/STOP_EFFECT_OUTCOME_UNKNOWN, increments generation, clears owner/expiry, refuses stale scope.
- Minimal corrected test expectation: a genuinely new synthetic task ID can get a new valid scope, while the old task remains BLOCK and old scope false. Do not weaken quarantine.
- Project STOP preserves another already active project's scope.
- Global STOP revokes both old scopes and does not execute during STOP; a pending distinct task can be claimed after synthetic RESUME.
- Injected event failure rolls back STOP, generation and event atomically; the earlier active scope remains valid.
- Negative residual witness: unchanged claim expiry reclaims same task with new generation; T7 protected-effect recovery remains PARK.
- SQLite integrity OK and no FK violations in the dedicated integrity case.

## Limits and next step
Actual scope/claim/stop/tx/event/active source slices, not full product package, not actual Supervisor.cycle, not native M04 or external effect, not independent review. The previous chat's physical activity remains UNKNOWN; no shared source changed, no exclusive takeover claimed. Both PRs remain draft; no merge/rebase, service, runtime, model, Oracle, Quant, real project, credential, permission, cost, deployment, actual STOP or activation touched. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK unchanged. T4/T5/T7/T11 adoption remain PARK. No new queue or registry.
Next: on exact admitted checkout, resolve only the two same-offset textual collisions and the one bridge test assumption (plus existing Supervisor fixture API correction), keep PR99 provenance and T7 expiry gates, then run combined maintained tests. Real cycle callsite must pass the already held lease once (same owner/generation), not claim a second lease. Trusted grant/request origin and objective_version and runtime thread model remain independent unresolved gates. Do not infer native admission from this receipt.
