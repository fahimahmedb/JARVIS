# M01 — systemd Install/Also alias drop-in guard

Date: 2026-12-16

**Status:** `FINDING_SYSTEMD_INTERMEDIATE_ALIAS_DROPIN_BYPASS` / `FINDING_SYMLINKED_DROPIN_DIRECTORY_FALSE_POSITIVE` / `PASS_SCOPE_M01_ALIAS_DROPIN_GUARD` / `PARK_PR115_REVIEW_AND_PR101_RUNTIME_ADMISSION`

## Exact subject and lineage

- Parent: prior PR #115 branch HEAD `0bad3b481be4df44522eec90c9b2e4651ae3216e`.
- Base helper blob: `721027fdc9f81e75dcc0ea79833cd758163cc41b`.
- Corrected helper blob: `4cd9473aedd25b2577fb3869e45054e106c1181c`.
- Published reproducer blob: `eedb862aa9a34f958b9256489d16947845595c26`.
- Test log blob: `a305d56b6f0071546001ff979f36d23a319fe857`.
- Branch: `m01/systemd-install-also-intermediate-alias-guard-20261216`.

## Finding 1 — intermediate alias

The prior graph checker inspected drop-ins for the requested unit name and the final resolved unit name only. A multi-hop unit alias can have an applicable `.service.d` drop-in attached to an intermediate alias name. The checker missed an `Install/Also` edge that systemd applies during enablement.

Synthetic chain: `alias-one.service -> alias-two.service -> telemetry.service`; `alias-two.service.d/10-install.conf` declares `Also=quant-local-model.service`; JARVIS references `alias-one.service`.

Correction: enumerate every unit filename in the symlink alias chain and scan each corresponding drop-in directory. Unresolvable or unsafe chains fail closed.

## Finding 2 — symlinked drop-in directory false positive

A second challenge showed that the helper followed a symlinked `.service.d` directory, while systemd 257.9 did not load it in either `/etc/systemd/system` or `/usr/lib/systemd/system` fixtures. The helper returned true while `systemctl --root enable` created no Quant wants link.

Minimal correction: skip a symlinked drop-in directory; continue resolving symlinked `.conf` files inside a real drop-in directory. The prior PR #114 symlinked-`.conf` positive case is reused without replay.

## Test actually executed

Environment: Linux scratch container, CPython 3.13.5, systemd 257.9-1~deb13u1.

Exact published reproducer was fetched from this branch and copied byte-for-byte to `/tmp/REPRODUCER.py`; its Git hash-object matched the GitHub blob.

Commands:
- `python3 /tmp/REPRODUCER.py`
- `python3 -m py_compile /tmp/REPRODUCER.py`

Results: 4/4 targeted cases PASS — intermediate alias positive, direct alias positive, unrelated intermediate alias negative, and symlinked drop-in directory negative. The symlinked-directory pre-fix false positive was reproduced; after correction both the helper and systemd reported no Quant pull-in. Earlier relative-alias-escape and reverse-alias negative controls remain `NO_CHANGE_REQUIRED`.

The full updated helper `--dropin-only` suite was not executed; PR #114's prior 11 cases are reused, not replayed. The exact updated helper's full self-test remains unexecuted.

## Limits and decision

This is test-harness coverage only. It does not show that either alias/drop-in shape exists on Oracle. Host unit paths, installed symlink chains, runtime generators, actual drop-ins, service state and Oracle availability remain `UNKNOWN`. PR #101 main unit still contains `Requires=quant-local-model.service`; do not install, enable, start, merge or activate it without the applicable OWNER admission.

No live systemd manager, service, timer, Oracle, Quant, process, network, token, credential, permission, quota, STOP, deployment or activation was touched. No additional cost.
