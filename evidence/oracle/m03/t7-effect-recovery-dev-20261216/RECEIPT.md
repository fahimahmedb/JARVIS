# M03 T7 — crash after effect, before receipt (DEV evidence only)

**Verdict:** `FAIL_SCOPE_M03_T7_EFFECT_RECEIPT_RECOVERY` / `PARK_ADOPTION`.

## Canonical base and source pins

- Main base: `b5efeaa47ccfcd24d294691df024e0be54174dfc`.
- `jarvis/core.py`: blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `jarvis/supervisor.py`: blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
- `tests/test_core.py`: blob `0303c29c02013be95ea3c1a92c299d8961d25855`.
- M03 SFD: blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- M03 strategy: blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- PR99 draft head checked: `a1b8c0c180a0661059223985c967eef91091ef9b`.

T7's exact SFD case is A1 validated, interruption after A2's effect but before its receipt, with B independent. On recovery, inspect the external synthetic ledger and old claim; close A2 once only if evidence is concordant, otherwise UNKNOWN; never blindly replay A1/A2; preserve budget already committed.

Do not confuse this with the existing L12 `test_T02_T14_real_process_exit_after_read_before_receipt`: that test crashes after reading a local fixture but before receipt, then retries a read-only observation. It does not simulate an external effect that has already happened. `test_expired_lease_retry_limit` checks BLOCK after the retry limit, not external-effect reconciliation. The earlier M03 T7 trajectory comment is also not this exact crash-after-effect case.

## Source observation

- On expired lease, `Store.claim` changes the task to `PENDING` when attempts are below `MAX_ATTEMPTS`, or `BLOCK` at/above the limit; it records `LEASE_EXPIRED` and then selects a pending task. There is no external-ledger lookup before reclaim.
- `Store.run_once` calls local `observe(fixtures, op, input)`, then `finish`. It does not invoke a native external action or pass an idempotency key to an external system.
- `Store.finish` atomically verifies the local fixture proposal and writes the local receipt/event. That transaction cannot be atomic with a native effect that happened before the process crashed.
- `Store.status` reports `external_network=NOT_IMPLEMENTED`. The Store schema has no external effect ledger or idempotency-key reference.
- At the same exact PR99 head, the Store `claim`, `finish` and `run_once` method bodies are byte-identical to main; the T8 draft does not resolve this T7 path.

## Test actually executed

Command: `python3 -I -S -B witness.py`

Environment: CPython 3.13.5, standard library only, SQLite file in a temporary directory, synthetic external-ledger dictionary, no network or external service.

- 5/5 final witness tests, process exit 0.
- A1 begins DONE_VERIFIED with one receipt. A2 is claimed, its synthetic external effect is recorded, then the process exits before `finish`; A2 remains LEASED with no receipt.
- After reopen and lease expiry, the exact retry policy requeues and claims A2 again (generation 2, attempts 2). The synthetic external effect is applied a second time; no ledger check or UNKNOWN transition occurs.
- At the retry limit, A2 becomes BLOCK rather than UNKNOWN; B is still selected after A2 is blocked. A1's verified receipt remains intact.
- Global STOP prevents reclaim but leaves the ambiguous A2 lease unreconciled.

The synthetic external ledger is a test double only. No real external action was executed. This is a reduced SQLite lease-recovery witness, not a full package test, native runtime test, proof of actual duplicate external action, or end-to-end admission.

The first harness draft failed 1/5 because it expected no next lease after A2 exhausted retries, overlooking the independent B task that the Store correctly selected. The assertion was corrected to expect B; this was a witness-fixture defect, not a product test failure. The final script/log are the corrected run; the first draft is disclosed here.

**Execution evidence**
- Witness blob: `cfee88d4f71927101ef82c279f4eb7be6caa18e4`.
- Witness SHA256: `963d1508487bcfeaf21cd41cfd606f028a4c86bcc900f885047a2d8d8f5eccbc`.
- Terminal blob: `be1625f341abbaa3fef978f32f7e705c97369ca4`.
- Terminal SHA256: `1e868be8f85740b5071322fcb8fe505b051d5f5b6982f2e85a39b96ac1938d18`.

## Minimal correction contract (proposal only; not implemented)

1. Persist an idempotency key/claim identity before invoking the native effect, and make the external executor/ledger expose a protected lookup for that exact key.
2. On restart or expired lease, reconcile the external ledger before requeue: concordant effect evidence closes A2 once and writes the receipt; missing/contradictory/ambiguous evidence becomes UNKNOWN and is not replayed.
3. Preserve A1's receipt and budget already committed; do not treat absent receipt as proof that no effect occurred.
4. Keep B eligible independently; global STOP remains a hard gate.
5. Reuse the existing event/receipt path where possible; no new queue or model vote.

## Limits and decision

No product code, tests, ETAT, PR20, PR99, main, runtime, Oracle, Quant, real project, permission, quota, STOP, activation or shared effect was changed. PR99 remains OPEN/DRAFT. T7 product implementation is PARK pending a protected external-ledger/oracle contract, reconciliation with PR99 and distinct review.
