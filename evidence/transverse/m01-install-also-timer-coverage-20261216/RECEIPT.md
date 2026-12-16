# Receipt — transverse systemd [Install] Also timer coverage challenge

Date: 2026-12-16  
Base: `main@4966a6063b14c93a6f58a10eaeb4074182b47025`  
Branch: `support/transverse-m01-install-also-timer-coverage-20261216`  
Scope: evidence-only challenge of PR #108 test coverage; no product patch or host action.

## Verdict

`FINDING_M01_INSTALL_ALSO_TIMER_NOT_COVERED`  
`PASS_SCOPE_SYSTEMCTL_ROOT_TIMER_COUNTEREXAMPLE`  
`PARK_PR108_CONSUMPTION_PENDING_TIMER_TEST`  
`PARK_HOST_INSTALLATION`

PR #108 is explicitly test-only. Its current test checks the candidate **service** file for `[Install] Also=` and demonstrates `systemctl --root enable jarvis-oracle.service` on synthetic service fixtures. It does not accept or inspect the candidate **timer** file, and its temporary-root semantic cases create/enable a service, not a timer.

This matters because PR #101's actual service `deploy/systemd/jarvis-oracle.service` has no `[Install]` section, while the installable unit is `deploy/systemd/jarvis-oracle.timer`, whose `[Install]` section contains `WantedBy=timers.target`. An `Also=quant-local-model.service` on that timer would be processed when the timer is enabled.

## Exact primary sources

- PR #101: branch `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- Candidate service blob: `deploy/systemd/jarvis-oracle.service`, `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`; no `[Install]` section.
- Candidate timer blob: `deploy/systemd/jarvis-oracle.timer`, `0e25a087894f8f706ddac059f0e830633ba0b5ed`; `[Install]` / `WantedBy=timers.target`.
- PR #108: branch `m01/systemd-install-also-policy-guard-20261216`, HEAD `e9b7e3687750458b90493cc4f4e5e5511c479fac`, OPEN/DRAFT, base PR #101 exact HEAD.
- PR #108 test blob: `evidence/oracle/m01/systemd-requisite-guard-20261216/test_systemd_install_also_guard.sh`, `a375185d49503ac93eb1f9cdc51ae1f515b98375`. It accepts one positional argument named `PATH_TO_CANDIDATE_SERVICE`, invokes `has_target_install_also "$service"`, and its `make_root` fixture writes/enables `jarvis-oracle.service`; it does not inspect or enable `jarvis-oracle.timer`.
- Existing PR #101 policy test blob: `test_systemd_requisite_guard.sh`, `5724c552f43a2b84c587836482d40739348f7bbf`; its `policy_check` checks `After`/`Requisite` and rejects exact `Requires/Wants/BindsTo/Upholds` lines, but has no `Also` check.
- PR #108 description explicitly says test-only, with no JARVIS unit, timer, production policy, or PR #101 source change.

## Counterexample actually executed

A stdlib Python harness created a temporary systemd root with:
- `jarvis-oracle.service` without an `[Install]` section;
- `jarvis-oracle.timer` with `[Install] WantedBy=timers.target` and hypothetical `Also=quant-local-model.service`;
- `quant-local-model.service` with `[Install] WantedBy=multi-user.target`.

On CPython 3.13.5 / Linux 6.18.64 x86_64, systemd `257.9-1~deb13u1`, the command `systemctl --root=<temporary-root> enable jarvis-oracle.timer` returned 0 and created both:
- `timers.target.wants/jarvis-oracle.timer`;
- `multi-user.target.wants/quant-local-model.service`.

The exact saved reproducer and execution log are in this directory. The run touched only a temporary root; it did not contact the live systemd manager or alter a host unit.

## Finding and minimum correction

The PR #108 service-only test could pass while a hypothetical `Also=quant-local-model.service` on the actual installable timer would still enable Quant. This is a **coverage gap**, not evidence that the current PR #101 timer contains `Also`: the current timer blob does not.

Minimum test correction for M01 owner:
1. accept and inspect both candidate service and timer paths;
2. assert the target `Also` token is absent from both `[Install]` sections;
3. add a temporary-root case that enables `jarvis-oracle.timer` with a synthetic `Also=quant-local-model.service` and confirms the Quant link appears;
4. keep this as test evidence only; do not activate any real unit.

## Boundaries

No PR #101/#108 branch, service/timer file, main, ETAT, production policy, permission, STOP, Oracle host, Quant service, timer, runtime, credential, token, network, installation, deployment or activation was changed. No live `systemctl` manager was contacted. The current candidate timer still has no `Also` directive. M01 retains ownership of PR #101/#108 and any correction.
