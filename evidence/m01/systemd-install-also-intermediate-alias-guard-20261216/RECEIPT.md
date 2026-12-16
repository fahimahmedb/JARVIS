# M01 — systemd Install/Also intermediate-alias drop-in guard

Date: 2026-12-16

**Status:** `FINDING_SYSTEMD_INTERMEDIATE_ALIAS_DROPIN_BYPASS` / `PASS_SCOPE_M01_INTERMEDIATE_ALIAS_DROPIN_GUARD` / `PARK_PR115_REVIEW_AND_PR101_RUNTIME_ADMISSION`

## Exact subject and lineage

- Parent: PR #114 exact HEAD `de1d8d61341b4c1acd170747372fac28f4c0b7bc`, branch `m01/systemd-install-also-dropin-guard-20261216`.
- Base helper blob: `721027fdc9f81e75dcc0ea79833cd758163cc41b`.
- Corrected helper blob: `4ac93722077bcb879fa3446492538cb4ed6322fb`.
- Published reproducer blob: `574288ceabc113c6641519eaad46d53d206e06bb`, Git hash-object match verified; SHA-256 `0ca8e5bf2db06209a02f01cbd122cd2a303fdcbd71560cdda79ec5dee41b9c20`.
- Test log blob: `b266a71c41f40e0b32bf1ac5b27d54d282f3b192`.
- Isolated follow-up branch: `m01/systemd-install-also-intermediate-alias-guard-20261216`.

## Finding

The prior graph checker inspected drop-ins for the requested unit name and the final resolved unit name only. A multi-hop unit alias can have an applicable `.service.d` drop-in attached to an intermediate alias name. The checker therefore missed an `Install/Also` edge that systemd applies during enablement.

Synthetic chain: `alias-one.service -> alias-two.service -> telemetry.service`; the `alias-two.service.d/10-install.conf` drop-in declares `Also=quant-local-model.service`; the JARVIS fixture references `alias-one.service`.

## Test actually executed

Environment: Linux scratch container, CPython 3.13.5, systemd 257.9-1~deb13u1.

Exact published reproducer was fetched from the new branch and copied byte-for-byte to `/tmp/REPRODUCER.py`; `git hash-object /tmp/REPRODUCER.py` matched its GitHub blob.

Commands:
- `python3 /tmp/REPRODUCER.py`
- `python3 -m py_compile /tmp/REPRODUCER.py`

Results:
- Before correction, the source-derived base algorithm returned `False` for the intermediate-alias path while `systemctl --root enable` created the Quant wants link.
- The published corrected reproducer returned `True` for the intermediate-alias path.
- Direct-alias positive control: guard `True`, systemctl root enable pulls Quant.
- Unrelated intermediate-alias negative control: guard `False`, systemctl root enable does not pull Quant.
- Additional path-escape challenge: a relative alias symlink escaping the temporary root was ignored by systemd (`systemctl --root enable` exit 0 with an auxiliary-unit warning); no Quant wants link was created. Guard returned `False`; `NO_CHANGE_REQUIRED`.
- Reproducer execution: 3/3 targeted cases PASS; Python compilation PASS.
- All systemctl operations used temporary roots only. No live systemd manager was contacted and no service was started.

- Additional reverse-alias negative control: `alias-two.service` points to the same final unit but is not in the requested `alias-one.service` chain. systemd did not apply the reverse alias drop-in; it created the telemetry wants link but no Quant wants link. Guard `False`; `NO_CHANGE_REQUIRED`.

## Minimal correction

The checker now enumerates every unit filename in the symlink alias chain and scans each corresponding drop-in directory. If the chain cannot be completely resolved within the fixture root, it fails closed. Three corresponding regression cases were added to the helper's `--self-test`.

The existing PR #114 11-case result is reused, not replayed. The full updated helper `--dropin-only` suite was not executed in this lot; the three targeted cases in the exact published reproducer were executed.

## Limits and decision

This is a test-harness coverage finding only. It does not show that Oracle has such an alias or drop-in. Host unit paths, installed symlink chains, runtime generators, actual drop-ins, service state and Oracle availability remain `UNKNOWN`. PR #101 remains OPEN/DRAFT and its main-branch unit still contains `Requires=quant-local-model.service`; do not install, enable, start, merge or activate it without the applicable OWNER admission.

No production unit, timer, service, live manager, Oracle, Quant, process, network, token, credential, permission, quota, STOP, deployment or activation was touched. No additional cost.
