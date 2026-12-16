# Receipt — transverse systemd .requires symlink pull-in challenge

Date: 2026-12-16  
Base: `main@f9a792a5ac00c070567f9a5b0931697c4ddd90b5`  
Branch: `support/transverse-m01-systemd-requires-symlink-challenge-20261216`  
Scope: evidence-only challenge of PR101/PR113 policy-test coverage; no unit or product patch.

## Verdict

`FINDING_SYSTEMD_REQUIRES_DIRECTORY_SYMLINK_PULL_IN_BYPASS`  
`PASS_SCOPE_SYSTEMD_ANALYZE_SYMLINK_COUNTEREXAMPLE`  
`PARK_HOST_UNIT_TREE_INSPECTION`

The PR101 and PR113 matchers inspect the main unit file and PR113 additionally tests a `.service.d/override.conf` drop-in. Neither enumerates the implicit dependency directories `<unit>.requires/` or `<unit>.wants/`. A symlink in `jarvis-oracle.service.requires/quant-local-model.service` is an implicit Requires relationship that is not represented by any line in the main unit file or a drop-in.

## Exact primary sources

- PR #101 candidate branch `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- PR #101 candidate service blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`; main-file policy allows `After=quant-local-model.service` + `Requisite=quant-local-model.service` and rejects direct `Requires/Wants/BindsTo/Upholds`.
- PR #101 policy test blob `5724c552f43a2b84c587836482d40739348f7bbf`: its `policy_check` reads the service file only; it does not enumerate `.requires` or `.wants` directories.
- PR #113 branch `m01/systemd-dropin-policy-gap-20261216`, HEAD `39795c99dfa07f5ddf88b7c37ec209eef9a512dc`, OPEN/DRAFT, base PR #101 exact HEAD.
- PR #113 test blob `a736be90f320516ba503e0a03aa54ef5f52d8d0a`: `has_pull_in_dependency` scans only the main file; its synthetic challenge covers `.service.d/override.conf`, not `.requires`/`.wants` symlink directories.
- ETAT at `main@f9a792a5ac00c070567f9a5b0931697c4ddd90b5` already leaves symlink trees, generators and host composition UNKNOWN; this receipt narrows one such path.

## Counterexample actually executed

A stdlib Python harness copied the PR113 AWK main-file matcher and created temporary unit files:

- `jarvis-oracle.service`: no direct Requires/Wants/BindsTo/Upholds line;
- `telemetry.service`: ordinary synthetic prerequisite;
- `jarvis-oracle.service.requires/quant-local-model.service`: symlink to a not-yet-created Quant unit.

On CPython 3.13.5 / Linux 6.18.64 x86_64 / systemd 257.9-1~deb13u1:

1. Main-file matcher: no pull-in detected.
2. Baseline `systemd-analyze verify`: PASS.
3. Add the `.requires` symlink: main-file matcher still reports no pull-in.
4. `systemd-analyze verify` now reports `Unit quant-local-model.service not found.`.
5. Add a synthetic Quant unit: verification succeeds.

Six assertions passed. This establishes that systemd resolves the `.requires` symlink even though the PR113 matcher does not see it. No manager, systemctl, service, host or runtime was invoked.

## Finding and minimum correction

This is a distinct composition path from the PR113 drop-in finding. The policy test can pass on the main file while a `.requires` symlink adds an implicit Requires dependency. The test should inspect the effective unit composition, including `.requires` and `.wants` directories (and any relevant systemd unit search paths), not only the main file and `.service.d` fragments. Add a synthetic symlink fixture and assert that the policy rejects the hidden Quant pull-in.

This does **not** prove that an Oracle host currently has such a symlink. Actual `/etc`, `/run`, `/usr/lib` unit trees, permissions, symlink targets and generators remain UNKNOWN.

## Boundaries

No PR #101/#113 branch, unit, timer, main, ETAT, production policy, permission, STOP, Oracle host, Quant service, systemd manager, runtime, network, token, installation, deployment or activation was changed. M01 retains ownership of policy correction and host inspection.
