# R09 follow-up addendum — constructor allocation challenge

**This addendum supersedes only the proposed M03 consumption points and next-consumer action in RECEIPT.md.** The original timing results, 14 semantic challenges, source pins, and non-mutation checks remain unchanged.

## New evidence

A separate source-slice run measured peak Python allocations (tracemalloc) for the constructor provenance-validation subphase. It compares the existing streaming loop with the mapping-based batch helper. This is not RSS and does not include the other Store initialization checks.

| Tasks | Streaming baseline | Mapping batch | Batch / baseline |
|---:|---:|---:|---:|
| 1 | 5,591 B | 5,503 B | 0.98× |
| 10 | 6,272 B | 15,357 B | 2.45× |
| 100 | 14,176 B | 117,823 B | 8.31× |
| 500 | 23,248 B | 564,847 B | 24.30× |
| 1,000 | 23,248 B | 1,123,939 B | 48.35× |

Reproduction: CPython 3.13.5 / SQLite 3.46.1; run `R09_SCRATCH_ROOT=<private-temp-dir> python3 -I -B memory-bench.py`. The exact output is memory-terminal.log; MEMORY.json retains structured values.

## Decision correction

- **PARK constructor batching.** Store.__init__ currently streams task IDs. The mapping-based helper materializes the IDs and origins map, creating a large O(N) Python allocation. Keep the existing constructor loop unchanged; do not trade its SQL time for this memory cost.
- **Retain status-only evaluation.** Workspace.status already materializes the task snapshot and origins mapping. In the first benchmark, its peak Python allocation remained similar/slightly lower at 10–1,000 tasks. The one-task latency counterexample still applies.
- Product adoption remains PARK. The status-only candidate is not integrated, the full M03 suite was not run, and no real queue or mission profile exists.

## Concurrency and source evidence

The pinned Store.submit source inserts the task row and SUBMITTED event within the same Store.tx transaction (BEGIN IMMEDIATE / COMMIT). Duplicate existing-task submission validates the existing provenance and returns NO_CHANGE_REQUIRED without appending another submission event. This supports stable provenance for existing tasks under ordinary API writes. No concurrent-writer stress test was run; out-of-band database mutation remains UNKNOWN.

## Superseding next action

M03 may review candidate.py for Workspace.status only. Keep Store.__init__ streaming validation unchanged. If M03 independently accepts the status-only candidate, implement it on M03's own branch and run the maintained M03 tests. R09 does not edit or merge M03 code. Mission-level performance measurement remains blocked until an admitted consumer actually uses the selected path.

No product source, tests, ETAT.md, STOP, schema, index, database, service, or permission was changed by this follow-up.