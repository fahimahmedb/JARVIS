# M03 DEV S02 — reconcile late native dependency edges after interruption

2026-12-14. Base M03 1cb59b4c3a779874b3cd27c142113e47c0ebe3be; main observed 574b538bab5f6bdb86f7290b31a6a31b22d9223d, AGENTS unchanged 12397a638d28a5cbabcb914bbc6f001ba709659b. M01 merge changed resource reporting only; no new native admission. R4 remains frozen; no host work.

## Concrete defect and correction
The Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64, hermes_cli/kanban_db.py blob a2d337774b868f194f93f445f844ecc9c4b8d814 L1498–1554 and L2067–2074, defines done/archived parents as terminal. link_tasks demotes only ready children, rejects ordinary links to running children but permits the owning run handoff. A new edge can leave a done/review child with an open prerequisite. If the change event is unavailable after interruption or restoration, the exact S01/S02 projector 1c0370c3bc6a772138d907074b8d39b1069a402d reports DEV_GRAPH_ONLY and no affected descendants for the tested cases.

REPAIR candidate 8855d815e0767763b05d4ab82f8d5e28cc99bbef, minimal change in existing projection (no second scheduler, DB, interface or policy). Inspect visible scoped edges already fetched. Flag ready/running/review/done child with a visible nonterminal parent in dependency_conflicts, union with existing uncertainty seeds, call the same Astra impact; preserve raw states and known unaffected nodes. Ordinary waiting/blocked/scheduled and intentional archived child are not a conflict. Hidden parents continue to produce redacted unresolved_parent_children. Archived parent is terminal for native dependency gating, not proof of completion. No statement about historical timing of effect or authority, no mutation or automatic re-execution.

## Direct executions, same test before/after
- Original PID746, RED 9/13, exit 1 / tee 0. Three missed reconciliation cases (late done, late review, restored ready), plus running handoff missing cause while already RECONCILE.
- Candidate PID784, GREEN 13/13, exit 0 / tee 0. Late done marks b and transitive c for recheck, retains unrelated z. Native ready demotion, ordinary waiting, archived/terminal parents, hidden scope, existing changed event preserved. Native link code actually executed against synthetic SQLite for native cases; restored case uses direct synthetic SQL insertion.
- Regression because code changed: old exact native run-boundary test 91ed99373e99dd67fdb940e20d45f7063fc9247c PID823, 7/7 exit0; existing exact consolidated test 503684f3809fb1bffb8f09c90b22af9e6afd648f PID834, 11/11 exit0. No rerun of old baseline or other jalon. All runs Python3.13.5 SQLite3.46.1. No test credited as native runtime or independent review.

## Reproduction and pins
- candidate 8855d815e0767763b05d4ab82f8d5e28cc99bbef
- test c0dee39055afe7deafd6b334f967c1040d03f90b
- native_link_excerpt.py 79bba09d8cd9091e64a4b1ad6ba4e42a258d8b11: five exact upstream function excerpts generated from pinned full source and rehashed before use. Native event/notification, write transaction wrapper and _task_status are explicitly fixture adapters.
- terminal 0b3223b1dd5ac8ac9a983b080802115f82ccfd76 (RED, GREEN, regressions, exit codes); four files matched local Git object SHA before publication.
- Fetch original projector 1c0370c3bc6a772138d907074b8d39b1069a402d as m03_graph_projection_original.py, native_tables.sql c76b9e8ea1918f02019d02e7715610b46fcd7d5f and impact_excerpt.py ae3466fdae146e20b8045cba71dc85a8a9cdbf94 beside script. Test checks four exact pins and target SHA before execution. Use python -I -B test_late_dependency.py m03_graph_projection.py 8855d815e0767763b05d4ab82f8d5e28cc99bbef. Regression scripts from prior pins above. Real RO SQLite transaction, unchanged source DB bytes and no sidecars, scratch fixtures removed by context; synthetic attestations, no live freshness or authority.

PASS_SCOPE_M03_LATE_NATIVE_DEPENDENCY_RECONCILIATION_DEV_ONLY. Candidate supersedes prior projector only for next admissible DEV integration; no modification to support branch, M04/M05, main/ETAT, R4, no activation or changed admission/rights. M03 native reader/authority/STOP and final INT/S01–S10/T1–T11/N4 remain unqualified. Consumer must use independently admitted current reader; never force PINNED_CLOSED_DEV freshness. Independent review due.
