# M04 — bounded verified-document cache for page-budget feasibility

**Verdict:** `FINDING_PAGE_REPLAY_EXCEEDS_128_GET_BUDGET_BY_SOURCE_ANALYSIS` / `PASS_BOUNDED_CACHE_DESIGN_STATIC_REVIEW` / `PARK_PACKAGE_TESTS_PENDING_EXACT_CHECKOUT` / `BLOCK_REAL_ADMISSION_AND_CREDENTIAL_HANDOFF`.

## Pins

- Candidate branch: `m04/document-page-cache-budget-20261216`, created directly from the existing M04 strict-adapter candidate `04d7a8be4997b21ea7089a701b9daa876bc66405`; no rebase, merge or PR.
- Source base: `jarvis/github_document.py` blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`.
- Controller base: `jarvis/m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`.
- Test base: `tests/test_m04_github_reader.py` blob `a9bc739cba5fba73f6582f46c9c63b0e000487d9`.
- New source blob: `jarvis/github_document.py` `2f217d42895268b0c5db85541fe0c1342349d387`.
- New controller blob: `jarvis/m04_controller.py` `b0c5134c6f6ba021173e894953e874b3056a29ab`.
- New maintained test blob: `tests/test_m04_github_reader.py` `302a680f93dce97a8919b2db4b2ec12b119366b3`.
- Feasibility inventory pinned to main `23c222c0f35469c5dc1853d95865d6403aeaaad7`; all seven source blob SHAs below match the exact commit tree.

## Finding: full page retrieval exceeds the current GET cap

The current M04 reader uses `DOCUMENT_SEGMENT_BYTES=16384`; the M04 transport caps `max_calls` at 128. The controller creates one `GitHubDocumentReader` for the whole bound session and enables verified tree caching, but `read_document()` still re-fetches the commit and blob on every page request. It also checks `refs/heads/main` before and after each read.

The BA preparation source set at the pinned main commit is:

| Source | Blob | UTF-8 bytes | Pages |
|---|---|---:|---:|
| `MANDAT.md` | `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` | 9,306 | 1 |
| `ROADMAP.md` | `5acf037462fd33c29af5c11c6bb14769a6a65a80` | 9,702 | 1 |
| `ETAT.md` | `2afbb5b463d91fa7fdb0546790891c7b36bc1294` | 573,712 | 36 |
| `docs/oracle/reuse/CAPABILITES.md` | `292b90a097f14dd2f5811b6e38d1507a2f32f4c2` | 13,688 | 1 |
| `docs/lot-06/03_SFD.md` | `a870ee27a87c52ef059841e33320a7b4b483a857` | 1,219 | 1 |
| `evidence/lot-06/DELIVERY.md` | `01998dc3f3549690076524bd1a617465b5f13f19` | 559 | 1 |
| `evidence/lot-06/tests-focused.log` | `2dba354fc995cfc58b8f44f3fd752fc71442d236` | 565 | 1 |
| **Total** |  | **608,751** | **42** |

All seven file blobs matched the recursive Git tree for the pinned commit. The 42-page count is within the per-document 65-segment bound and the aggregate raw source bytes fit within a 1 MiB session cache.

Each uncached page read costs four base GETs (HEAD before, commit, blob, HEAD after) plus any not-yet-cached tree lookup. The seven paths require seven unique tree objects with the current tree cache. Therefore a complete 42-page pass costs at least `42*4+7=175` GETs, above the 128 cap. `ETAT.md` alone costs `36*4+1=145` GETs. Page responses include `segment_count`, so this calculation does not add separate search calls to discover page counts.

## Minimal correction candidate

- Add opt-in `cache_verified_documents` to `GitHubDocumentReader`.
- Cache only already hash-verified immutable `PinnedDocument` objects, keyed by `(project, commit, path, blob)`.
- Bound the LRU to 20 documents and 1 MiB of verified source bytes; no disk persistence.
- Keep both HEAD checks on every cache hit. If HEAD drift is observed, clear the document cache and refuse.
- Serialize cache-enabled `read_document()` calls with a per-reader lock. A review challenge found that lookup/insert locks alone still permit parallel first-miss duplicate blob fetches; serialization ensures one verified load precedes parallel page hits.
- Enable the cache only in the controller-owned M04 context. Its reader instance is already retained for the bound session and released when that context closes.
- Preserve the existing request and page response schema; search results still honestly report `model_coverage=EXCERPTS_ONLY`.

With the cache, first access to each of the seven sources costs four base GETs plus seven unique tree GETs; the remaining 35 page requests cost two HEAD GETs each: `7*4+7+35*2=105` GETs. This leaves 23 calls under the hard cap. This is a static call-graph calculation, not an observed transport run. The added read lock closes the concurrent cache-miss duplication identified during challenge; the concurrency regression is added but remains unexecuted.

## Tests and verification status

Seven maintained tests were added:
1. cache hit reuses the same verified document and still performs two HEAD checks;
2. HEAD drift on a cache hit refuses and clears the cache;
3. byte-bounded LRU eviction;
4. default-disabled compatibility;
5. cache key includes the exact blob pin;
6. concurrent first reads serialize and issue only one blob GET;
7. synthetic seven-source, 44-page walk verifies the 109-GET budget against the 128 cap.

**Not executed:** package unittest, controller suite, full M04 suite, native Hermes session, live transport or the new seven-source 43-page test. The test is maintained but not run here. The current container has no JARVIS checkout, `.git` or `pyproject.toml`; only the project reference and prior witness artifacts are present. No claim of test PASS is made.

## Limits and next action

This candidate addresses a source-derived GET-budget shortfall only. It does not prove native runtime/model coverage, the real `Supervisor.cycle()` callsite, request origin, `objective_version`, runtime thread affinity, credential scope, executable loader closure or real-project admission. The strict LeaseScope adapter remains a separate DEV candidate. The full ELF dependency closure finding remains open.

Next: on the exact authorized DEV checkout, run `tests/test_m04_github_reader.py` and the controller/M04 regressions; verify actual GET counts with the same reader instance and a pinned synthetic source set; obtain a distinct review before any integration. Keep C2 STOP, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION and N4/N5 BLOCK. No real token, gh binary, network, Oracle, Quant, project, service, permission, cost or activation was used.


## Addendum — revalidation against newer main

A fresh reconciliation at main `894ee86dda7fe4d1d0f1e86893a7b74f097da100` shows eight commits since the original inventory snapshot `23c222c0f35469c5dc1853d95865d6403aeaaad7`; the compare changes only `ETAT.md`. The reader, controller and memory source blobs on main remain respectively `13b895e77c469aac565068a063cf4ee0d8c9cd27`, `044a820bccb84ff87db9744c21e6953feddf1538`, and `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.

The same seven-source inventory was re-fetched at the exact newer main and every blob again matched its recursive tree entry. Only ETAT changed:
- ETAT blob: `eecdd2bac1930f16322747f3c2f1d73649492eec`, 590,443 UTF-8 bytes, 1,001 lines, 37 pages.
- Seven-source total: 625,482 UTF-8 bytes, 43 pages; still below the 1 MiB content-cache bound.
- Without content cache: `43*4+7=179` GETs; ETAT alone `37*4+1=149`.
- With the bounded cache and serialized cache misses: `7*4+7+36*2=107` GETs, leaving 21 under the 128-call cap.

The candidate branch remains isolated at `82ac5adf21e81ce8a5fabf81bf88b3554c75a7c3`; compare to main `894ee86dda7fe4d1d0f1e86893a7b74f097da100` is 32 ahead / 41 behind, diverged, merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`. No rebase, merge or PR. This addendum refreshes the source-size and budget calculation only; it does not change the unexecuted package-test status or any admission gate.


## Addendum — current-main revalidation

Revalidated against current main `a4b6477765ea68a582e26a22e2b3890a1314e4f9`:
- The compare from main `894ee86dda7fe4d1d0f1e86893a7b74f097da100` adds only `ETAT.md` and the M05 PR94 reconciliation receipt.
- Current `ETAT.md` blob is `4ee89cbb86fa01b08664764aacec07760607f005`: 593,225 UTF-8 bytes, 1,009 lines, 37 pages.
- The other six BA source blobs still match the exact current main tree. The current seven-source total is 628,264 bytes and 43 pages, within the 1 MiB cache bound.
- The main code blobs remain unchanged: `core.py=c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, `supervisor.py=d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`, `memory.py=74fe8113f3512d58450d3342d33ed8cdaebd8d56`, `github_document.py=13b895e77c469aac565068a063cf4ee0d8c9cd27`, `m04_controller.py=044a820bccb84ff87db9744c21e6953feddf1538`, `hermes_document.py=e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Updated budget remains: uncached `43*4+7=179` GETs; cached and serialized `7*4+7+36*2=107` GETs; 21-call headroom. The page count is unchanged from the prior addendum, so no code or budget change was required.

The branch's current head after this receipt update is `b123f6fd23c87e7bc73e61857ea4870548efa0de`; comparison to current main is 33 ahead / 44 behind, diverged at merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`. This supersedes the earlier branch-head and 894ee86 snapshot lines above. No rebase, merge or PR.


## Addendum — latest main and receipt-head correction

A further read-only reconciliation found current main `d30709e9ba7d16230f6c881c1729d77a3f572ee3`. Since `a4b6477765ea68a582e26a22e2b3890a1314e4f9`, only `ETAT.md` changed (one commit, two added lines); the seven-source page count is unchanged:
- ETAT blob `05316344b1ac986be720373456182bb9be4d9aee`: 595,124 UTF-8 bytes, 1,011 lines, 37 pages.
- Seven-source total: 630,163 bytes / 43 pages.
- Budget remains 179 GET uncached versus 107 GET with the bounded, serialized cache; 21-call headroom.
- The M04 source blobs verified at `a4b647...` remain unchanged because the intervening compare changes only ETAT.

At this addendum's creation, the branch pre-update head was `c65d831baf5dd50441f4845173b04bc687ee6d09`; its compare to main `d30709e9ba7d16230f6c881c1729d77a3f572ee3` was 34 ahead / 45 behind, diverged at `a40c9a76508f0b7defc8661a3606370dad1afe4b`. This receipt-only commit supersedes the earlier branch-head snapshot. Read the live ref for the post-commit SHA. No code, tests or admission status changed in this addendum.


## Addendum — current-main source growth and updated page-walk test

Revalidated at main `f46e3fef3e84932f12b2b665227a142e97c0cad2`. Since main `d30709e9ba7d16230f6c881c1729d77a3f572ee3`, only `ETAT.md` changed (32 additions, one deletion); the other six source files and all M04 code blobs remain unchanged.
- Current ETAT blob: `320f3625f91341667d1e806614334b48af970791`, 606,703 UTF-8 bytes, 1,043 lines, 38 pages.
- Current seven-source set: 641,742 bytes / 44 pages, still below the 1 MiB session cache.
- Uncached budget: `44*4+7=183` GETs; ETAT alone `38*4+1=153`.
- Bounded, serialized cache budget: `7*4+7+37*2=109` GETs, leaving 19 under the 128-call cap.

The maintained synthetic full-page test has been refreshed to the current source-size envelope: 44 pages, 109 GETs, 641,742 cached bytes. It remains **NOT EXECUTED**; only its earlier syntax fragments were compiled. No runtime qualification is inferred.

At this addendum's creation, the candidate pre-update head was `f92be2ddb8ab19849173f7d37b863c030b91e7e2`; comparison to main `f46e3fef3e84932f12b2b665227a142e97c0cad2` was 36 ahead / 50 behind, diverged at `a40c9a76508f0b7defc8661a3606370dad1afe4b`. This receipt/test-only commit supersedes the earlier 43-page/107-GET test envelope. No rebase, merge or PR.
