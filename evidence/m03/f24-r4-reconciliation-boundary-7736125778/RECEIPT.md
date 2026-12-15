# M03 — F24/R4 reconciliation boundary (static consumer decision)

**Verdict:** \`PASS_SCOPE_M03_F24_R4_RECONCILIATION_BOUNDARY_STATIC\` / \`NO_CHANGE_REQUIRED_IN_M03_RESTORE_PREFLIGHT\` / \`BLOCK_REMOTE_EFFECT_REPLAY\` / \`PARK_REMOTE_EFFECT_ADAPTER\`.

## Exact state and sources

- Main HEAD at review and publication: \`03549909144c30fbf7551e6e5c5078b7496fa24f\`.
- Canonical M03 comparator \`restore_preflight.py\`: blob \`02111c4ce0315cb591476a25616014a28ca61bf2\`; native excerpt \`native_excerpt.py\`: \`bd2556cfa42ddfe6f66011438f5d6a49beb146ed\`. Both are present at current main.
- M03 local claim-fence integration experiment: \`native_local_claim_fence_integration.py\` blob \`4f668b559764c9831ddf3262d81d68f11cdcb006\`, present only on PR20 head \`4ec8800c1a2054b80ae2b279cf378afd3f4218b7\`; PR20 is still open and unmerged. It adds a local \`expected_claim_lock\` / \`expected_run_id\` / expiry comparison to native task completion. It is not a remote-effect identity proof.
- M06 handoff receipt \`F24_M03_HANDOFF_DEV_20261213.md\`: blob \`3365768f0975d693c4f4124bf8ea1276acb58d9d\`; M06 R4 receipt \`F24_POST_SNAPSHOT_EFFECT_DEV_20261213.md\`: blob \`2069a259d9126c1a57836c7d4ac1f4d032052369\`; R4 driver \`tools/m06_f24_post_snapshot_effect_dev.py\`: blob \`e51711e61306c5eac62378d67da9bd3e1fae5c98\`.
- M06 contract: issue comment \`#7736125778\`; M06 clarification after M05: \`#7736314159\`. The latter states M05's status view retains freshness, execution, stop barrier, quiescence and verified completion at UNKNOWN and is not proof of a remote effect or its absence.

## What the current M03 comparator proves

\`restore_preflight.inspect\` is read-only SQLite/attachment comparison. It:
- returns \`resume_authorized=False\` on both normal and exception paths;
- distinguishes \`CLEAR_COMPARISON_ONLY\` from authorization;
- puts running tasks, residual claims and nonterminal/failed runs into \`reconcile_task_ids\`;
- compares local task, event, run and attachment history, including the task's local idempotency-key field.

It does **not** query a canonical remote target, and its compared schema has no canonical target, request hash or remote result hash. A local idempotency-key field or matching SQLite event is not evidence that the remote effect did or did not occur.

The M03 local claim-fence experiment on PR20 is a local concurrency guard around \`complete_task\`; it checks current run, claim lock and expiry. It cannot prove a remote effect. It is also not merged into main.

## What M06 R4 actually proves

The R4 driver creates a disposable local file target \`fixture-new-v1\` after the snapshot, records an event containing \`idempotency_key\` and \`target_sha256\`, then restores the historical snapshot and confirms:
- the restored comparator returns BLOCK with \`resume_authorized=False\`;
- the current source remains intact;
- loss or same-size alteration of the synthetic target proof remains BLOCK/UNKNOWN;
- no dispatcher or replay is invoked.

This is a useful no-replay witness, not a remote authoritative query. The fixture event has no request hash and no canonical external target identity. It does not prove a real service's idempotency, read consistency, or absence of an in-flight effect.

## M03 decision table

| Evidence at the authoritative target | M03 classification | Permitted interpretation |
|---|---|---|
| Exact same effect and request positively confirmed for the bound scope/task/run/key/target | Reconcile existing effect | Record the existing effect through a qualified native atomic path; never repeat it. |
| Authoritative, sufficiently consistent negative proof for that exact identity **and** old worker/descendants effectively fenced | Candidate for separate admission | A new native claim/run may be considered only after current state is re-read and all other gates pass. Not authorized by this receipt. |
| Target inaccessible, stale, partial, ambiguous, or no proof; M05 status only; PID absent; local event absent | UNKNOWN/BLOCK, reconciliation remains open | No retry, no new claim, no mark-done, no compensation. |
| Same key with conflicting request/result, target or scope mismatch, partial effect | BLOCK/UNKNOWN | Preserve evidence; no replay or automatic compensation. |

The exact effect identity required by M06 is: scope/project, task/run, idempotency key, canonical target, request hash, and result/result hash. Positive proof means the same effect and same request; negative proof must come from the authoritative target, not from absence in a restored SQLite snapshot. Worker and descendants must be fenced before a new claim is even considered. STOP remains prior and is not converted into permission.

## Executed static verification

Fourteen source checks passed against the exact blobs above and the exact M06 handoff comment:
- both comparator return paths retain \`resume_authorized=False\`;
- running tasks, residual claims and nonterminal/failed runs enter reconciliation;
- local comparator fields do not include canonical target/request/result hashes;
- R4 writes a synthetic file and its event contains only idempotency key plus result hash;
- missing/changed synthetic proof returns BLOCK without resume;
- local claim-fence code is local-only and remains on unmerged PR20;
- the handoff's required authoritative identity fields are present;
- main HEAD remained unchanged.

This is static source verification only. No M06/R4 test was rerun, no remote query was executed, and no new code was written to main or ETAT.

## Decision and next gate

No new comparator, registry, queue, retry engine, STOP store or alternate authority is justified. Reuse the current M03 comparator and preserve its conservative \`resume_authorized=False\` boundary. The remote-effect adapter remains PARK until an actual authoritative target read interface, its exact identity binding, and the worker-fencing evidence are admitted and available. Until then, ambiguous effects stay UNKNOWN/BLOCK.

No backup, restore, remote command, dispatcher, new claim, real project, service, model, cost, activation, STOP lift or blocked-request replay occurred.
