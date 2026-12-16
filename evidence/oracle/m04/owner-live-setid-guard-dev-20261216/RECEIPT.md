# M04 — OWNER live executable privilege-bit guard

**Verdict:** `PASS_SCOPE_PATCH_AND_TEST_ARTIFACT_CREATED` / `PARK_MAINTAINED_TESTS_PENDING_EXACT_CHECKOUT` / `BLOCK_CREDENTIAL_HANDOFF_WITHOUT_LOADER_METADATA_CLOSURE`.

## Exact base and candidate

- Base `main`: `3223f7651c9ee405b715702c088e43713c59cb93`.
- Candidate branch: `m04/owner-live-setid-guard-code-20261216`, created from that exact main commit.
- `jarvis/owner_document.py` candidate blob: `6ebff6339bb59fda3ecba4135fe7afee4d71d305`.
- New maintained regression test `tests/test_m04_owner_executable_privilege_bits.py` blob: `c0d0aca8cf5bf8c9433748ef1d96be942524eac1`.
- The source change is limited to the OWNER `_trusted_live_gh()` predicate: in addition to root ownership and group/other-write checks, it now rejects `stat.S_ISUID | stat.S_ISGID`.
- Git compare before this receipt: 2 commits ahead / 0 behind, exactly these two paths; no other code, docs, or permissions changed.

## Evidence reused and new verification

- Reused, without replay, the existing evidence-only witness branch `m04/owner-live-setid-guard-20261216` @ `4244b9a2a208785141e022cf44fdcc242599484b`: receipt blob `5b3d2b41531ce02b39b2d71261994aa879863ff7`, witness blob `472716a05c4af00ba73b5acff7338ced10501c03`, terminal blob `be63ad4e356f0386636ca0bb33a140e45cc3ad72`. Its recorded CPython 3.13.5 scratch result is 8/8 assertions: current guard accepted synthetic 04755/02755; proposed guard accepts 0755 and rejects 04755/02755/0775.
- New regression file has five cases: ordinary root-owned executable accepted; setuid, setgid, group/other-writable and non-root-owned executables refused.
- Executed in this session: Python `compile()` on the exact fetched test-file content and the modified guard fragment; both PASS. This is syntax verification only.
- **Not executed:** the new unittest, maintained M04 tests, package suite, full checkout, or live transport. The local runtime was inspected and contains only `/mnt/data/JARVIS-reference.md`; no `.git`, `pyproject.toml`, or JARVIS source checkout exists here. `BLOCK_LOCAL_CHECKOUT_ABSENT`.

## Limits and next action

This branch is a reversible DEV candidate, not an integration or credential admission. No real `/usr/bin/gh`, Popen, credential, network, host, mount, Oracle, Quant, project, service, permission, STOP, deployment or activation was touched. It does not close the separate ELF loader-closure finding (PT_INTERP, DT_NEEDED, RPATH/RUNPATH, AUDIT/DEPAUDIT, FILTER/AUXILIARY), nor `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, or T04 `BLOCK_REAL_M04_ADMISSION`.

Next action: on an exact authorized checkout, run this new test and the maintained M04 owner-document/live-owner regression suite, then reconcile the candidate with the separate reader-ownership branch. Keep credential handoff blocked until the exact executable bytes and complete loader closure are qualified. No PR, rebase, merge or promotion was performed.
