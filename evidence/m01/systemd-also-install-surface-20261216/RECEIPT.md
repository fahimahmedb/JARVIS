# M01 — systemd [Install] Also surface challenge

Date: 2026-12-16

**Status:** `FINDING_SYSTEMD_ALSO_ENABLE_TIME_PULL_IN` / `PASS_SCOPE_SYNTHETIC_SYSTEMCTL_ROOT_TEST` / `PARK_PR101_GUARD_UPDATE_AND_INTEGRATION`

## Reconciled sources and scope

- Main at branch creation: `f6072ba3f8988afeba12537ef7afd7a7619f1a74`.
- Main unit `deploy/systemd/jarvis-oracle.service`: blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`; it still contains `Requires=quant-local-model.service`, and has no `[Install]` section or `Also=` directive.
- PR #101 remains OPEN/DRAFT, head `bc6d8b8f2929a4e708b822c7e447108290ced89e`, last updated `2026-12-16T00:13:42Z`.
- PR #101 candidate unit blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`: contains `After=` + `Requisite=`, but no `[Install]` section or `Also=` directive.
- PR #101 policy test blob `5724c552f43a2b84c587836482d40739348f7bbf` checks the listed `[Unit]` dependency lines (`Requires/Wants/BindsTo/Upholds`) and hardening directives. It does not inspect `[Install] Also=`.

This is a test-coverage finding, not evidence that the current main unit or PR #101 candidate currently contains `Also=`.

## Counterexample actually executed

Systemd version: `systemd 257 (257.9-1~deb13u1)`.

A synthetic test used two independent temporary filesystem roots. Each contained a synthetic JARVIS service, a synthetic Quant service, and a synthetic `multi-user.target`.

1. Control service with `[Install] WantedBy=multi-user.target`, no `Also=`: `systemctl --root=TEMP enable jarvis-oracle.service` created only `multi-user.target.wants/jarvis-oracle.service`.
2. Candidate service with the additional `[Install] Also=quant-local-model.service`: the same command created both `jarvis-oracle.service` and `quant-local-model.service` links under the temporary root.

The second link target was checked exactly as `/usr/lib/systemd/system/quant-local-model.service`.

Result: `PASS_NO_ALSO_CONTROL=1/1`, `PASS_ALSO_ENABLES_QUANT=1/1`, `PASS_TEMP_ROOT_SYMLINK_TARGET=1/1`.

This demonstrates an install-time enablement pull-in. It does **not** mean `Also=` starts the service immediately; it adds the extra unit to the enablement links for the target.

## Reproduction pins

- Script `test_systemd_also_install.sh`, blob `bd97a3919d7b96527769486ce26fc7d11884928a`, SHA-256 `ad054e539c8332004168286a10d06a1ebbd4b5d88b9ee24e888f62db84448bc2`.
- Output `TEST.log`, blob `c633dca952f51dac39652e354bdbe12572a97f32`, SHA-256 `72ad4d79e71a483897d6bca5a91b4cc81c637ba142f9b702acbdf2ff34ef93ca`.
- The script runs only `systemctl --root` against its own `mktemp` roots and inspects the resulting symlinks. It never calls `start`, `stop`, `restart`, `daemon-reload`, or a live manager.
- A preliminary `systemd-analyze verify` attempt against an incomplete temporary root was not used as evidence; it reported missing target/executable files. The final result relies only on the successful `systemctl --root` control and symlink assertions.

## Decision and limits

`FINDING_SYSTEMD_ALSO_ENABLE_TIME_PULL_IN` is limited to future/install-time policy coverage. Since neither the main unit nor the PR #101 candidate currently has `[Install] Also=`, no present `Also=` activation path is demonstrated. Main's existing `Requires=quant-local-model.service` remains a separate direct pull-in risk: do not activate that unit. PR #101's candidate remains unintegrated.

If the PR #101 guard is intended to protect the enable/install path as well as start-time dependencies, add a dedicated parser/test for `[Install] Also=` and list-valued/continued forms. If the guard is intentionally start-only, document that scope and keep enablement admission separate. No change was made to PR #101 or main.

No Oracle host, Quant service, systemd unit, timer, process, network, token, permission, deployment, runtime, or STOP state was touched. No live activation, installation, merge, or additional cost.

## Final read-only reconciliation

At the last recheck, `main` was `9f7dcd29733f34daf8808497b659fef8d24d7008`. Its Oracle service remains blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`, still containing `Requires=quant-local-model.service` and no `Also=`. PR #101 remains OPEN/DRAFT at unchanged head `bc6d8b8f2929a4e708b822c7e447108290ced89e`, updated_at `2026-12-16T00:13:42Z`. Compare current main → this evidence branch: 3 ahead / 1 behind; the only branch delta is the three evidence files in this directory. Neither main nor PR #101 was modified.
