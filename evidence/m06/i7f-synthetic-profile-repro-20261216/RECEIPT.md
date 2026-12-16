# M06 — I7.f reproducible source-sliced synthetic profile follow-up

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_REPRODUCIBLE_SOURCE_SLICED_SYNTHETIC_GUARDS` / `FINDING_TERMINAL_DYNAMIC_TARGET_BYPASS` / `FINDING_MANDAT_NOT_DEFAULT_PROTECTED` / `FINDING_FOREGROUND_CORRUPT_SIDECAR_FAIL_OPEN` / `UNKNOWN_REAL_HERMES_PROFILE_AND_FILESYSTEM_STATE` / `PARK_NATIVE_RUNTIME_AND_REAL_PROFILE_ADMISSION` / `NO_PROMOTION`.

## Why this follow-up exists

The prior M06 consumer reconciliation of `m06/i7f-synthetic-profile-guard-check-20261216` identified two evidence defects: the committed run-log SHA-256 did not match the digest declared in the receipt/pins, and the executed producer script was not present in the branch. This follow-up does **not** retrieve, reconstruct or claim to reproduce that missing script. It adds a fresh, independently authored, source-derived equivalent with its own committed script and verified run log.

Prior mismatch retained for traceability:

- Prior run-log blob: `ba8d312d6f53234214a664e228ceab3c6fc106ce`.
- SHA-256 recomputed from its committed bytes by the prior consumer receipt: `b11ef3a359d6331e5b23974fe76b4144007d28e68939c8703d7a819f7666d2c5`.
- SHA-256 declared by the prior receipt/pins: `86f29c8584fcde7eadab29edbd74a31338c3d06acbdeee1d7f8f6bb62d23dfba`.
- The two digests differ. The prior script bytes remain `UNKNOWN`; this receipt does not claim to resolve the old log's identity.

## Canonical identities

- JARVIS main base: `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- Evidence branch: `m06/i7f-synthetic-profile-repro-20261216`.
- Hermes upstream: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Exact source blob pins and line ranges: `source-pins.json` in this branch.
- Reproducer: `repro.py`; SHA-256 `f4a29ed2ca1f774c794ea86db660b62578ae9a210c63133ab64c68afcce85701`; Git blob SHA-1 `24b32deace22054566a64b8ce6d7d44545196fc2`.
- Run log: `run.log`; SHA-256 `5fc352339920eebf0dbe7edc5e3661e110543cd8b17284ff4b94001b56fe9b55`; Git blob SHA-1 `b93e76bef3e1d16a9407ca9cd54211f3c115563e`.
- Execution: `python3 -I -B -S repro.py`, CPython 3.13.5, Linux, EUID 65534, exit 0; 7 tests, 0 failures, 0 errors.

## What the fresh test actually established

1. `write_approval_enabled`: unset and config-read error resolve false; explicit `skills.write_approval: true` resolves true. This is a subsystem gate, not a generic file-write gate.
2. Protected-instruction configuration defaults enabled and fails safe on config-read error.
3. `AGENTS.md` is in the default protected basename set. `MANDAT.md` is not; an explicit `protected_instruction_extra_patterns` entry blocks it. Explicit `enabled=false` disables this guard.
4. The terminal interpreter heuristic refuses a literal locked-skill path.
5. The same heuristic does not identify a target resolved dynamically through `os.environ['TARGET']`; a child operation writes only to the synthetic scratch skill path. This is a source-sliced heuristic counterexample, not a host exploit or proof about a live profile.
6. A corrupt synthetic `.usage.json` causes `is_locked` to raise; `_locked_guard` allows the foreground edit path but refuses the background-review path.
7. Under non-root EUID 65534, POSIX mode `0400` prevents a write and `0600` permits a same-UID write.

## Method and limits

- The script contains a fresh transcription of the relevant executable statements from the pinned Hermes source files; it is not the missing prior script and does not import the full Hermes package.
- Config loader, task path resolver, hosted scope, Hermes-home discovery, skill lookup and unrelated imports are stubbed. The usage sidecar and skill directory are temporary synthetic files.
- The test proves only the selected source-slice behavior and ordinary POSIX mode behavior for EUID 65534 in this isolated container. It does not prove the real Hermes profile's effective configuration, owner, mode, ACL, mount options, safe roots, runtime UID or native tool dispatch.
- The test harness itself did not read or modify any real `HERMES_HOME`, JARVIS project file, `MANDAT.md`, installed skill, host, credential, service, Oracle or Quant target. Read-only source/receipt retrieval was limited to the pinned Hermes source and canonical JARVIS GitHub records described above.

## Decision

- The new reproducer and its own run log are reproducible evidence for the narrow synthetic findings above.
- Keep `UNKNOWN_EFFECTIVE_REAL_HERMES_PROFILE_CONFIG` and `UNKNOWN_REAL_FILESYSTEM_OWNER_MODE_ACL_AND_MOUNT`.
- Keep `PARK_NATIVE_RUNTIME_AND_REAL_PROFILE_ADMISSION`. Actual-profile qualification still requires explicit OWNER admission; no profile inspection, configuration change or permission change is performed here.
- Do not promote F29, activate a skill, or claim host-level protection, production readiness, end-to-end integration, or a measured expertise gain.
- No JARVIS product source, active skill, main, ETAT, PR, policy, permission, grant, service, runtime, activation, Oracle, Quant or real project was changed. Only this evidence branch is added.
- C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`. No hidden, refused or masked corpus was accessed. Prior M06 chat activity remains `UNKNOWN`; this branch does not claim global quiescence.

**Next admissible step:** an OWNER-admitted, read-only qualification of the actual effective Hermes profile and its filesystem owner/mode/ACL/mount/safe-root state, or an explicitly admitted complete synthetic Hermes runtime. Until then, keep F29 and native runtime promotion parked.
