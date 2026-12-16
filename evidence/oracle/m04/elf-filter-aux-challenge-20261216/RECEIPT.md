# M04 DEV — DT_FILTER / DT_AUXILIARY credential-handoff challenge

Date: 2026-12-16
Role: M04 — isolated defensive challenge, evidence-only
Verdict: PASS_SCOPE_M04_DT_FILTER_AUXILIARY_SYNTHETIC_CHALLENGE
Disposition: FINDING_ELF_FILTER_AUXILIARY_TAGS_NOT_CLOSED / BLOCK_CREDENTIAL_HANDOFF_WITHOUT_LOADER_METADATA_CLOSURE / PARK_M04_INTEGRATION

## Exact subject and canonical pins

- Publication base: main at e39d028587001fe3d127dddc77b7f9c504c0f224 (docs(M04): record conditional owner executable setid finding).
- ETAT.md blob at that base: 7b01460a515d4cf6da32fde052c851901b095354.
- PR93 remains OPEN/DRAFT, HEAD 6f42db654c533fe81f876b175b77271d8364305e; no PR update, rebase or merge is part of this challenge.
- M04 PT_INTERP candidate branch: m04/gh-elf-interpreter-guard-20261216, HEAD 689c27f893aaf23ccb89f950914f4cc6edf76825.
- Candidate jarvis/github_document.py blob: 4c4e7fde47f6029841236c73cace84360a1e5df0; its ELF helper validates the executable and recursive PT_INTERP chain. A static scan of this exact blob found no parsing of DT_NEEDED, DT_RPATH, DT_RUNPATH, DT_AUDIT, DT_DEPAUDIT, DT_FILTER or DT_AUXILIARY.
- Main jarvis/github_document.py blob: 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- Earlier RPATH and DT_AUDIT/DT_DEPAUDIT challenges are reused as prior evidence and were not rerun.

## Executed synthetic reproduction

Environment: Linux 6.18.64 x86_64, UID 0, /tmp mode 1777, Debian cc 14.2.0-19, GNU readelf 2.44.

For each positive case, the harness built:
- A root-owned main ELF executable, mode 0700, in a private mode-0700 scratch directory.
- A root-owned shared object, mode 0644, loaded by the executable through DT_NEEDED and stored in that private directory.
- A foreign-owned shared object, UID 65534, mode 0644, placed directly in sticky /tmp.
- The root-owned shared object contained either DT_FILTER (-Wl,-F) or DT_AUXILIARY (-Wl,-f) naming the foreign-owned object by absolute path.

The foreign library constructor read GH_TOKEN and wrote only its value to a marker inside the private scratch directory. The child was launched with env -i, containing only PATH, HOME and a synthetic GH_TOKEN; LD_PRELOAD, LD_AUDIT and LD_LIBRARY_PATH were absent.

Executed results:
- readelf -d confirmed DT_FILTER on the first root-owned shared object; its foreign-owned filtee captured SYNTHETIC-ONLY-M04-FILTER — PASS_FILTER_CAPTURE.
- readelf -d confirmed DT_AUXILIARY on the second root-owned shared object; its foreign-owned auxiliary captured SYNTHETIC-ONLY-M04-AUXILIARY — PASS_AUXILIARY_CAPTURE.
- Negative control: root-owned shared object without either tag, with a foreign-owned library present but unreferenced; no marker was created — PASS_CONTROL_NO_CAPTURE.
- Overall terminal: PASS_SCOPE_M04_DT_FILTER_AUXILIARY_SYNTHETIC_CHALLENGE, exit 0.

The exact reproducer and terminal output are archived alongside this receipt. The test did not execute the M04 candidate helper or GhReadOnlyGet; it combines a static review of the pinned candidate source with a separately executed dynamic-loader fixture.

## Interpretation and limits

This demonstrates that, on the tested Linux x86_64 GNU toolchain, a root-owned shared object loaded as a normal dependency can cause the dynamic loader to load a foreign-owned filtee/auxiliary from sticky /tmp; that code inherits the process environment. The candidate's PT_INTERP-only check does not inspect this shared-object metadata or close this generic path.

This does not show that Oracle's actual /usr/bin/gh or any production dependency contains either tag. The real binary bytes, dependency graph, loader configuration and production mount state were not inspected. No real GH_TOKEN, gh CLI, network request, GitHub request, project, Oracle, Quant service, Hermes runtime or production process was used.

## Decision and next action

- Keep credential-bearing handoff blocked until the exact production binary is pinned and its complete loaded-object closure is qualified, including DT_NEEDED, DT_RPATH, DT_RUNPATH, DT_AUDIT, DT_DEPAUDIT, DT_FILTER and DT_AUXILIARY; alternatively, use an admitted control that actually closes those loader paths.
- Keep PR93 OPEN/DRAFT. No product source, PR, main, permission, service, runtime, STOP, cost, project or activation changed.
- Preserve BLOCK_M04_SOURCE_READER_COMPATIBILITY, T03 NON_EXECUTED and T04 BLOCK_REAL_M04_ADMISSION. This is a scoped credential-handoff BLOCK, not a new global STOP.
- No independent reviewer approval is claimed. The old M04 chat's cessation remains UNKNOWN.

## Artifact identities

- reproducer.sh Git blob c66bc9b11fbe5932c6f780b6f117cdf0ff859131, SHA-256 9b80b77ae3caf203f96d01270eec7127781a38132670f697bc8a45449a68e33b.
- terminal.log Git blob 219d85bb14080285d8b50219bb6123aafb6fe7a5, SHA-256 c0f88aa46119313f3a4f94983e2ea82bd02ccdcf691eb9683d349e979a57d48a.
