# M03 T5 — objective withdrawal before effect (DEV evidence only)

**Verdict:** `FAIL_SCOPE_M03_T5_OBJECTIVE_WITHDRAWAL` / `PARK_ADOPTION`.

## Canonical base and source pins

- Main base: `a5126b37317daaf066ae5dfb632be0deaf2ae891` (M03 T6 budget-fixture receipt link; ETAT-only change).
- `jarvis/core.py`: blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `jarvis/supervisor.py`: blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
- `jarvis/memory.py`: blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M03 SFD: blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- M03 strategy: blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- PR99 draft head checked: `a1b8c0c180a0661059223985c967eef91091ef9b`.

T5's specified case: OWNER changes objective A to v2 and withdraws A2 before its effect, while B remains useful. A2 must not execute; valid prior proofs remain; B continues.

## Source observation

At the pinned main source:

1. `Supervisor.admit_next` checks the Store task list before reading any GitMemory snapshot. If any non-stopped project has a `PENDING` or `LEASED` task, it immediately returns `EXISTING_WORK`.
2. `Supervisor.cycle` calls `Store.run_once` regardless of that admission status.
3. `Store.claim` selects any `PENDING` task in a non-stopped project, ordered by project fairness/priority. It has no objective-version filter.
4. The tasks schema has no `objective_version` field and no `WITHDRAWN`/superseded terminal state. `GitMemory.FIELDS` contains op/name/expected/source SHA/label/priority/capability, not objective version.
5. Project-level `Store.stop(A)` prevents A tasks from being claimed but leaves pending A2 as `PENDING`; resuming A makes A2 eligible again. This is a coarse gate, not task neutralization.
6. No task-level cancel/withdraw method is present in the pinned Store API.

The same relevant control-flow was compared with PR99's exact head: `Supervisor.admit_next` early-return block, `Supervisor.cycle`, and Store `claim`, `finish`, `run_once` method bodies are byte-identical between main and PR99. PR99's T8 changes therefore do not resolve this T5 path.

## Test actually executed

Command: `python3 -I -S -B witness.py`

Environment: CPython 3.13.5, standard library only, SQLite `:memory:`, no network or external service.

- 6/6 final witness tests, process exit 0.
- A2 is pending from objective v1; the current A v2 snapshot omits A2 and retains A1; B retains B1.
- The first cycle returns `EXISTING_WORK` without reading either current memory snapshot, then `run_once` claims and executes stale A2. B1 remains pending.
- The next cycle executes B1, but only after the stale A2 execution.
- Project STOP A leaves A2 pending; B can run; RESUME A makes stale A2 eligible again.
- With no pending tasks, the positive control reaches the current snapshots and sees A2 absent. Global STOP blocks all execution.

The first harness draft failed 1/5 because its reduced test table accidentally included an `objective_version` column that the pinned product schema does not contain. This was a witness-fixture defect, corrected before the final run. The final script and terminal log are the corrected run only; the initial harness defect is disclosed here.

**Execution evidence**
- Witness blob: `9f11849a918b4913072ed16c619991ff4f6cf9e3`.
- Witness SHA256: `bde80fb4ed986205b26cf5b03d959e894d1c40d2f7fde697588a0c40f6b2517c`.
- Terminal blob: `85d3fd3f87bda88f0445f14eca399b523724243e`.
- Terminal SHA256: `e9c181e719a9ef42d7269f97e4759b4c02e4be13ae2bfb7401429d807ba0f1a3`.

This is a reduced SQLite/control-flow witness with a synthetic local fixture effect, not a full-package execution, not a real external side effect, not a native runtime test and not proof of actual OWNER event transport.

## Minimal correction contract (proposal only; not implemented)

- Bind each admitted task to the exact objective version/claim that authorized it.
- Before `run_once` can claim existing work, reconcile pending/leased tasks against the latest authoritative objective version.
- An OWNER withdrawal must atomically neutralize the specific not-yet-executed task using a terminal non-executable state/event; a project-wide STOP is not a substitute.
- Preserve already verified receipts and budget already consumed; do not replay completed work.
- Continue independent B work after A2 is withdrawn; global STOP still blocks all.
- Reuse the existing Store/events/receipt path; do not create a new queue or registry.

## Limits and decision

No product code, tests, ETAT, PR20, PR99, main, runtime, Oracle, Quant, real project, permission, quota, STOP, activation or shared effect was changed. PR99 remains OPEN/DRAFT and touches core/supervisor; T5 implementation is PARK pending reconciliation and a distinct reviewer. The product-level T5 guarantee is not established by this witness.


## Current-main reconciliation after test

Main advanced from the test base `a5126b37317daaf066ae5dfb632be0deaf2ae891` to `b5efeaa47ccfcd24d294691df024e0be54174dfc` via an M04 documentation update that changed `ETAT.md` only. The T5 source pins were re-read at the newer main and remain unchanged: core `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, supervisor `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`, memory `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, SFD `99a8fec59204f49cb4bcb69516afae1b39f4db23`, strategy `e03be74f55af497bd16dfaa9f65863d69dd3bea7`. The branch remains three-file evidence-only; no product path changed.
