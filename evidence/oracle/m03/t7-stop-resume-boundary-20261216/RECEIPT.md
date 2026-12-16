# M03 T7 — STOP/RESUME requeues an effect-ambiguous lease (DEV evidence only)

**Verdict:** \`PASS_SCOPE_M03_T7_STOP_RESUME_BOUNDARY\` / \`FINDING_T7_STOP_REQUEUES_AMBIGUOUS_EFFECT\` / \`PARK_T7_ADOPTION\`.

## Identity and scope

- Evidence-only branch: \`support/m03-t7-stop-resume-boundary-20261216\`.
- Branch base: main HEAD \`ba0e05b868fd31e590a2e0458db3c1aee9e4152f\`.
- This is a separate STOP/RESUME boundary challenge, not a rerun of the earlier lease-expiry witness.
- No product source, product test, ETAT, PR99, main, runtime, Oracle, Quant, real project, permission, quota, STOP, cost or shared effect was changed.
- No action was sent to any real STOP control. The previous M03 chat's activity remains UNKNOWN.

## Canonical source pins and comparison

At main \`ba0e05b868fd31e590a2e0458db3c1aee9e4152f\`:
- \`jarvis/core.py\`: blob \`c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601\`.

At the still-open PR99 DEV head \`a1b8c0c180a0661059223985c967eef91091ef9b\`:
- \`jarvis/core.py\`: blob \`287a1b9677028362e1f81f05ed6c474952ae3080\`.

The exact \`Store.stop\`, \`Store.claim\`, \`Store.finish\` and \`Store.run_once\` method bodies were compared: all four are byte-identical between main and PR99. In particular, \`Store.stop(value=True)\` updates every \`LEASED\` task in scope to \`PENDING\`, clears owner/lease, increments generation, and sets \`reason='STOP_REVOKED'\`. \`Store.claim\` later selects \`PENDING\` work when global/project STOP is no longer set; it does not consult an external-effect ledger.

Prior T7 evidence re-used without rerunning:
- Prior receipt blob: \`bd1e3166d10c8fda2f5d0bed017e0dde829fbc1e\`.
- Prior witness blob: \`cfee88d4f71927101ef82c279f4eb7be6caa18e4\`.
- Its \`test_global_stop_blocks_reclaim_but_does_not_reconcile_effect\` directly updates \`control.stopped=1\`; it does not call \`Store.stop(value=True)\`. That direct flag-only test therefore omits the task-requeue side effect of the actual Store method.

## Test actually executed

- Runtime: CPython 3.13.5.
- Command: \`python /tmp/m03_t7_stop_resume_witness.py\`.
- Four tests, exit 0.
- The witness uses reduced SQLite tables and the exact \`Store.stop\` task-transition SQL plus the relevant \`Store.claim\` selection/lease SQL. The external ledger is a synthetic in-memory dictionary. No product package was imported and no external action occurred.
- Witness: \`witness.py\`, Git blob \`eefc83079f45ebdc44ecf7d1fcdaac768ada616a\`, SHA-256 \`8cab9bd6de3842f81cc6a4fa300daf0d0feaa65d4c2986d4e321b1f9721c92b4\`.
- Terminal: \`terminal.log\`, Git blob \`8d747eabce0b6ac54a9e38ee00e66fc408ae4d4d\`, SHA-256 \`dfe4c726c6a8542776a40c52ddb2aaf97f2cf02cd15480b46eff151b3a6d9d4a\`.

Observed sequence:
1. A2 is already \`LEASED\`; the synthetic external effect occurs, but no receipt is written.
2. Calling the actual \`Store.stop(value=True)\` transition moves A2 to \`PENDING\`, clears owner/lease, increments generation, and marks \`STOP_REVOKED\`.
3. While STOP is set, claim returns no task.
4. \`Store.stop(value=False)\` resumes the project/global gate but leaves A2 \`PENDING\`.
5. Claim selects A2 again; the synthetic ledger count becomes 2. No lease-expiry wait is needed.
6. A1's prior verified receipt remains intact and independent B1 remains pending.

A paired state check also shows that Store state after STOP is identical whether the external effect happened before STOP or not. The Store cannot distinguish those two cases from the persisted task row.

## Finding and correction boundary

The prior flag-only STOP test did not cover the actual \`Store.stop\` transition. The actual method revokes an ambiguous lease by requeueing it, rather than quarantining it. After RESUME, a previously completed but unreceipted effect can be attempted again. This is a second duplicate-effect path in addition to lease-expiry reclaim.

This is a demonstrated source-shaped reduced SQLite behavior, not proof that a real external action was duplicated. The synthetic ledger only counts the modeled effect.

Minimal correction contract (proposal only; not implemented):
- A task interrupted while \`LEASED\` must not become automatically executable after STOP if its effect may already have occurred.
- Preserve the hard STOP gate, but quarantine ambiguous in-flight work as \`UNKNOWN\` (or an already-authorized equivalent) pending trusted effect reconciliation; do not automatically return it to \`PENDING\` on RESUME.
- Reconcile using a protected idempotency/effect ledger bound to the exact task/claim before any retry or receipt completion.
- Preserve prior verified receipts and independent B work.
- Do not infer “no effect” from a missing receipt; do not weaken STOP or auto-resume any task.

## Limits and decision

No source patch, ETAT update, product test, full-package suite, native runtime, protected oracle, external ledger, Oracle, Quant or real project was accessed. No threshold, STOP, permission, cost or activation changed. T7 remains PARK pending an admissible implementation, package-level regression, protected effect-oracle contract and distinct reviewer.
