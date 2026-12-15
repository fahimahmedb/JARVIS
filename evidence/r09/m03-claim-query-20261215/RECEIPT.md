# R09 — M03 run-ledger query cost (DEV-only)

**PASS_SCOPE_R09_M03_CLAIM_CASE_SQL_LOCAL_ONLY / REJECT_AGGREGATE_REWRITE.** New subject, independent of R09 FIND_MANY, grouped wire and M06 native pagination. Exact original graph projector 839c9cec298bece06bfb1636105ae2ca9c245239 from main 9a2d96a4353186d96521db0a35dd71fbed760723. Main advanced to 0ee59d1d5da83eec10079224dc1a7088dee1f148 while testing (six commits, ten changed paths; PR75/77/79 integration, no overlap with this projector); exact original blob reread at new main before publication. PR20 owner branch unchanged at 1b34431d843af8b2e2f3ef557f8ef040b0c5f01c at last GET. Old R09 branches unchanged, no chat cessation asserted. R09 proposes only; M03 owns any integration/review. No host/model/actual board/project/Quant access or schema change.

## Decision and minimal candidate

Existing projector's first SELECT computes two flags: open claim (three non-NULL task columns OR run-ledger EXISTS), and invalid history (independent EXISTS). Compare:
1. original unchanged;
2. bounded MATERIALIZED scoped CTE and single grouped traversal computing both MAX flags;
3. CASE WHEN any existing task claim field IS NOT NULL THEN 1 ELSE original open-ledger EXISTS END, preserving the second EXISTS exactly.

Aggregate variant is **REJECT**: all eleven timed profiles slower, by 19.69–48.66%, despite one traversal. EXPLAIN QUERY PLAN shows materialization, temp B-tree for GROUP BY, automatic covering index for join and temp B-tree for ORDER BY. Original/candidate retain two correlated indexed subqueries. Candidate CASE lazily avoids first traversal when existing claim flag is already known; does not skip independent invalid-history check, change UNKNOWN/recheck semantics, infer proof/quiescence, or add cache/index/permission. Exact candidate blob 9d916b9a97b6e0337aec41e2a69e364bd75c3ce1, three SQL lines changed. Raw SELECT identical to measured claim_case arm, verified by Python AST in challenge.py; exact formatted candidate compiled.

## Sources and execution

Local container Python 3.13.5 x86_64, SQLite 3.46.1. Exact full projector, native_tables.sql c76b9e8ea1918f02019d02e7715610b46fcd7d5f and impact_excerpt.py ae3466fdae146e20b8045cba71dc85a8a9cdbf94 locally rehashed before use. Native Hermes pinned 750c82d8c6ea29fe0d431cd71d4baef86692eb64, kanban_db.py a2d337774b868f194f93f445f844ecc9c4b8d814 lines 980–986: five exact index statements relevant to the three copied tables in native_indexes.sql (local Git blob cc7c4cff410b8872879c705ffd05101ab9682d64); other tables not created. kanban_workflow.py 8f3ca6badbe5c01bca98f693e0b084ef3deeaf98 lines 110–142 read; status-only explicit fixture facade uses exact default statuses. Astra impact excerpt executed with explicit require/label/TopologicalSorter fixture globals. Scope/freshness asserted only by synthetic test. No native workflow import, actual board authorization, solver qualification or mission execution.

PID981 python -B probe.py exit0: 130 functional comparisons over 3 arms, including 96 seeded mixed-history fixtures with independent row flag oracle, indexed/unindexed parity, missing ledger, out-of-scope parents and rows, malformed statuses/types, scope/current refusal, cap101 and read-only transaction. Output equality and UNKNOWN/authority false checked, serialized database unchanged for each compare. Two warmups/arm, 132 triplets (396 timed invocations), 12 per profile with alternating/rotated order. Setup and output comparison outside timing; full project_graph including SQL and impact inside. All eleven profiles equal output; 100 tasks/512 historical runs each is synthetic stress within task-count bound, not observed production load.

Frozen experimental filter (in script before measurements): no median slowdown >10% on any profile, >=5% median gain on >=2 history-heavy profiles. Not a product threshold. CLAIM_CASE passes; AGGREGATE rejects. Median milliseconds and gains:
| Profile | Baseline | Aggregate | CASE | CASE gain |
|---|---:|---:|---:|---:|
| small-clean | 0.087478 | 0.1047035 | 0.084429 | 3.49% |
| small-claim | 0.085475 | 0.1073625 | 0.075741 | 11.39% |
| medium-clean | 0.8281795 | 1.1150505 | 0.8183 | 1.19% |
| medium-early | 0.8287605 | 1.1885385 | 0.8410985 | -1.49% |
| medium-late | 0.9322875 | 1.190005 | 0.8282 | 11.16% |
| medium-claim | 0.835215 | 1.1587495 | 0.551769 | 33.94% |
| large-clean | 16.5924345 | 24.666516 | 16.707158 | -0.69% |
| large-early | 17.247921 | 24.993025 | 17.3669205 | -0.69% |
| large-late | 16.805592 | 24.874385 | 16.7046245 | 0.60% |
| large-claim | 16.8883335 | 24.458255 | 10.596395 | 37.26% |
| foreign-heavy | 0.5850535 | 0.784706 | 0.5767055 | 1.43% |

The early/late labels in timed fixtures describe insertion positions; malformed text-valued starts can sort later under idx_runs_task, so do not claim first-index-position behavior from that benchmark. **Independent challenge** PID1032 python -B challenge.py exit0: 70 exact SELECT comparisons with 0/1/100/1000 history rows, integer starts for controlled index position, zero-valued current_run_id/worker_pid, empty claim_lock (all non-NULL), native-running without fields, early/late and split open/invalid rows, independent flag oracle; both arms equal and DB unchanged. VM steps with progress handler interval1 (not timed): 1000 clean history rows with observed zero-valued claim 21070->14052; with no claim 21071->21063; early open+invalid with claim 93->67, without claim 94->86. Thus second validation is retained and actual skipped work measured. No RSS/peak-memory/energy measurement, no statistical confidence claimed, no real workload mix, actual native board/Oracle or end-to-end mission gain.

## Reproduction

Archive proof.gz.b64 Git blob fd256a708d0893c787a2ba13385a4fd779fce4e2 matches local exactly; gzip SHA256 7a40a38b922d07548a3662acbce7ffc75aec01af7360b5c0e094c9dc78f4c54d. Decode base64/gzip/JSON in private scratch; stage the three exact original files from the base commit and archive members. Preserve logs/results before rerun; make hermes_cli/__init__.py empty. Run python -B probe.py then python -B challenge.py. results_compact.json preserves all 396 timing values and per-profile medians; reconstruct query plans using plans_ref and plan_catalog (deduplication only).
Known archive members and SHA256:
probe.py ae9adb6ee1c8f4d13b912339b25e5136fefb1952850388b69d34768753e08cd2
challenge.py 329f0d10a79d02c01b9b2d81ac598c225aa4d6d0822dedd61142fc744153be9a
native_indexes.sql 260cee454f4f4a40cf6f4f423a629e2a991c12d376855262b7d3e53e7f20cf9a
hermes_cli/kanban_workflow.py f3a1a838ae5a98262dae16a4dcc94cf5446f46daa05cbbe10408f7eb70920ab1
run.log 903d5fd42f6e7b51e2707ee3166da1f28ccb7fbadd2bc44902f6684dbd1a2146
challenge.log f665dc6a3efaab8bfa26b8d56b82214ecb7f55c1a29211bcaec3ca5d8abfb371
challenge_results.json 94a3cb16c0570ced75442aa4bfcf5ae39c6e86d889a7bf3e18cdc6c0a5ca26e2
results_compact.json dee3868586f924286d6fe783b2252cc707acbc2923c5791cfb10f3867791ec3c

**M03 next:** consume exact minimal diff only after independent review and its relevant suite; consider measured workload, not peak %. Keep aggregate rejected. No authority change, no merge/main/ETAT, no runtime admission, no cost. Actual full strategic mission savings UNKNOWN.