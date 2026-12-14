# M03 — Restore quarantine to S02 projection, DEV only

2026-12-14. CONNECT on main 56d606d43499183b251c5bf94bc0cd2ab14ac115; evidence branch based on 57ce607b7d945dd13282e8048ce04f82a6b47f41 (concurrent M01 merge). PR32 and PR39 already merged, no replay of their historical suites.

Exact locally verified inputs from main:
- restore_preflight.py 02111c4ce0315cb591476a25616014a28ca61bf2
- native_excerpt.py bd2556cfa42ddfe6f66011438f5d6a49beb146ed
- late-dependency-dev/m03_graph_projection.py 8855d815e0767763b05d4ab82f8d5e28cc99bbef
- late-dependency-dev/impact_excerpt.py ae3466fdae146e20b8045cba71dc85a8a9cdbf94
- late-dependency-dev/native_tables.sql c76b9e8ea1918f02019d02e7715610b46fcd7d5f

Actual SQLite online backup and native scrub excerpt, exact read-only comparator and projector. Native DDL of three tables, fixture extra four tables, completion_contract additive column, imported event and project binding are explicitly synthetic adapters, not full import or new authority. First PID435 exit1 before first assertion; PID460 diagnostic identified absent completion_contract in DDL excerpt; added fixture column only, no product change. First attempt source and partial stdout archived; diagnostic stderr was not captured to file.

PID484 Python3.13.5 SQLite3.46.1 exit0, 5/5 source pins, 6/6 new contrasts:
1. Native scrub removes project_id, comparison CLEAR_COMPARISON_ONLY but S02 UNKNOWN even on old and proposed new project identifiers.
2. Partial fixture rebind z (1/4) yields DEV_GRAPH_ONLY and graph_complete_within_scope=true over z alone, while quarantine comparison BLOCK. Do not equate complete visible scope with full restored board.
3. Explicit omitted changed seed b yields UNKNOWN, not silently dropped.
4. Full fixture rebind reveals late edge b and transitive c; RECONCILE, quarantine comparator still BLOCK because local identities no longer scrubbed.
5. Missing scope, missing freshness or wrong tenant each returns UNKNOWN.
6. Interrupted run scrub -> comparison BLOCK with a in reconcile_task_ids; graph without seed is DEV_GRAPH_ONLY, with a seed recheck=[a] yet status remains DEV_GRAPH_ONLY. Do not discard upstream BLOCK or infer resume from projection status.

All reports preserve resume_authorized/execution_authorized=false; verified_completion/quiescence UNKNOWN. Before/after DB bytes unchanged by readers, only explicitly synthetic writes and no sidecars. Fixture directories removed. Archive 54d195b196f8d0c4723a1d5ce38b73b6ba30560d verified exact after GitHub upload; test script 6328713fd1021e91e9e9b791e3dda2260c7e50b2, stdout+exit 275f8619ddd3c94f2701f603edcdb8a8913e3ace. Initial script d14c65b33085123d5d4496ec7eacc93af970bf93; partial log 16a891475dfe7978cce4b149d555dc37a1201057.

Reproduction: decode handoff-proof.json.gz.b64 as base64 -> gzip -> JSON filename-to-text. Place the five exact sources above alongside test_restore_projection_handoff.py (all basename names); verify pins and run python -B test_restore_projection_handoff.py in disposable scratch. Do not execute against an actual board.

PASS_SCOPE_M03_RESTORE_TO_S02_HANDOFF_DEV_ONLY. NO_CHANGE_REQUIRED for these two candidates in this scope. Consumer order: quarantined comparison and preserved BLOCK/reconciliation, separately admitted project/scope and fresh native reader with attested mapping, then S02 projection; carry eligible reconciliation seeds without loss. No authority follows from comparison, projector boolean inputs or partial graph. No invented live mapping or second gate/scheduler. R4 remains frozen; no hote/real project/rights/cost/activation. No main/ETAT mutation; no self-review.
