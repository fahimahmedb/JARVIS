# M04 — OWNER live executable setuid/setgid guard DEV candidate

Date: 2026-12-16

**Verdict:** `PASS_SCOPE_OWNER_LIVE_SETID_GUARD_FRAGMENT` / `BLOCK_FULL_PACKAGE_TEST_NOT_EXECUTED` / `BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE` / `PARK_DISTINCT_REVIEW_AND_LOADER_CLOSURE`.

## Exact identities

- Repository: `fahimahmedb/JARVIS`.
- Branch base: `main@e450ea4fa460cba3b3832d5e97e459f6f113ecf5`.
- Current main at readback: `6aee1a2cd23e6bf9e78dd284738a64a2389c86ce`.
- Baseline `jarvis/owner_document.py`: blob `d799b845013d5b5e3c98d4a777f6da9523e5ee24`.
- Candidate `jarvis/owner_document.py`: blob `6ebff6339bb59fda3ecba4135fe7afee4d71d305`.
- Baseline `tests/test_m04_live_owner.py`: blob `af91024a7d34d1575c4e4c9061585596451689e7`.
- Candidate `tests/test_m04_live_owner.py`: blob `c141fc414fa86379b6cef8a7dd35f01c2b58f4ad`.
- Pre-receipt branch head: `975dd85f3105859b6872446815adad84cc333115`.
- Pre-receipt compare current main → candidate: 5 commits ahead / 2 behind, merge-base `e450ea4fa460cba3b3832d5e97e459f6f113ecf5`; five changed paths, all on this candidate branch. Current main still has the exact baseline source and test blobs above; no rebase was needed for these paths.

## Finding and minimal correction

The OWNER live path `_trusted_live_gh()` checked root ownership and group/other write bits but did not reject `S_ISUID` or `S_ISGID`. Consequently, synthetic modes `04755` and `02755` passed the baseline predicate.

The candidate adds only this condition to the existing refusal predicate:

```python
or info.st_mode & (stat.S_ISUID | stat.S_ISGID)
```

It does not change account selection, executable path, credential input, transport, permission, or activation behavior.

## Verification

- Reproducible witness: `witness.py`, Git blob `522865a3b787bf5d39a915b607d9d4a1c560d209`, SHA-256 `6dc637fce38bff808692b3d9b27157f14052ff6309b24dcd73e3f1874f7965ec`.
- Terminal: `terminal.log`, Git blob `0d4a8e9b5c0ddf8034f8931d32ac11e38a8a43b0`, SHA-256 `2ac7c5363441354cc412ddbf20e54b56956a241afc54787e52551d05036a8ad9`.
- Manifest: `SHA256SUMS`, Git blob `43977eeb49162b2176b3868868f50ee0fe95ca88`.
- Environment: CPython 3.13.5, Linux 6.18.64 x86_64, Git 2.47.3.
- Executed source-fragment witness: 6/6 PASS. It covers normal `0755`, sticky-only `01755`, setuid `04755`, setgid `02755`, combined `06755`, and group-writable `0775`.
- Maintained regression `test_trusted_live_gh_rejects_setid_bits` was added to `tests/test_m04_live_owner.py`; it checks the same six modes with synthetic collaborators. **This maintained package test was not executed.**
- The witness uses the exact guard control flow with synthetic account/path/stat collaborators. It did not import the full JARVIS package or inspect a real executable.

## Limits and decision

This is a DEV candidate only. No real `/usr/bin/gh`, executable bytes, mount flags, `no_new_privs`, effective identity transition, Popen, credential, network, project, Oracle, Quant, service, runtime, or host was inspected or used. No full checkout/package suite was executed. No distinct review of this candidate patch has been obtained.

The finding is closed only in the candidate fragment. Actual host metadata remains UNKNOWN. The credential handoff remains BLOCKED by the separate incomplete ELF/dynamic-loader dependency closure; this change does not satisfy that gate. T03 remains NON_EXECUTED, T04 remains BLOCK_REAL_M04_ADMISSION. No STOP, permission, service, deployment, merge, or activation changed.

Main `ETAT.md` was not written by this isolated lot because M04 is concurrently consolidating a separate scope candidate; this receipt and branch preserve the proof without competing for the shared main state file.

**Next admissible step:** run the maintained M04 live-owner test in an exact DEV checkout, obtain a distinct review, then reconcile the candidate against the current main. Do not hand off a real credential until the executable and complete loader path are independently qualified.


## Readback reconciliation

- Main at reconciliation: `fd2dda84aaa7ec82e932d833ec1b0cce52aea3e2` (newer M04/M02/M06 documentation commits observed).
- The current main source and test still match the exact baseline blobs `d799b845013d5b5e3c98d4a777f6da9523e5ee24` and `af91024a7d34d1575c4e4c9061585596451689e7`; the setid guard is not yet on main.
- Compare main → branch before this addendum: 6 commits ahead / 4 behind, merge-base `e450ea4fa460cba3b3832d5e97e459f6f113ecf5`; exactly six paths (the two candidate code/test files and four evidence files). No rebase or merge performed.
- The newer main commits do not modify either candidate source path. The branch remains isolated; no claim of integration or promotion.


## Collision check against the active LIVE candidate

- The branch ref `m04/owner-document-live-mode-binding-20261216` was read separately; its `jarvis/owner_document.py` blob is `10e6a0f0b7c88a60cfd190b66230a43121e104a7`. Its current `_trusted_live_gh()` still has the baseline owner/mode predicate and does not include `S_ISUID|S_ISGID`.
- Both candidate branches therefore modify the same source path, `jarvis/owner_document.py`, for distinct findings (LIVE reader/transport ownership versus executable privilege bits). No cherry-pick, rebase, merge, or shared-branch write was attempted. Integration must reconcile both changes against the exact active candidate head after its owner completes.
