# M04 — recovery and drift regression — DEV_SYNTHETIC
Date: 2026-12-16. Relay M04. Ancien fil: cessation UNKNOWN; travail isolé uniquement.
Prior lot: be7e5850a254c9e2112cb8aebb946f5e31ee2be6. Product candidate: aa9efd3e03d226e6ff78ee88270ecd0d8b41492b. Canonical main observed at start: ac0f098d81e931ec647296857dd318aac7a87965.

## Executed
Mac authorized optional resource, fresh private scratch, macOS 12.7.6 x86_64, Python 3.13.7; env -i, scratch HOME/TMPDIR, local synthetic Git and synthetic executable only. Materialized 14 exact Git blobs, verified 14/14 (pins in materialize_recovery.py). No real project, credential, external Git transport, native Hermes activation or Oracle/Quant operation.
- run_recovery.py: 16 methods, 15 PASS, 1 FAIL (13 != 15), 0 errors/skipped; 36.477s; exit 1, PID 5170.
- Corrected only tests/test_m04_controller_size_recovery.py (b66ce0aeb447189bcefd4687157b1fb298709522 -> 65605da29e03648c6dc5775c210325faf962ce31; commit 4b6e885ebd0588807bb1b03d2faad345531a1fd3). Product unchanged. Warm search uses two HEAD checks instead of a redundant commit/blob fetch. Assert 13 calls, then verify an additional legitimate warm page read with two HEAD checks, reaching the unchanged cap 15; assert next request refused with no further calls; preserve revocation check.
- run_recovery_fixed.py: only formerly failing method executed; 1 PASS, 0 failures/errors/skips; 2.733s; exit 0, PID 5844. Marker: CONTROLLER_RECOVERY refused=6 page=5 warm_search=2 final_warm_page=2 budget=15 no_extra=PASS.
- No replay of the 15 unchanged passing methods. This is 15 unchanged PASS + 1 corrected PASS, not a simultaneous green 16-test run.

## Primary evidence
- materialize_recovery.py: 26b0494dbcbb7c30846bb4fadce8fd9e4e023d58
- run_recovery.py: 15b79ce0b531ed2b25c091e488c34f5f96f89d86
- run_recovery_fixed.py: 0862d24a0335e12ccbd455e36ba8daf1d805ee55
- recovery-cache-count.patch: 489093b56c746fb5919613303d0999f140b4070d
- recovery-red.log: 8a30deb59890cb0bea53864a4596a0d13180bdb1
- recovery-green.log: a61405f9c2af6df8117e329302444099e4bb7c10
All six uploaded artifacts read back and matched local Git blob and UTF-8 bytes.

## Disposition
PASS_DEV_SCOPED; three lots cover 38 distinct passing test methods (14 reader + 8 consumer + 15 recovery unchanged + 1 recovery corrected), not a full-suite or single-run assertion. 25 consumer rows are not additional test methods.
No main/ETAT, permissions, STOP, real credentials or runtime changes. No promotion or integration. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; BLOCK_M04_SOURCE_READER_COMPATIBILITY and BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE not lifted. M03 actual cycle and M06 native registry integration not established. Independent review and exact reconciliation of three test-only changes with canonical candidates next. Do not replay completed evidence or infer cessation of old chat.
