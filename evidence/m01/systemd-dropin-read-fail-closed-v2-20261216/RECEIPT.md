# M01 receipt — fail closed on unreadable systemd drop-ins (PR115 reconciliation)

- Lot: M01-SYSTEMD-DROPIN-READ-FAIL-CLOSED-V2-20261216
- Status: PASS scoped source-slice / PARK exact full-helper self-test and independent review.
- Parent: PR #115 exact head `7d9a9304d4dbeb8c54e2f1ed241a1f4fe40e1804`.
- Branch: `m01/systemd-dropin-read-fail-closed-v2-20261216`.

## Reconciliation

PR #115 already corrected intermediate alias drop-ins and symlinked `.service.d` directory handling, but its helper blob `4cd9473aedd25b2577fb3869e45054e106c1181c` still:
- swallowed path-resolution and directory-enumeration errors;
- converted unreadable/undecodable `.conf` files to an empty `Also=` list.

The prior restricted-UID/root `systemctl --root` counterexample is reused without replay. PR115's exact source was read and confirmed to retain the same fail-open handlers. This branch is therefore a child of PR115, not a sibling of PR114; it preserves PR115's alias-chain and symlink-directory corrections.

## Minimal correction

Corrected helper blob: `c24d01199b4e40a9521f8e0f29558f5cd44415ad`.

- `resolve_unit` and `unit_dropins` skip only genuinely missing paths; permission and path-resolution errors propagate.
- `unit_dropins` distinguishes a symlinked `.service.d` directory (not loaded by systemd) from symlinked `.conf` files in a real directory (resolved as before).
- `install_also_values` propagates read/decode errors.
- `--check` reports inspection errors and returns exit 2; exit 1 remains a successfully inspected negative graph.
- Two mocked unreadable-path assertions are added to the helper's existing self-test.

## Verification and limits

A local source-slice harness based on the corrected functions passed 6/6: unreadable directory exit 2, unreadable file exit 2, readable target-positive, readable safe-negative, symlinked unit.d directory ignored, and symlinked .conf in a real directory followed. Python compilation of the local source-slice harness passed. The PR115 alias reproducer's 4/4 result is reused without replay.

The exact complete helper `--self-test` (17 cases) and maintained test script were not executed against a byte-for-byte local copy. A reconstructed full-file copy had a Git blob mismatch and is not accepted as exact-source proof. The full test remains PARK.

No Oracle host, installed unit/drop-in, live systemd manager, service, timer, Quant process, network, credential, token, secret, permission, deployment, merge, or activation was touched. No claim is made about Oracle's actual drop-ins or runtime. No additional cost.

Decision: `PASS_SCOPE_M01_SYSTEMD_DROPIN_READ_FAIL_CLOSED_SOURCE_SLICE_6_6` / `PARK_FULL_HELPER_SELF_TEST_AND_PR115_REVIEW`.
