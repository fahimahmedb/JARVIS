# M01 receipt — repair gate must not reactivate Quant

- Lot: M01-REPAIR-NO-QUANT-REACTIVATION-20261216
- Status: PASS scoped source-slice / PARK exact full-file execution.
- Parent: PR #110, exact head `bf8700dd294a21607f097d2582e10ad04cd87556`, itself based on PR #105 head `314c0503f2227571432f6c7f342ab8c9efc0fd82`.
- Branch: `m01/oracle-repair-no-quant-reactivation-20261216`.

## Finding

The original `deploy/oracle_m01_repair.sh` blob `cfdbb0ccec6bb735aeefd1609da2814c05a949ed` installed an EXIT trap. When `WAS_ACTIVE=1`, `restore_timer()` executed `sudo -n systemctl start "$TIMER"` and then queried `is-active`. This can reactivate `quant-research-worker-v2.timer` after the repair path exits, without a new OWNER decision.

A temporary source-slice reproduction with fake `sudo` and `systemctl` emitted `QUANT_TIMER_RESTORED` and logged the start command. No real command or service was invoked.

## Minimal correction

Corrected source blob: `65f17d19403439826d592f718d1c622aad336bb7`.

- Removed `WAS_ACTIVE`, `restore_timer`, the EXIT restoration trap, and the stop/start path.
- Added a read-only preflight over the four Quant worker units using only `systemctl show -p ActiveState --value`.
- Exact `inactive` is required. Active, failed, empty, or unreadable state returns a controlled BLOCK (exit 2).
- The script's existing model-service checks and the rest of the repair pipeline were not executed or qualified.
- The maintained regression `tests/test_m01_repair_no_quant_reactivation.sh` was added (blob `fbc3eb41f22f50f9c9a96d6669e82ddddbf0c0a1`).

## Verification and limits

The exact patched helper marker block was exercised with a fake `systemctl`: all-inactive nominal (four `show` calls only), active timer, failed service, failed state read, and absence of mutation. Result 5/5 source-slice assertions PASS.

The complete corrected source file and maintained test were not executed byte-for-byte in the local container. A reconstructed full-file copy had a Git blob mismatch and is not accepted as exact-source evidence. Full-file `bash -n` and the maintained regression against a matching checkout remain PARK.

No Oracle host, SSH, live systemd manager, service, timer, model call, claim, permission, token, credential, deployment, merge, or activation was touched. No lock against concurrent external activation is claimed. Oracle/Quant runtime state remains UNKNOWN; no additional cost.

Decision: `PASS_SCOPE_M01_REPAIR_NO_QUANT_REACTIVATION_SOURCE_SLICE_5_5` / `PARK_FULL_SOURCE_BASH_N_AND_MAINTAINED_TEST_ON_EXACT_BLOB`.
