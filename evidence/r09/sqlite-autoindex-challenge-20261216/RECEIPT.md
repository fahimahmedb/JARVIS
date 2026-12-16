# R09 — SQLite automatic-index challenge for streaming constructor JOIN

**Disposition:** PASS_SCOPE_SQLITE_AUTO_INDEX_DEPENDENCY_CHALLENGE / PARK_PRODUCT_ADOPTION_AND_REAL_MISSION_PROFILE / UNKNOWN_TARGET_RUNTIME_SETTINGS.

## Scope and authority

Evidence-only, local scratch experiment. This challenges the DEV-only streaming LEFT JOIN constructor candidate already published by R09; it does not change or integrate M03 code. The purpose is to establish whether its performance claim depends on SQLite's automatic-index planner setting.

No product source, maintained test, M03-owned branch, database, service, runtime, model, Oracle resource, Quant resource, project, credential, token, permission, STOP, activation, or ETAT.md was changed. No purchase, dependency, persistent index, migration, schema change, or permanent cache was introduced.

The evidence is on support/r09-sqlite-autoindex-challenge-20261216, created from main HEAD d74c6419e160170af6c64847ea28f0296b097237.

## Canonical pins at execution

- main HEAD: d74c6419e160170af6c64847ea28f0296b097237 (docs(M05): record current parser compatibility with R07 projection).
- ETAT.md blob: d343243c157865a736eb650a199838c7601a3bec.
- AGENTS.md blob: cc8adf9ab5ba620f242f64898aee50464778d1fc.
- MANDAT.md blob: 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- roles/r09-performance-systeme.md blob: bb8e81d935304495ef76dc14297d2fe34375e3c7.
- jarvis/core.py blob: c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- Prior R09 evidence branch HEAD: support/r09-m03-provenance-batch-20261216 @ 7d36366567f1128068a9e6cefb181bf129e8d34a.
- Prior R09 mapping candidate candidate.py blob: cb996f5e2949232936eab7d737c2ef303690fc33.
- Prior R09 streaming join constructor-join.py blob: b26f4456b904b5b249bda7d2eb5d4aed7572ba15.

The current Store.__init__ opens its own SQLite connection and does not explicitly set PRAGMA automatic_index. The actual target SQLite version, compile options, effective connection pragma, and query plan remain unobserved; this experiment does not infer them.

## Method

Executed locally:

bash
python3 -u /tmp/autoindex-challenge.py > /tmp/terminal.log
python3 -m py_compile /tmp/autoindex-challenge.py

Both commands exited 0; total benchmark command elapsed 19.04 seconds. Environment: CPython 3.13.5, SQLite 3.46.1, Linux 6.18.64 x86_64 / glibc 2.41.

The scratch schema is reduced to the exact relevant columns and primary-key shape from current core.py: tasks(id TEXT PRIMARY KEY) and events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL). No persistent index exists on events. Fixtures contain 1, 10, 100, 500, or 1,000 tasks; each has one valid SUBMITTED event and three non-submitted events, plus one orphan and one NULL-task-ID submitted event.

Three source-derived paths were compared:

1. Baseline: current per-task SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED' loop.
2. Mapping: the provenance_many algorithm from the pinned candidate blob (one events scan, O(N) Python mapping).
3. Streaming join: the exact SQL and loop from the pinned constructor-join.py blob (one ordered LEFT JOIN, O(1) Python grouping state).

The source-derived baseline, mapping helper, and join loop are reproduced in the checked-in script; this is not a full package import or execution of Store.__init__. For each profile, PRAGMA automatic_index was explicitly set to 1 or 0 on the scratch connection. Run order was interleaved, with two warmups and pair counts 20, 20, 20, 10, and 6 for the five task counts. Median, p95, SELECT count, and query plan were recorded. Python tracemalloc peak was measured for the automatic_index=ON arm only; it was skipped for the slower OFF arm to avoid measurement overhead. Nominal outputs were checked; four semantic cases (nominal, missing event, duplicate event, malformed JSON) produced matching outcomes across all three paths under both pragma settings. Each timed DB SHA-256 was checked before and after and equality asserted; no journal file remained. PRAGMA temp_store and compile options were recorded.

## Results

### automatic_index=ON

| Tasks | Baseline median ms | Mapping median ms | JOIN median ms | SELECTs baseline / mapping / JOIN | Python peak bytes baseline / mapping / JOIN |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.019345 | 0.021455 | 0.018704 | 2 / 2 / 1 | 5,095 / 5,247 / 5,054 |
| 10 | 0.163393 | 0.110100 | 0.118630 | 11 / 2 / 1 | 7,616 / 15,253 / 5,740 |
| 100 | 4.343319 | 1.184826 | 1.252042 | 101 / 2 / 1 | 12,704 / 116,695 / 5,804 |
| 500 | 71.710789 | 5.745725 | 6.424939 | 501 / 2 / 1 | 23,184 / 563,719 / 5,804 |
| 1,000 | 280.770793 | 11.367351 | 12.353849 | 1,001 / 2 / 1 | 23,184 / 1,123,835 / 5,804 |

At 1,000 tasks the join is about 95.6% faster than the baseline median and uses substantially less Python allocation than mapping. Mapping is slightly faster in this run but has O(N) allocation.

### automatic_index=OFF

| Tasks | Baseline median ms | Mapping median ms | JOIN median ms | SELECTs baseline / mapping / JOIN |
|---:|---:|---:|---:|---:|
| 1 | 0.018430 | 0.020066 | 0.014666 | 2 / 2 / 1 |
| 10 | 0.150687 | 0.112225 | 0.131705 | 11 / 2 / 1 |
| 100 | 7.371592 | 1.329832 | 8.635245 | 101 / 2 / 1 |
| 500 | 101.118669 | 6.809579 | 112.566776 | 501 / 2 / 1 |
| 1,000 | 346.636082 | 20.837100 | 407.981418 | 1,001 / 2 / 1 |

At 100, 500, and 1,000 tasks the join is slower than the original baseline (about 17.1%, 11.3%, and 17.7% respectively). The query plan changes from SEARCH e USING AUTOMATIC PARTIAL COVERING INDEX to SCAN e LEFT-JOIN, exposing a nested scan. The mapping path is faster in this synthetic profile but retains its previously measured O(N) Python allocation cost. Python allocation was not remeasured in this OFF arm.

PRAGMA temp_store returned 0 and the build reported TEMP_STORE=1. This run did not measure temporary-index file/page-cache I/O, so no claim is made about its physical I/O cost.

## Challenge and decision

- **Finding:** the join's performance advantage is conditional on SQLite producing the automatic partial covering index. A one-SELECT count alone is not a sufficient performance oracle.
- **Counterexample:** with automatic_index=OFF, the plan becomes a scan of events for each task; the join regresses against baseline at 100, 500, and 1,000 tasks.
- **Target runtime:** UNKNOWN. The source does not explicitly set automatic_index, but no deployed SQLite runtime or target connection was inspected. The synthetic OFF case is a conditional counterexample, not proof that the target is configured OFF.
- **Decision:** preserve the existing PARK on product adoption. M03 should inspect the actual SQLite version, PRAGMA automatic_index, and EXPLAIN QUERY PLAN on the exact target before considering the candidate. Keep the existing constructor until M03 independently accepts and tests a path. No code change or adoption recommendation is made from this scratch-only result.
- **Next consumer action:** M03 may verify the effective target pragma and query plan in its own admitted environment. R09's mission-level performance gate remains open until an admitted consumer actually uses a selected path and the composed mission is measured with quality/refusal outcomes and M01-owned physical measurements.

No STOP, permission, activation, or production gate was changed.
