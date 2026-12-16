# M03 T5 — objective HEAD drift between validation and effect (DEV evidence only)

**Verdict:** \`PASS_SCOPE_M03_T5_HEAD_DRIFT_INTERLEAVING\` / \`FINDING_T5_OBJECTIVE_HEAD_NOT_BOUND_AT_SUBMIT_OR_CLAIM\` / \`PARK_T5_ADOPTION\`.

## Identity and scope

- Evidence-only branch: \`support/m03-t5-head-drift-20261216\`.
- Branch base: main HEAD \`96195db35b1f5fdc9ee4fe76880913005af80ae5\`.
- This is a separate interleaving challenge, not a rerun of the existing T5 withdrawal witness.
- No product source, product test, ETAT, PR99, main, runtime, Oracle, Quant, real project, permission, quota, STOP, cost or shared effect was changed.
- No takeover/quiescence of the previous M03 chat is claimed; its activity remains UNKNOWN.

## Canonical source pins and comparison

At main \`96195db35b1f5fdc9ee4fe76880913005af80ae5\`:
- \`jarvis/supervisor.py\`: blob \`d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea\`.
- \`jarvis/core.py\`: blob \`c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601\`.
- \`jarvis/memory.py\`: blob \`74fe8113f3512d58450d3342d33ed8cdaebd8d56\`.

At the still-open PR99 DEV head \`a1b8c0c180a0661059223985c967eef91091ef9b\`:
- \`jarvis/supervisor.py\`: blob \`6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de\`.
- \`jarvis/core.py\`: blob \`287a1b9677028362e1f81f05ed6c474952ae3080\`.
- \`jarvis/memory.py\`: blob \`74fe8113f3512d58450d3342d33ed8cdaebd8d56\`.

Source facts:
- Main and PR99 retain the same second \`memory.assert_current(snap)\` before \`Store.submit\`; PR99's additional STOP/event-count check is specific to ESCALATE and does not bind Git HEAD. The tested path is ordinary SELECT.
- \`Store.submit\`'s admission CAS compares the current event count with \`observed_event_count\`; it does not re-read the Git HEAD/manifest.
- \`Store.claim\` selects PENDING tasks without a GitMemory/current-objective lookup. \`Store.run_once\` claims then observes/finishes.
- The task origin records the source snapshot commit, but that recorded commit is not itself a claim-time freshness check.

## Test actually executed

- Runtime: CPython 3.13.5.
- Command: \`python /tmp/m03_t5_head_drift_witness.py\`.
- Four tests, exit 0.
- The witness transcribes the relevant current \`Supervisor.admit_next/cycle\` and Store CAS/claim control-flow into a reduced deterministic model. GitMemory and Store are synthetic doubles; no product package was imported and no external effect occurred.
- Witness: \`witness.py\`, Git blob \`96365b82421393e7018383a56378cc9605af6d06\`, SHA-256 \`41452c96e57480f7989e23c0d5d997ab1f5779ee8eda05b6e43434e5f1c51a3c\`.
- Terminal: \`terminal.log\`, Git blob \`ae8e6a63a64ca1ca322415bb4993a2e6e4f63916\`, SHA-256 \`d787bec7c917ba5d3c5b24d157609c62a8fc3fee467a29ded73b3b0377760359\`.

Observed cases:
1. Drift during staging, before the second \`assert_current\`: blocked; no task/effect.
2. Drift immediately after the second \`assert_current\`, at entry to \`Store.submit\`: the event-count CAS still passes, A2 from v1 is admitted and the synthetic run executes it while current HEAD is v2.
3. Drift after submit but before \`run_once/claim\`: the stored origin still identifies v1; claim does not consult GitMemory and the synthetic run executes A2.
4. A concurrent queue-event change increments the event count and is correctly refused as \`STALE_QUEUE_SNAPSHOT\`.

## Finding

The existing checks close the interval between the first and second HEAD assertions, and the event-count CAS closes a queue-mutation race. They do not close the Git HEAD race after the final assertion, nor do they revalidate objective membership at claim/effect time. The recorded origin is provenance, not a live freshness guarantee.

This is a demonstrated gap in the reduced source-shaped interleaving model, not proof of an external duplicate/real project effect or a full-package defect reproduction. It strengthens the existing T5 finding with a separate time-of-check/time-of-use window; it does not replace the earlier witness that existing PENDING work short-circuits snapshot reconciliation.

## Minimal correction contract (proposal only; not implemented)

- Bind every admitted task to the exact objective version/commit and task membership that authorized it.
- Reconcile withdrawn/superseded tasks before any claim, including already-pending work.
- Revalidate the bound objective version at the claim/effect boundary, with a durable compare-and-set protocol; an event-count CAS alone is insufficient.
- If the version is stale or cannot be authoritatively checked, prevent the effect and use an explicit non-executable/UNKNOWN state; do not silently retry or replay.
- Preserve verified prior receipts and allow independent B work to continue.
- Reuse existing Store/events/receipt machinery; no new queue or registry is proposed here.

## Limits and decision

No source patch or product test was made. No package/full-suite, native runtime, protected oracle, external ledger, Oracle, Quant or project was accessed. No threshold or STOP was changed. The evidence remains DEV-only; T5 adoption remains PARK pending an admissible implementation, full-package regression and a distinct reviewer.
