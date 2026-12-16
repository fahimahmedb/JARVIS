# R09 — M03 SQLite provenance batch-read characterization

**Disposition:** `PASS_SCOPE_LOCAL_COST_CHARACTERIZATION` / `PARK_PRODUCT_ADOPTION_AND_REAL_MISSION_PROFILE` / `NO_CHANGE_REQUIRED_TO_MAIN`.

## Scope and authority

R09 measured one concrete repeated-read cost in the current M03 source. This is an evidence-only experiment on a private scratch SQLite database. It is not a product patch, package test, mission E2E, integration, activation, or admission. No M03-owned source or test file was changed. No `ETAT.md` edit was made: R09 is an experimental contributor, not an M01–M06 milestone owner. The result is transmitted to the M03 consumer through issue #21.

No model, Oracle, Quant-Trade resource, real project, service, network, credential, token, or shared database was accessed. No purchase, dependency, index, migration, schema change, or permanent cache was introduced.

## Canonical source pins at execution

- `main` HEAD: `480c7e7220920af33bbbbdb8556c2a4cda3770e9` (`docs(M01): record tracked systemd link and generator inventory`).
- `ETAT.md` blob: `f6fb9d20a38ae7acbf329556b4270449113d774b`.
- `AGENTS.md` blob: `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- `MANDAT.md` blob: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `roles/r09-performance-systeme.md` blob: `bb8e81d935304495ef76dc14297d2fe34375e3c7`.
- `jarvis/core.py` blob: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `jarvis/pilot.py` blob: `9f36c0d420620c9ff4ff3a883047d98063b44ff0`.
- Relevant source ranges: `core.py` `Store.__init__` 126–127, `Store.provenance` 204–215, `Store.status` 359–375; `pilot.py` `Workspace.status` 81–85.
- Skills read at the same main snapshot: development `b33fb93f5ab4cd12d6f57a8d1fff6aa73adeaa73`; testing `367d240f8b387cf30373a43a514206d7c4d6fc39`; evidence-validation `78654002a6be820171058a71125d776f5f2fb89e`; zero-cost `0b1813e9cb91f07ee1bb1f5e6246771d518fee98`; security `0725171b9e5cc59bcd9fc8a9f48c7c476831e837`; autonomous-execution `6526a7bc85715769e71dd272d4ef3f4222218a73`.

The latest canonical R09 entry remains ETAT line 144 (15 December): mission-level measurement is parked until the relevant sources are integrated and consumed by an admissible route. This lot is independent: it characterizes an M03 local repeated-read path and does not claim to satisfy that mission-level gate.

## Finding and candidate

Current `Store.provenance(task_id)` issues one `SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'` and validates exactly one matching event. `Store.__init__` calls it once per task. `Workspace.status` also builds `origins` by calling it once per task after `Store.status` has returned the snapshot.

The candidate in `candidate.py` performs one read-only `SELECT task_id, detail FROM events WHERE kind='SUBMITTED'`, filters the already-snapshotted task IDs in Python, and parses results in the caller's task order. It preserves the existing missing/duplicate event refusal, JSON/digest validation, empty-detail behavior, and NULL equality behavior. It deliberately skips NULL event task IDs because the existing `task_id=?` query with a bound NULL does not match SQL NULL. It does not change `Store.provenance`'s single-ID use by other callers.

Proposed M03 consumption points only (not changed here): use a batched method for the constructor's all-task validation and for `Workspace.status`'s origins map. Keep single-ID provenance for single-task callers. M03 remains the code owner and must independently review the exact semantics before any integration.

## Executed experiment

Command:

```bash
R09_SCRATCH_ROOT=/tmp/r09-batch-provenance.eiSfuK python3 -I -B bench.py
```

Environment: CPython 3.13.5, SQLite 3.46.1, Linux x86_64. The benchmark uses source-derived SQL and parser logic with a reduced SQLite schema, not a package import. Each synthetic task has one valid `SUBMITTED` event and three non-submitted events; two additional submitted events represent an orphan ID and SQL NULL. No index exists on `events` (`PRAGMA index_list(events)` empty); `EXPLAIN QUERY PLAN` reports `SCAN events` for both query forms.

The test uses warm-cache, alternating AB/BA measurements with 4 warmups. Pair counts are 40 (1 task), 40 (10), 35 (100), 20 (500), and 12 (1,000). `Workspace.status` timing includes the six source-derived snapshot SELECTs plus origins; it excludes the wrapper's scheduler-heartbeat/file-I/O read. Constructor timing covers only the per-task provenance-validation subphase, not the other constructor checks. `tracemalloc` reports Python allocation peak, not RSS.

### Final clean-run measurements

| Tasks | Status baseline / batch median (ms) | Paired median gain | Status SELECTs baseline / batch | Constructor baseline / batch median (ms) | Constructor paired median gain | Constructor SELECTs baseline / batch |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.029649 / 0.031311 | −4.55% | 7 / 7 | 0.014512 / 0.015828 | −9.10% | 2 / 2 |
| 10 | 0.184843 / 0.134028 | +27.80% | 16 / 7 | 0.109928 / 0.081922 | +25.71% | 11 / 2 |
| 100 | 3.509629 / 1.225846 | +64.58% | 106 / 7 | 3.287731 / 1.009185 | +69.79% | 101 / 2 |
| 500 | 56.110299 / 6.554655 | +88.77% | 506 / 7 | 46.808762 / 4.151435 | +91.23% | 501 / 2 |
| 1,000 | 202.334741 / 12.607076 | +93.66% | 1,006 / 7 | 206.840474 / 9.505335 | +95.48% | 1,001 / 2 |

Status p95 baseline/batch (ms): 1 task `0.046889/0.073629`; 10 `0.244112/0.237752`; 100 `4.327847/1.677955`; 500 `63.281367/9.113172`; 1,000 `218.533774/19.693876`.

Constructor p95 baseline/batch (ms): 1 task `0.015262/0.033559`; 10 `0.191083/0.166246`; 100 `5.457304/1.506792`; 500 `62.021891/9.641111`; 1,000 `254.377916/109.954685`.

At one task, the batch path is slower in median and p95 and does not reduce query count. This is a material counterexample: the candidate is not universally beneficial. At 10–1,000 synthetic tasks, median gains increase with task count and the SELECT count falls from N provenance reads to one batch read (plus the unchanged snapshot/task-list queries).

### Challenge and non-mutation checks

14/14 checks passed: nominal output against independently generated expected origins; missing event; duplicate event; malformed JSON; wrong digest; `{}` detail; orphan event ignored; reversed input order; duplicate input ID; empty input (zero SELECTs in both arms); NULL input ID; first-failure order when two tasks are invalid; stale snapshot excludes a task added after the task list was captured; and a 901-ID candidate read completes with one SELECT and no bind-variable limit.

For every timed profile, baseline and candidate status outputs compared equal. The candidate did not create an index or change schema. SHA-256 of each scratch DB was identical before and after the read-only runs; no `-journal` file remained. Peak Python allocations were similar and slightly lower for batch at 10–1,000 tasks; at one task they were slightly higher (9,946 → 10,269 bytes).

`RESULTS.json.gz` is the gzip-compressed `RESULTS.json` emitted by the benchmark and retains the raw timing samples, paired summaries, query plans, query counts, and database hashes. `terminal.log` retains the concise terminal receipt. `SHA256SUMS` pins the evidence files.

## Challenge, limits, and decision

- **Counterexample:** one-task status and constructor paths are slower under batching; no query-count saving occurs at N=1.
- **Workload uncertainty:** the benchmark uses synthetic queues with four events per task. Real task counts, event mix, orphan rate, and call frequency are not established. Scanning every submitted event may be less attractive if the actual queue is tiny or the event table has a different shape.
- **No product acceptance threshold was pre-registered.** The measurements are characterization, not an adoption gate.
- The prior R09 partial-index candidate is not replayed and was not compared in this same run. This receipt does not decide between a permanent index and a one-pass batch read.
- The full JARVIS package, maintained M03 tests, real `Workspace.status`, mission E2E, CPU/RSS/disk behavior, and production/runtime paths were not executed. No quality, user-visible latency, or production gain is claimed.
- M03 owns `core.py` and any integration. The current M03 development branch changes `core.py`; R09 therefore publishes only under its own `evidence/r09/...` path and does not touch M03 product/test paths or branches.

**Decision:** keep the candidate as a reversible DEV-only option. `PARK_PRODUCT_ADOPTION_AND_REAL_MISSION_PROFILE` until M03 independently reviews the semantic equivalence, chooses whether it fits the real queue, and runs its maintained full-checkout tests. R09 may measure the composed mission only after the admitted consumer actually uses the selected path. No merge, rebase, integration, activation, ETAT edit, or STOP change was performed.

## Next consumer action

M03: review `candidate.py` against the pinned `Store.provenance` and its constructor/`Workspace.status` callers; if useful, implement the smallest source change in M03's own branch and run the maintained M03 suite. R09 does not edit or merge that code. After a real consumer uses the path, remeasure the complete admissible mission with quality/refusal outcomes and M01-owned physical measurements correlated in one run.
