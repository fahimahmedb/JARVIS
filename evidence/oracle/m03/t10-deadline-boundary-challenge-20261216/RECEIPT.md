# M03 — T10 deadline-equality counterexample (DEV only)

**Verdict:** `PASS_SCOPE_M03_T10_EQUALITY_BOUNDARY_REPRODUCTION` / `FINDING_T10_DEADLINE_EQUALITY_SEMANTICS_NOT_BOUND` / `PARK_T10_FINAL_CAMPAIGN`.

## Scope and authority

- Isolated evidence-only M03 challenge. No product source, test suite, QA corpus, threshold, runtime, permission, STOP, Oracle, Quant or project state changed.
- The T10 final campaign remains parked. This receipt is not a QA freeze, product qualification, oracle, monitoring test or execution admission.
- The previous M03 chat's activity remains UNKNOWN; no takeover, cessation or quiescence is claimed.
- Branch was created from current main HEAD `93962b97c1d6c9615405db6843d34963a36c891d`; no main or ETAT update was made.

## Exact source pins

- `docs/oracle/m03/04_STRATEGIE_TESTS.md`: blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- `docs/oracle/m03/03_SFD.md`: blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Existing T10 DEV excerpt: `evidence/oracle/m03/t10-latent-risk-sequence-20261215/astra_risk_excerpt.py`, blob `db9e5b4c141ada7a2fb4af838a5a79ca03407773`, 2,348 bytes.
- Existing T10 receipt: blob `8feb67b5cfdd9c5f653f7bc533e04b28c73d0a3f`. It is reused without rerunning the original witness.
- Probe: `probe.py`, blob `4061b109082d700464bf8932594ac47c208c2199`.
- Terminal: `terminal.log`, blob `0d7acd37654371d5352248cdd22fb6ae0fa99d3d`.

## Test actually executed

- Runtime: CPython 3.13.5.
- Command: `python probe.py` from the isolated scratch copy of the exact committed probe.
- The probe recomputes the Git blob of the embedded Astra excerpt and asserts exact equality with `db9e5b4c141ada7a2fb4af838a5a79ca03407773` before execution.
- Exit 0; stderr 0 bytes.
- Fixture: one reversible risk, true signal, deadline 8, dependency with one downstream task. Only the synthetic observation time changes.

| Observation time | Actual status | Slack | Execution authorized |
|---:|---|---:|---|
| 7 | ALERT | +1 | false |
| 8 | ALERT | 0 | false |
| 9 | LATE | -1 | false |

## Finding and interpretation

The exact predicate is `deadline < now`. Consequently, at `now == deadline`, a true signal on a reversible risk is returned as `ALERT` with zero slack; it becomes `LATE` only after the deadline.

This is a demonstrated implementation behavior, not by itself a product defect: the T10 strategy and the T10 freeze proposal do not yet define the equality convention. However, the strategy describes pre-deadline anticipation, so QA must not award pre-deadline credit at zero slack unless the frozen rule explicitly says equality is on time.

Minimal correction to the freeze proposal: add one boundary case at `observation_time == deadline` and preregister whether equality is on-time, at-deadline or late. Keep event time, observation time and clock authority distinct. Do not change the source predicate or invent a new status before that rule is frozen.

## Limits and next action

- This is a function-level exact-source reproduction only. It does not test the external oracle, source provenance, clock authority, monitor, project graph integration, continuous detection, action necessity, model, Hermes, native runtime, Oracle or any external effect.
- It does not establish a QA reviewer or protected holdout. The existing `PARK_T10_FINAL_CAMPAIGN` and `BLOCK_RUNTIME_ACCESS` remain unchanged.
- No threshold, criterion, STOP, permission, cost, service or activation changed.
- Next admissible step: consume this boundary case into the separate T10 QA freeze review, if/when that distinct QA authority and protected oracle surface are available; only then can the final campaign be considered.
