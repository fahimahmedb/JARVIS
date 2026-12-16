# M01 receipt — fail closed on unreadable systemd drop-ins

- Lot: M01-SYSTEMD-DROPIN-READ-FAIL-CLOSED-20261216
- Date: 2026-12-16
- Status: PASS scoped source-slice / PARK full helper self-test and review.
- Parent: PR #114, branch `m01/systemd-install-also-dropin-guard-20261216`, exact commit `de1d8d61341b4c1acd170747372fac28f4c0b7bc`.
- Branch: `m01/systemd-dropin-read-fail-closed-20261216`.

## Finding

The original helper blob `721027fdc9f81e75dcc0ea79833cd758163cc41b` had three fail-open paths:
- `unit_dropins` swallowed directory enumeration and path-resolution errors.
- `install_also_values` converted `OSError` and `UnicodeError` into an empty list.
- `resolve_unit` swallowed path-resolution errors.

A restricted checker identity could therefore interpret a root-owned, unreadable drop-in as absent, while systemd invoked with sufficient read authority could still consume its `[Install] Also=` value.

## Reproduction

On systemd 257.9-1~deb13u1, a root-owned synthetic drop-in directory with mode 000 was invisible to the original source-slice run as UID nobody; the checker returned `DROPIN_COUNT=0`. Running `systemctl --root` as root against the same temporary root created the Quant enablement symlink.

A second fixture kept the directory readable but set `override.conf` to mode 000. The original source-slice found the file but returned `ALSO_VALUES=[]`; `systemctl --root` as root again created the Quant enablement symlink.

The source-slice copied the exact `unit_dropins` and `install_also_values` implementations from the pinned original blob. The fixtures contained no symlinks, so path resolution was intentionally trivial in this reproduction.

## Minimal correction

Corrected helper blob: `da1aea3c7906587d6f2872e7fd963a47059201c6`.

- Missing paths are skipped only on `FileNotFoundError`.
- Permission, decoding, and symlink/path-resolution errors propagate instead of being treated as an empty dependency graph.
- `--check` returns exit 2 and a diagnostic on inspection errors; exit 1 is reserved for a successfully inspected graph with no target path.
- Two mocked unreadable-directory/file assertions were added to the helper's `--self-test`.

## Verification and limits

A local source-slice harness on Python 3.13.5 passed 4/4: unreadable directory exit 2, unreadable file exit 2, readable target-positive exit 0, and readable safe-negative exit 1. `py_compile` passed for that local source-slice harness.

The complete corrected helper `--self-test` (13 cases) was not executed in this lot. The existing PR #114 11/11 result is reused without replay, not upgraded to 13/13.

No live Oracle host, installed unit, live systemd manager, Quant service/process, network, runtime, credential, token, secret, permission, STOP, deployment, merge, or activation was touched. No additional cost. This is a DEV/fixture checker correction, not production enforcement or host qualification.

Decision: `PASS_SCOPE_M01_UNREADABLE_SYSTEMD_DROPIN_FAIL_CLOSED_SOURCE_SLICE` / `PARK_FULL_HELPER_SELF_TEST_AND_PR114_REVIEW`.
