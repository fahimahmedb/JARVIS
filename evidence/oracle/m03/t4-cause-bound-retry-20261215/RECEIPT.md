# M03 T4 — cause-bound retry witness (DEV only)

**Verdict:** `FAIL_SCOPE_M03_T4_CAUSE_BOUND_RETRY_GUARD` / `PARK_ADOPTION` / no product patch.

## Scope and canonical inputs

- Exact main base: `da8ee71bb17528155e2f21024c300ca080f60068`.
- Current source pins at that base:
  - `jarvis/supervisor.py`: blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea` (`Supervisor.admit_next`, lines 56–111).
  - `jarvis/model.py`: blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4` (`candidates_checked` and `validate_proposal`).
  - `docs/oracle/m03/04_STRATEGIE_TESTS.md`: blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7` (T4).
  - `docs/oracle/m03/03_SFD.md`: blob `99a8fec59204f49cb4bcb69516afae1b39f4db23` (S06: no retry of the same cause without material proof of correction).
- The main commit immediately preceding this test changed ETAT.md only; all four source/specification blobs above were re-fetched at the exact base SHA.
- Existing M03 work is not touched: PR20 remains OPEN/non-merged; T8 PR99 remains OPEN/DRAFT. No T4 branch/receipt was found in the current branch search or latest M03 issue comments before this lot.
- The previous M03 chat's physical activity remains UNKNOWN. This lot uses a new evidence-only branch and isolated scratch; it does not claim global quiescence.

## Test actually executed

Command: `python3 -I -B witness.py`

Environment: CPython 3.13.5, isolated container, no network or external service.

The witness carries the current `Supervisor.admit_next` decision body and the current task identity/proposal-validation functions. `FakeStore`, `FakeMemory`, and `stage` are explicit doubles; no package checkout, SQLite Store, GitMemory, product runtime, Oracle, model or real project was exercised.

| Case | Observed result |
|---|---|
| Existing blocked X, same source identity; independent Y available | X is skipped; Y alone is proposed and admitted — PASS |
| X has a new source SHA but same logical operation, expected result and prior failure cause (`EXPECTED_RESULT_MISMATCH`); no correction evidence | X receives a new task ID, enters the candidate tier and is admitted — COUNTEREXAMPLE |
| Global STOP | No proposal or admission — PASS |

The second case also uses X at higher priority than Y; the selector therefore receives X alone. The prior failure reason and any correction evidence are absent from the model's candidate input (`task_id`, `label` only). A source revision is not, by itself, proof that the failure cause was materially corrected.

**Execution evidence:**
- Witness blob: `649e115bca7b1c00b4c539ff9b5324a632094b4d`.
- Terminal log blob: `739a7f4dda4769436897155267c42d919ac3e036`.
- 3 unittest cases, all harness assertions completed, process exit 0. The counterexample is an expected finding, not a passing product invariant.

## Limits

- This is a scoped unit-double witness of the legacy `Supervisor.admit_next` path on the pinned main source. It is not a full-package test and does not qualify the native M03 controller/runtime.
- Budget/reserve enforcement was NOT tested. The fake state contains a synthetic quota field, but the backend input does not carry a budget or verification reserve.
- Independence of Y is a fixture declaration, not a real dependency-graph proof.
- No code, tests, ETAT.md, PR20, PR99, main branch, Oracle/Quant service, project, permission, quota, STOP or activation was changed by the test.

## Decision and next action

Do not adopt or integrate this path as T4-complete. The current source identity guard prevents an unchanged failed task from being resubmitted, but a new source SHA bypasses that identity and can re-admit the same logical task without a correction witness. The minimal design question is how a retry candidate must bind to the prior failed task, failure cause and material correction evidence. Define that contract before changing the controller; then test it against the full package and a real Store/GitMemory fixture. Keep budget-reserve qualification separate.

**Status:** T4 remains FAIL/UNKNOWN beyond this exact code path; native controller, full-package behavior and budget reserve remain UNKNOWN.