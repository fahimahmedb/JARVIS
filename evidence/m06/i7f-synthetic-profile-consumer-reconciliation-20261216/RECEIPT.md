# M06 — I7.f consumer reconciliation of synthetic profile and guard-boundary evidence

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_I7F_SOURCE_AND_SYNTHETIC_RESULT_RECONCILIATION` / `FINDING_I7F_RUN_LOG_SHA256_MISMATCH` / `UNKNOWN_EXECUTED_SCRIPT_BYTES` / `UNKNOWN_REAL_HERMES_PROFILE_AND_FILESYSTEM_STATE` / `PARK_NATIVE_RUNTIME_AND_REAL_PROFILE_ADMISSION` / `NO_PROMOTION`.

## Canonical identities

- JARVIS main at review: `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- ETAT blob: `c48fbf3bdde381f456b6b2bebdb6ca850a2dd32e`.
- MANDAT blob: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS blob: `cc8adf9ab5ba620f242f64898aee50464778d1fc`; roles/README blob: `e52f1f183569cab448fa78afc4eb49ef93c5a4f9`.
- Existing evidence branch: `m06/i7f-synthetic-profile-guard-check-20261216` @ `1821f6c337db84af9fc8418d520c0d066b09ffe0`.
- Existing receipt blob `78249594625b0796f6a21dfa643135fb293d3c69`; run log blob `ba8d312d6f53234214a664e228ceab3c6fc106ce`; source-pins blob `9c36f9eb682733f3c3c8608ff7cfefac4da059ca`.
- Hermes upstream pin: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

## Source reconciliation

The seven source pins in the existing receipt were re-fetched and their Git blob identities match:

- `approval/write_approval.py` `76fb14d370c610664c522b2bdab23eafeff050a6`.
- `tools/file_tools_write_guards.py` `b8b7f23320ab7018514819f5af1090ab94e039c0`.
- `tools/skill_manager_guards.py` `cba3ea7e91b67652ea7b8a4d83710667182282d0`.
- `tools/skill_lock.py` `f410dfa141ae5dec0aee319fc945ebdd38ddac75`.
- `tools/skill_usage.py` `032c17eb0d0a53a83108d66e6ab25df4af208b06`.
- `hermes_cli/config.py` `68b365aa5374b030ce43abe93142a90231ad425a`.
- `hermes_constants.py` `6440f9a8d3b7b474a4adb17c48a1272b184ee1ac`.

Static source checks support the narrow findings:

1. `skills.write_approval` is a subsystem gate; `write_approval_enabled` defaults false and fails off on config errors. The source docstring explicitly says generic `write_file`/`patch` do not consult this gate. This does not establish that all other write guards are absent.
2. `security.protected_instruction_files` defaults true and fails safe on invalid config/read errors. The default protected basename set is `agents.md`, `claude.md`, `soul.md`, `.cursorrules`; `MANDAT.md` is absent. `protected_instruction_extra_patterns` can add it, and an explicit config false disables the guard. The effective real profile is unknown.
3. `tools/skill_manager_guards.py` distinguishes foreground and background-review behavior when the usage sidecar is corrupt: the foreground lock path can return open while background review refuses. The generic file-tool path guard has a separate fail-closed behavior.
4. Pinned `tools/skill_lock.py` command inspection searches inline interpreter code for literal skill-root or relative skill-path strings after limited `$HERMES_HOME`/`~` substitution. It does not evaluate arbitrary Python runtime expressions such as `os.environ['TARGET']`; the dynamic-target bypass is consistent with the source, but the exact executed script is unavailable.
5. The existing receipt reports POSIX mode 0400 blocks writes and 0600 permits same-UID writes in its synthetic EUID-1000 scratch. This is not a statement about the real Hermes profile owner, ACL, mount or safe roots.

## Run-log integrity challenge

- The committed `run.log` was fetched as exact text; its Git blob SHA-1 recomputes to `ba8d312d6f53234214a664e228ceab3c6fc106ce`, matching GitHub.
- SHA-256 recomputed from those exact committed bytes: `b11ef3a359d6331e5b23974fe76b4144007d28e68939c8703d7a819f7666d2c5`.
- The existing receipt and `source-pins.json` both declare run-log SHA-256 `86f29c8584fcde7eadab29edbd74a31338c3d06acbdeee1d7f8f6bb62d23dfba`.
- These digests do not match. Commit history shows the receipt was added at `94982745d98c5465c159dcba5fd6318d1a6e65e8` (`03:11:05Z`), the `run.log` was added in its child `3f7fabcab424745bd7dc6bbb2ff315088edccf6f` (`03:11:07Z`), and the pins file was added in `1821f6c337db84af9fc8418d520c0d066b09ffe0` (`03:11:09Z`). The declared digest is therefore not verified against the committed log.
- The executed script `m06_i7f_synthetic_profile_guard_check.py` is not present in the branch tree; the receipt says it was delivered as a conversation handoff attachment. Its claimed SHA-256 `7702106b3108b69922f8642aac90d0db7b711bcf74a3186ee74a4ff18c865e3e` cannot be independently checked from this repository.

## Result and limits

- The committed terminal reports the final isolated subprocess run as CPython 3.13.5/Linux, EUID 1000, exit 0, 10 tests, 0 failures, 0 errors. The receipt also records an earlier in-kernel fixture-order failure followed by a corrected isolated rerun. M06 did not rerun the tests.
- Treat `10/10` as a producer-reported result, not as independently reproducible or digest-verified execution evidence. The source pins and committed log bytes are verified; the run-log SHA metadata and executed script bytes are not.
- The synthetic findings remain useful and scoped: `MANDAT.md` is not in the default protected basename set; the terminal heuristic has a dynamic-target counterexample; same-UID filesystem writes remain possible when mode permits. None proves the actual profile is configured this way.
- `UNKNOWN_EFFECTIVE_REAL_HERMES_PROFILE_CONFIG`, `UNKNOWN_REAL_FILESYSTEM_OWNER_MODE_ACL_AND_MOUNT`, and `PARK_NATIVE_RUNTIME_AND_REAL_PROFILE_ADMISSION` remain. No real `HERMES_HOME`, project file, `MANDAT.md`, skill, host, credential, service, network, Oracle or Quant target was read or modified.

## Decision and next action

- `PASS_SCOPE` is limited to source-pin reconciliation and the existence/content of the committed synthetic run log.
- Record `FINDING_I7F_RUN_LOG_SHA256_MISMATCH`; do not count the 10/10 as integrity-verified until the receipt/pins digest is reconciled.
- Keep the missing script as `UNKNOWN_EXECUTED_SCRIPT_BYTES`; do not reconstruct or invent it from the test names.
- Next admissible action: reconcile the declared run-log digest against the committed bytes and publish the exact executed script or a reproducible equivalent with its own verified hash. Actual profile/owner/mode/ACL/mount/safe-root qualification still requires explicit OWNER admission; no real profile inspection is performed here.
- No source, active skill, main code, profile config, permission, grant, service, runtime, activation, Oracle, Quant, real project, cost, C2 or STOP state changed. C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`; no hidden or refused corpus was accessed.