# R09 follow-up — streaming constructor LEFT JOIN candidate

This is a new DEV-only constructor candidate. It does not undo the prior finding: the mapping-based batch helper remains PARKED for Store initialization because its Python allocation grows to 48.35× the streaming baseline at 1,000 tasks. This new candidate uses a streaming LEFT JOIN and O(1) Python-side grouping state; it is a separate implementation and is not product code.

## Candidate behavior

constructor-join.py reads tasks and their SUBMITTED events in one ordered LEFT JOIN. It counts matching events as rows stream past, refuses missing or duplicate events with the existing admission-event refusal, and validates the detail digest only when exactly one event exists. Orphan events and NULL event task IDs are ignored, as in the existing per-task lookup. ORDER BY t.id matches the current task-list query plan, which scans the tasks primary-key covering index. No task-ID list or origins dictionary is materialized in Python.

## Semantic challenge

join-bench.py passed 12/12 source-slice challenges: nominal, missing event, duplicate event, malformed JSON, wrong digest, empty detail, orphan event ignored, NULL event ignored, first-failure order, distinct failure types with scrambled insertion order, empty task table, and 901 tasks with one SELECT. The baseline and join candidate produced identical outcomes in each case.

## Same-run three-arm comparison

three-arm-bench.py compared the original streaming per-task loop, the mapping-based batch helper, and the streaming join on the same synthetic databases with interleaved run order. CPython 3.13.5 / SQLite 3.46.1; warm-cache; 6 warmups; pair counts 40, 40, 30, 20, and 12 for 1, 10, 100, 500, and 1,000 tasks.

| Tasks | Baseline median ms | Mapping median ms | Join median ms | SELECTs baseline / mapping / join | Python peak bytes baseline / mapping / join |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.015388 | 0.016755 | 0.015748 | 2 / 2 / 1 | 5,095 / 5,247 / 5,190 |
| 10 | 0.115917 | 0.083739 | 0.097855 | 11 / 2 / 1 | 5,872 / 15,253 / 5,876 |
| 100 | 3.352591 | 1.002095 | 1.190463 | 101 / 2 / 1 | 11,680 / 116,695 / 5,940 |
| 500 | 53.454370 | 4.528023 | 5.232000 | 501 / 2 / 1 | 23,040 / 563,719 / 5,940 |
| 1,000 | 208.857549 | 9.682838 | 11.292317 | 1,001 / 2 / 1 | 23,040 / 1,123,835 / 5,940 |

At one task, neither batching path demonstrates a median latency advantage. At 10–1,000 tasks, the join is substantially faster than the original loop and keeps Python allocation near baseline. The mapping helper remains faster than the join in the same run, but its Python allocation grows sharply. At 1,000 tasks, the join trades about 17% higher median time than mapping for roughly 189× lower Python peak allocation.

## Query plan and storage caveat

The join plan is a scan of tasks using the primary-key covering index plus a search of events using an AUTOMATIC PARTIAL COVERING INDEX on task_id and kind. It does not require a persistent index, and the plan does not report a temporary ORDER BY B-tree. PRAGMA automatic_index is 1. PRAGMA temp_store is 0, and the SQLite build reports TEMP_STORE=1. The automatic index is transient; its actual temp-file/page-cache I/O at production scale was not measured. SQLite C allocations and temp-store I/O are excluded from tracemalloc. M03 must verify the deployed SQLite version, automatic-index setting, and temp-store behavior before adoption.

The synthetic database SHA-256 remained unchanged for every profile; events has no persistent index. No product schema, source, tests, service, or database was changed.

## Decision and handoff

- Mapping-based constructor batching: PARK; do not use it in Store initialization.
- Streaming LEFT JOIN constructor candidate: retain for M03 code-owner review only. Product adoption remains PARK pending deployed SQLite/temp-store qualification and the maintained M03 test suite.
- Workspace.status mapping candidate: remains a separate status-only DEV candidate; it is not replaced by this constructor join.
- Until M03 accepts and verifies the join in its own branch, keep the current constructor loop. R09 does not edit or merge M03 code.
- Mission-level performance remains blocked until an admitted consumer actually uses a selected path and the composed mission is measured.

No STOP, permission, activation, ETAT.md, or production gate was changed.
