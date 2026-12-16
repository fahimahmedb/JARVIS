# M01 — systemd drop-in pull-in policy gap

Date: 2026-12-16

**Status:** `FINDING_SYSTEMD_DROPIN_PULL_IN_BYPASS` / `PASS_SCOPE_M01_SYNTHETIC_DROPIN_CHALLENGE` / `PARK_PR101_POLICY_EXPANSION_AND_HOST_INSPECTION`

## Exact subject and lineage

- PR #101 remains OPEN/DRAFT, branch `m01/systemd-requisite-guard-20261216`, exact HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- Candidate service: `deploy/systemd/jarvis-oracle.service`, blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`.
- Isolated follow-up branch: `m01/systemd-dropin-policy-gap-20261216`, created from that exact PR #101 HEAD.
- Test: `evidence/oracle/m01/systemd-requisite-guard-20261216/test_systemd_dropin_policy_gap.sh`, blob `a736be90f320516ba503e0a03aa54ef5f52d8d0a`, SHA-256 `c3bbdcff1ed237d6693d5f254700b5b1e33995e72882c86ea422566b0d1418f7`.
- Log: `evidence/m01/systemd-dropin-policy-gap-20261216/TEST.log`, blob `e06c582546169576672876c8840a6b816c309304`, SHA-256 `dbdd93103430b5a87bf19201417174a2c95b60b56a6558a300f575726edafe4c`.

## Test actually executed

Environment: Linux scratch container, Bash 5.2.37, systemd 257 (257.9-1~deb13u1). `bash -n` passed. The final published test blob was re-read and its Git blob matches the locally executed bytes.

1. The exact PR #101 candidate main file passes the targeted main-file pull-in scan: no `Requires/Wants/BindsTo/Upholds=quant-local-model.service` in that file.
2. A direct `Requires=quant-local-model.service` inserted into the main file is detected by the matcher.
3. A synthetic candidate-shaped main unit with only a non-Quant `Requisite=telemetry.service` verifies successfully without a drop-in.
4. Adding `jarvis-oracle.service.d/override.conf` with `[Unit] Requires=quant-local-model.service` leaves the main-file-only matcher at PASS.
5. `systemd-analyze verify` then fails with the expected `Unit quant-local-model.service not found.` error. This demonstrates that systemd has loaded the drop-in and recognized its dependency.
6. Adding a synthetic `quant-local-model.service` makes verification pass.

No `systemctl`, live manager, service start, lifecycle transition, Oracle host, Quant service, model, runtime, network, token, permission, or STOP action occurred. All files were in a temporary scratch directory.

## Finding and interpretation

The PR #101 policy test reads the candidate service file itself. A valid systemd drop-in can add a pull-in directive outside that file. The synthetic test shows the main-file-only matcher can return PASS while systemd's effective unit configuration includes a Quant `Requires=`.

This is a test-scope finding, not evidence that an Oracle host actually has such a drop-in. Actual `/etc/systemd/system`, `/run/systemd/system`, vendor drop-in directories, symlink trees, permissions, and live unit composition on Oracle remain UNKNOWN.

The test does not execute a start transaction and does not qualify the actual host's effective unit. It demonstrates that a source-file-only check cannot establish the complete effective policy where drop-ins may exist.

## Challenge and publication correction

Two early published versions differed from the locally tested bytes (one comment mismatch, then an over-escaped sed pattern). Both were detected by blob comparison before relying on them. The final file was corrected, re-read from GitHub, and its blob `a736be90f320516ba503e0a03aa54ef5f52d8d0a` matches the locally executed file. No result from the superseded versions is used.

## Decision and limits

Keep this as an isolated DEV test finding. Next safe correction would be a separate policy-test design that resolves the effective unit composition, including the applicable drop-in search paths, before making any claim about activation safety. Actual host inspection still requires the applicable OWNER admission; no host command is authorized by this receipt.

No unit, timer, service, PR #101 branch, main code, Oracle, Quant, process, credential, token, permission, quota, STOP, deployment, merge, or activation was changed. No additional cost.

Decision: `PASS_SCOPE_M01_SYNTHETIC_DROPIN_CHALLENGE` / `PARK_PR101_POLICY_EXPANSION_AND_HOST_INSPECTION`.
