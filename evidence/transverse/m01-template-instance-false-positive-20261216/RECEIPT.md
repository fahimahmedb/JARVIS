# Receipt — systemd template-instance false positive in PR #115

## Scope

- Role: Ingénieur transverse; independent, evidence-only challenge of M01 PR #115.
- Date: 2026-12-16.
- Support branch: `support/transverse-m01-template-instance-challenge-20261216`.
- Exact branch base: `main@02c8193e69596c64cacf727afa2d8d5aa2dc4de7`.
- No M01 branch, PR, product source, live systemd manager, host service, timer, Oracle, Quant, permission, credential, STOP or user file was modified.

## Exact subject pins

PR #115 is OPEN/DRAFT, head `7d9a9304d4dbeb8c54e2f1ed241a1f4fe40e1804`, based on PR #114 head `de1d8d61341b4c1acd170747372fac28f4c0b7bc`.

Source files read from that exact PR branch:
- `evidence/m01/systemd-install-also-intermediate-alias-guard-20261216/REPRODUCER.py`, blob `7d97d420c780318bb25c358242bd7d939cb152e5`.
- `evidence/oracle/m01/systemd-requisite-guard-20261216/systemd_install_also_graph_guard.py`, blob `4cd9473aedd25b2577fb3869e45054e106c1181c`.

The relevant `resolve_unit()` source-slice resolves an instance such as `telemetry@blue.service` by falling back to `telemetry@.service`. The new `unit_alias_names()` source-slice searches only for the exact instance filename and returns `None` when that filename is absent. In `reaches_target()`, `alias_names is None` returns `True` (fail closed). Thus a valid template instance is treated as an unresolved alias chain.

## Test actually executed

Environment: Linux scratch container, CPython 3.13.5, systemd `257.9-1~deb13u1`.

A source-slice witness copied the exact relevant `resolve_root_path()`, `resolve_unit()` and `unit_alias_names()` functions from the pinned PR #115 reproducer, plus the exact fail-closed branch from `reaches_target()`. It created only a temporary root fixture:

- `jarvis-oracle.service` declares `Also=telemetry@blue.service`.
- Only `telemetry@.service` exists; it has a benign `WantedBy=multi-user.target` install rule and no Quant pull-in.
- `quant-local-model.service` exists only as a protected negative-control unit.

Command: `python3 -I -S -B witness.py`.

Observed:
- `resolve_unit()` resolves `telemetry@blue.service` to `usr/lib/systemd/system/telemetry@.service`.
- `unit_alias_names()` returns `None`.
- The copied fail-closed branch returns `True`.
- `systemctl --root=<temporary-root> enable jarvis-oracle.service` exits 0 and creates the `telemetry@blue.service` instance link.
- No `quant-local-model.service` wants link is created.
- Witness assertions pass: `PASS_TEMPLATE_INSTANCE_FALSE_POSITIVE_REPRODUCED`.

Published witness blob: `0d7ab10488c3e3f5d6c17cb0f9515892d921752b`, SHA-256 `0793f8b0dbb1f2044a646e0eceab6c205f8e474d155819382a0d789723066e40`.

Raw terminal log blob: `1b57523a4868ed52aed44e843e9ec11a4a963ca2`, SHA-256 `eefc4480e1f0b534abf85b2c76c82be68808605f48ad27366ce37bc04506c237`.

## Finding and minimal correction

Verdict: `PASS_SCOPE_TEMPLATE_INSTANCE_FALSE_POSITIVE_REPRODUCTION` / `FINDING_TEMPLATE_INSTANCE_FAIL_CLOSED_FALSE_POSITIVE` / `PARK_CURRENT_ORACLE_IMPACT_UNCONFIRMED`.

This is not a security bypass. It is a conservative false positive: a valid, benign template instance in an `Install/Also` chain causes the guard to return `True` even though systemd enables the instance without pulling the protected Quant unit.

Minimal correction for M01 to assess: make alias-name enumeration consume the same template fallback as `resolve_unit()`; inspect both the instance-specific and template drop-in names, while retaining fail-closed behavior for genuinely unresolved, looping or unsafe symlink chains. Add a benign template-instance regression and a positive template-drop-in case that really pulls the protected unit.

## Limits

- This is a source-slice reproduction, not execution of the full updated helper or its complete `--dropin-only` suite.
- The full `reaches_target()` was not run; its fail-closed branch was copied exactly and tested with the exact source-slice result.
- No evidence shows that the current Oracle unit tree contains this template-instance pattern; impact on the current JARVIS unit is therefore UNKNOWN.
- No live systemd manager, service, timer, Oracle, Quant, network, token, credential, permission or deployment was touched.
- No fix, PR review approval, merge, rebase or change to M01 ownership is claimed.
