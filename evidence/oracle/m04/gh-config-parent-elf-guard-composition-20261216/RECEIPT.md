# M04 — private HOME ancestry + ELF PT_INTERP guard composition

**Verdict:** PASS_SOURCE_COMPOSITION_10_10 / REUSE_PARENT_WITNESS_3_PASS_AND_ELF_WITNESS_7_PASS / PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT / BLOCK_CREDENTIAL_HANDOFF_PENDING_LOADER_METADATA_CLOSURE.

## Canonical pins

- Composition branch: m04/gh-config-parent-elf-guard-composition-20261216.
- Base main: 4f6d9c5ca38447491736fcdb12749a210909ad8d.
- Initial branch HEAD after source and maintained tests: f065c0e43f29a6306cf6267c9367ab1ca1fa6723; 3 ahead / 0 behind, merge-base equals base main. No rebase or merge.
- Main `jarvis/github_document.py` blob before composition: 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- Combined `jarvis/github_document.py` blob: 75e5531029fb783f258b0fb591229f955f07cbb6.
- Parent-chain source reused exactly from `m04/gh-config-parent-guard-dev-20261216`, source blob b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be; prior receipt blob 5585c804095f5fe3ac4d3c18c50d433b60759a84.
- ELF helper source reused exactly from `m04/gh-elf-interpreter-guard-20261216`, source blob 4c4e7fde47f6029841236c73cace84360a1e5df0; prior receipt blob 0460dd7e425d8230fb09b75f894f3c3b841e91a9.
- Maintained tests copied:
  - `tests/test_m04_gh_private_home_parent_guard.py` blob 74525d64c367dea6b52050ba548ae6a1ca84f317.
  - `tests/test_m04_executable_integrity.py` blob 9728490c4214f85fab2d6510e12675b7d601c1fa.

## Minimal composition

The entire current-main `GitHubDocumentReader` class is unchanged. The current-main `GhReadOnlyGet` controller is also unchanged apart from its docstring and two fail-closed checks before the existing HOME/config validation:
1. `_trusted_private_directory_chain(root, os.getuid())` validates the HOME ancestor chain.
2. `_trusted_executable(exe)` validates the executable and bounded recursive ELF `PT_INTERP` chain, returning the canonical path used for `self._gh`.

The parent-chain helper is copied byte-for-byte from its candidate. The ELF constants and helper block (`_ELF_MAX_PROGRAM_HEADERS` through `_trusted_executable`) are copied byte-for-byte from its candidate. Imports `struct` and `sys` are added. Existing root/config owner, mode 0700, symlink, resolution and empty-config checks remain.

## Verification performed in this composition

Static source-composition checks against the exact fetched combined blob: **10/10 PASS**:
1. parent-chain helper exactly equals the parent candidate;
2. ELF helper block exactly equals the ELF candidate;
3. current-main `GitHubDocumentReader` class unchanged;
4. current-main `GhReadOnlyGet` implementation unchanged apart from the documented additions;
5. parent-chain guard called;
6. ELF executable guard called;
7. canonical executable path is used by the transport;
8. required imports are present;
9. root/config mode guard remains;
10. empty config guard remains.

Prior execution evidence reused without replay:
- Parent-chain witness: 3/3 PASS on a temporary filesystem, including sticky /tmp acceptance, 0777 non-sticky parent refusal, and symlink ancestor refusal. Its maintained test syntax was compiled, but the package tests were not run.
- ELF witness: 7/7 PASS on CPython 3.13.5 / Linux x86_64 / UID 0: trusted dynamic ELF, trusted symlink canonicalization, foreign PT_INTERP refusal, interpreter cycle refusal, static ELF acceptance, truncated ELF refusal, and shebang refusal. The maintained test syntax was compiled, but the package tests were not run.
- These are separate prior fragment witnesses; the new 10/10 checks establish source composition, not a new combined runtime execution.

## Limits retained

- The ELF guard covers `PT_INTERP` only. It does not close `DT_FILTER`, `DT_AUXILIARY`, `DT_NEEDED`, `RPATH/RUNPATH`, `AUDIT/DEPAUDIT`, `binfmt_misc`, or full executable provenance. The existing challenge demonstrated the `DT_FILTER/AUXILIARY` gap. Credential handoff remains BLOCKED.
- The parent-chain helper is not a sandbox against the same UID or root; actual runtime caller path remains UNKNOWN.
- Full package tests, full M04 regression, native Hermes dispatch, real `Popen`, real `gh`, token scope, network and target Oracle runtime were not executed.
- No credential, real project, service, permission, STOP, cost, deployment, activation, PR, merge or promotion was touched.
- C2 remains STOP/NON_EXECUTED; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION; N4/N5 remain BLOCK.

## Next action

On an exact authorized Linux DEV checkout, run both maintained tests plus the complete applicable M04 transport regression. Close the remaining ELF dynamic-tag and interpreter-chain counterexamples before any credential handoff. Keep LIVE and promotion parked.


## Counterexample challenge retained — no superficial DT_FILTER/AUX patch

The existing M04 synthetic challenge receipt `58a2107d802df79d7771618a4630534ce39f0ab4` demonstrates that `DT_FILTER` / `DT_AUXILIARY` were present on a root-owned shared object loaded through `DT_NEEDED`, not necessarily on the main executable. A parser that scans only the main ELF's `PT_DYNAMIC` tags would therefore miss the demonstrated path. Closing this requires the exact loaded-object dependency closure (including search-path semantics) or an explicitly admitted static-binary constraint. No main-executable-only tag filter was added because it would create false assurance without changing the credential-handoff BLOCK.


## Post-publication reconciliation

- Latest observed main: a3fa4dc756695652ee994d4f04acfcd550f8cde6; ETAT blob e18e86aa264869b494f7cd289f9f7909bd223116.
- Composition branch HEAD: 374936a17ba3b9fad6034acd16e0df8ef8d30469; 5 ahead / 1 behind; merge-base 4f6d9c5ca38447491736fcdb12749a210909ad8d. No rebase or merge.
- Current main source blobs remain unchanged for this subject: jarvis/github_document.py 13b895e77c469aac565068a063cf4ee0d8c9cd27; current main still lacks both _trusted_private_directory_chain and _trusted_executable. This candidate remains isolated.


## Latest canonical reconciliation

- Main: 881833bdc61f3c2ba280eb3d455889241faa8d4d; ETAT blob 44b2b3a369911e146c2d50186f1a567b0c45b3c0.
- Branch snapshot before this receipt update: b80c9a42c739887c6cf56fb7df25e132d23c1dc4; 6 ahead / 3 behind; merge-base 4f6d9c5ca38447491736fcdb12749a210909ad8d. No rebase or merge.
- Current main source remains unchanged for this subject: jarvis/github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27; both guards remain candidate-only.
