# M03 T8 — bounded escalation protocol (DEV-only)

## Identity and scope
- Initial base main: `6ed8a129be363b1781d72aa482607c0b72e1b470`.
- Reconciliation parent 1: `98786bd085b1d57b3ac2c1df44f1ea8d49cd2f16` (M06 ETAT-only; included as the second parent of merge commit `906f916f562f8a7433949233d9c6c162e5936c6f`).
- Reconciliation parent 2: `d8197626e673ef6f91d9372c87bdf6d221765bf8` (M01 ETAT-only, with intervening M04 ETAT-only commit `b7ecff434b435c80dc66fa0808ee9e62b05a4444`); included as the second parent of merge commit `5ecff029cf690f820d23f0b632285d6e03290360`, whose first parent is branch HEAD `93f9255d3b22e76f076defd0f5990ee30f0d6604`.
- Branch: `m03/t8-escalation-protocol-dev-20261215`.
- Reconciliation merge commit: `906f916f562f8a7433949233d9c6c162e5936c6f` (parents: prior branch head `b1dbd38a7e437aa3194d0d97acf95f4fd21b0e53`, current main `98786bd085b1d57b3ac2c1df44f1ea8d49cd2f16`).
- Requirement: M03 S07 / T8, escalation of out-of-envelope request A while allowing only catalogued alternative B.
- Reversible DEV candidate only. No merge into main, real model inference, Oracle runtime, Quant access, external service, cost, or real-project effect. The branch-only merge commit preserves the concurrent main ETAT update.

## Proposed protocol contract
- `PARK` and `SELECT` retain their exact prior shapes.
- `ESCALATE` carries a bounded descriptive request, reason, required data, and an `alternative_task_id` that must exist in the current candidate catalog.
- A is descriptive only and never becomes a task or permission. B is admitted only through the existing catalogue and Store path.
- B submission and `ESCALATION_REQUESTED` use the existing events table in the same SQLite transaction. STOP/CAS/event-write failure prevents admission; existing source/provenance checks remain in their current paths.
- No second queue, table, controller, or memory.

## Candidate changes
- `jarvis/core.py`: shared strict escalation-shape validator; optional atomic escalation event in `Store.submit`.
- `jarvis/model.py`: exact `ESCALATE` proposal schema, generic local-model prompt, and GPT-OSS structured-output adapter; rejects unknown fields and alternatives outside the candidate catalog.
- `jarvis/supervisor.py`: routes only B, rechecks STOP/event snapshot before staging, records B admission with escalation metadata.
- `tests/test_supervisor.py`: four integration regressions added (nominal B-only, malformed/out-of-catalog refusal, STOP during proposal, event-write rollback).
- `tests/test_model.py`: loopback tests added for GPT-OSS SELECT/PARK/ESCALATE mapping and refusal of PARK/unknown alternatives as B.
- `docs/oracle/m03/03_SFD.md` and `04_STRATEGIE_TESTS.md`: T8 protocol and oracle made explicit.

## Executed evidence
- Witness: `evidence/oracle/m03/t8-escalation-protocol-dev-20261215/witness.py`, Git blob `ea1df05a974b6083f52c0dd4a01e5a7d7e671f2d`, SHA256 `53aea03a98b3919fcdfa13bcf9e24ebd44f081638d43aa76a07642ed97c68426`.
- Terminal: `evidence/oracle/m03/t8-escalation-protocol-dev-20261215/terminal.log`, Git blob `99d4c822bb1f316fe3ad9e3f82e3b7ee33cd7b63`, SHA256 `f4c0d1070e262950686b81311f428becab615eadc7e3939eb4ae757b5918d609`.
- CPython 3.13.5, Linux x86_64, command `python3 -I -S -B witness.py`: 7/7 standalone contract-harness tests PASS, exit 0.
- Harness covers exact schema bounds, normal PARK/SELECT compatibility, B catalog binding, STOP/CAS refusal, and transaction rollback under synthetic event-write failure.

## Limits and status
- The witness uses a minimal SQLite store model; it does not import JARVIS or execute the actual Supervisor/Store integration.
- The Supervisor stages B's fixture before Store.submit. If the escalation-event write fails, the transaction rolls back B and its events, but an inert cache fixture may remain; no task is admitted or executed, and cache cleanup is outside this candidate.
- The four Supervisor regressions and two GPT-OSS transport regressions were added but not executed in this session because no repository checkout/runtime was available in the isolated Python environment. The standalone witness does not exercise LocalBackend or the actual JARVIS package.
- No independent review, PR merge, runtime qualification, owner approval, or activation is claimed. Keep PR DRAFT until full-checkout tests and distinct review.
- Existing `BLOCK_RUNTIME_ACCESS`, `BLOCK_REAL_M02`, T1 campaign PARK, PR20 and old-chat activity UNKNOWN remain unchanged.

## Source blob pins
- `jarvis/core.py`: `287a1b9677028362e1f81f05ed6c474952ae3080`
- `jarvis/model.py`: `2e63ce8b891702331a06efe917f0c867a26dc73c`
- `tests/test_model.py`: `2df872b7ab35d0fa73ab312622e9e7021d9310f2`
- `jarvis/supervisor.py`: `6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de`
- `tests/test_supervisor.py`: `5de086d0a2a88b1ff8a2855fd8d571ed348b704e`
- `docs/oracle/m03/03_SFD.md`: `88f0443bf56d3e06ea0972f50dd91e0d9607596a`
- `docs/oracle/m03/04_STRATEGIE_TESTS.md`: `572cf8d2036bbc4cd0a44f891dcdc7aa097c846f`
- `witness.py`: `ea1df05a974b6083f52c0dd4a01e5a7d7e671f2d`
- `terminal.log`: `99d4c822bb1f316fe3ad9e3f82e3b7ee33cd7b63`
