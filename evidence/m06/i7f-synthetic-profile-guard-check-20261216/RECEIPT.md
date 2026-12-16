# M06 — I7.f synthetic effective-profile and guard-boundary check

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_SYNTHETIC_PROFILE_FUNCTIONAL_GUARDS` / `FINDING_TERMINAL_DYNAMIC_TARGET_BYPASS` / `FINDING_MANDAT_NOT_DEFAULT_PROTECTED` / `UNKNOWN_REAL_PROFILE_AND_FILESYSTEM_STATE` / `PARK_NATIVE_RUNTIME_AND_REAL_PROFILE_ADMISSION` / `NO_PROMOTION`.

## Canonical identities

- JARVIS main at evidence-branch creation: `f9a792a5ac00c070567f9a5b0931697c4ddd90b5`.
- Preceding M06 I7.f static review: branch `m06/i7f-skill-policy-write-boundary-20261216`; receipt blob `50f54bf17b26f38177b67c40dd4bce2aafaf11d7`.
- Hermes upstream pin: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Source blobs: `approval/write_approval.py` `76fb14d370c610664c522b2bdab23eafeff050a6`; `tools/file_tools_write_guards.py` `b8b7f23320ab7018514819f5af1090ab94e039c0`; `tools/skill_manager_guards.py` `cba3ea7e91b67652ea7b8a4d83710667182282d0`; `tools/skill_lock.py` `f410dfa141ae5dec0aee319fc945ebdd38ddac75`; `tools/skill_usage.py` `032c17eb0d0a53a83108d66e6ab25df4af208b06`; `hermes_cli/config.py` `68b365aa5374b030ce43abe93142a90231ad425a`; `hermes_constants.py` `6440f9a8d3b7b474a4adb17c48a1272b184ee1ac`.

## Synthetic scratch actually executed

- Scratch: `/tmp/jarvis-m06-i7f-20261216-yjjvxgqg/profile` (temporary; removed at test teardown).
- `HERMES_HOME` pointed only to that synthetic profile; no real profile was read.
- Process: CPython 3.13.5, Linux, EUID 1000 (non-root).
- Script: `m06_i7f_synthetic_profile_guard_check.py`, SHA-256 `7702106b3108b69922f8642aac90d0db7b711bcf74a3186ee74a4ff18c865e3e`.
- Run log SHA-256: `86f29c8584fcde7eadab29edbd74a31338c3d06acbdeee1d7f8f6bb62d23dfba`.
- Final isolated subprocess run: exit 0; 10 tests; 0 failures; 0 errors.
- The first in-kernel run had one fixture-order failure because a prior test changed the shared synthetic config. The fixture was corrected to reset config/sidecar before each test; the isolated subprocess rerun then passed 10/10. No product code was changed.
- The executed script is delivered with the ChatGPT handoff; it is not committed in this branch. The branch stores the receipt, source pins and run log.

The harness executes source-sliced guard functions from the pinned Hermes commit. It uses a synthetic JSON config file (valid YAML subset), a synthetic strict `.usage.json` reader, and stubs for unrelated imports/profile discovery. It is not a full Hermes package import or end-to-end tool runtime.

## Observed results

1. `skills.write_approval`: explicit true is read for `skills`; missing/unknown/error resolves false. This gate does not govern generic file tools.
2. `security.protected_instruction_files`: default true; invalid type and config-read error fail safe to true.
3. `AGENTS.md` is refused by basename, including through a symlink. `MANDAT.md` is **not** refused by the default basename set; an explicit `protected_instruction_extra_patterns` entry blocks it. An explicit config false disables this guard.
4. A valid user lock refuses skill mutation; `create` is exempt.
5. Corrupt `.usage.json`: `skill_manage` foreground lookup fails open, while background review fails closed. The file-tools path guard fails closed by treating all discovered skills as locked.
6. Terminal interpreter subguard: a literal locked-skill path is refused. A write target resolved dynamically through `os.environ['TARGET']` is not identified; a synthetic Python child process then successfully writes the locked synthetic skill.
7. Filesystem mode is effective for the test UID: mode `0400` blocks writing; mode `0600` permits a same-UID process to write.

## Challenge and limits

- The terminal check is a heuristic, not a sandbox. Dynamic target resolution is a demonstrated counterexample in the synthetic scratch.
- The OS test proves only local POSIX mode behavior for EUID 1000. It does not prove the real Hermes profile owner, mode, ACL, mount options, safe roots or runtime UID.
- The config loader, profile discovery, `skill_usage` reader, skill discovery and unrelated module dependencies were stubbed/narrowed. Exact source fragments were pinned, but the complete Hermes package, full command tokenizer, real tool dispatch and native runtime were not imported.
- No real `HERMES_HOME`, project file, `MANDAT.md`, skill, host, credential, service, network, Oracle or Quant target was read or modified.

## Decision

- Keep `UNKNOWN_EFFECTIVE_REAL_HERMES_PROFILE_CONFIG`.
- Keep `UNKNOWN_REAL_FILESYSTEM_OWNER_MODE_ACL_AND_MOUNT`.
- Keep `PARK_NATIVE_RUNTIME_AND_REAL_PROFILE_ADMISSION`.
- Record the M03/OWNER design question: should JARVIS `MANDAT.md` be included in the active profile's protected-instruction extra patterns, protected by a read-only mount/ownership boundary, or both? M06 does not change profile config or permissions.
- No source, active skill, main, `ETAT.md`, PR, policy, permission, service, runtime, activation, Oracle, Quant or real project was changed.
- C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`; no hidden/denied corpus was accessed.
- Prior M06 chat activity remains `UNKNOWN`; this scratch was temporary and independent, with no global-quiescence claim.

**Next admissible step:** an OWNER-admitted, read-only qualification of the actual effective Hermes profile and its file owner/mode/ACL/mount/safe-root state, or an admitted complete synthetic Hermes runtime. Do not promote F29 or claim host-level protection from this source-slice test.
