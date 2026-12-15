# Transverse review — M03 T8 bounded escalation (DEV candidate)

Date: 2026-12-15  
Verdict: `PASS_SCOPE_STATIC_B_ONLY_AND_DATABASE_EVENT_ATOMICITY` / `PARK_FILESYSTEM_CACHE_CLEANUP` / `UNKNOWN_OWNER_ESCALATION_DELIVERY` / `BLOCK_FULL_PACKAGE_REGRESSIONS_NOT_EXECUTED` / `PARK_PR99_PENDING_DISTINCT_REVIEW_AND_OWNER_DECISION`

## Scope and authority

Defensive static review of PR #99 only. This is a transverse challenge, not M03 implementation, not a formal GitHub approval, and not an M04 lot.

No code was executed. No vulnerability was reproduced. No Oracle/Mac/Quant runtime, real model, service, real project, external notification, credential, token, or secret was accessed. No source, PR branch, main, ETAT, permission, service, or configuration was modified. No STOP was lifted.

## Canonical pins at review

- Current `main` HEAD: `179f04165cb0705ca08f01c9baf8d81244404877`; compare of this exact SHA to `main` returned `identical`.
- `ETAT.md` blob: `c03a403f3608381f2592f981fa1ba9161ff738cd`.
- `MANDAT.md` blob: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` blob: `60aacdfab4617ce65fbb07360c2ab221e604d411`.
- `ROADMAP.md` blob: `5acf037462fd33c29af5c11c6bb14769a6a65a80`.

Current ETAT retains `BLOCK_RUNTIME_ACCESS`, `BLOCK_REAL_M02`, and the T1 campaign PARK. No runtime access or bypass was attempted.

## Candidate identity and current status

PR #99: https://github.com/fahimahmedb/JARVIS/pull/99  
Branch: `m03/t8-escalation-protocol-dev-20261215`  
Head: `a1b8c0c180a0661059223985c967eef91091ef9b`  
Current compare `main` → PR head: 5 commits ahead / 15 behind, `diverged`; merge base `d8197626e673ef6f91d9372c87bdf6d221765bf8`.  
State: OPEN / DRAFT / unmerged. Formal reviews: 0. PR comments: 0. GitHub Actions workflow runs for the PR head: 0.

The 15 main-only commits since the merge base changed `ETAT.md`, `docs/oracle/m02/04_STRATEGIE_TESTS.md`, and two M02 evidence receipts; the M03 source paths under review were not changed by those main-only commits. This does not replace full base reconciliation.

Current main source remains separate from the candidate: `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, `jarvis/model.py` blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`, `jarvis/supervisor.py` blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`. The T8 candidate is not integrated.

## Static source review

Exact PR-branch pins:

- `jarvis/core.py`: `287a1b9677028362e1f81f05ed6c474952ae3080`.
- `jarvis/model.py`: `2e63ce8b891702331a06efe917f0c867a26dc73c`.
- `jarvis/supervisor.py`: `6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de`.
- `tests/test_supervisor.py`: `5de086d0a2a88b1ff8a2855fd8d571ed348b704e`.
- `tests/test_model.py`: `2df872b7ab35d0fa73ab312622e9e7021d9310f2`.
- `docs/oracle/m03/03_SFD.md`: `88f0443bf56d3e06ea0972f50dd91e0d9607596a`.
- `docs/oracle/m03/04_STRATEGIE_TESTS.md`: `572cf8d2036bbc4cd0a44f891dcdc7aa097c846f`.
- Standalone witness: `ea1df05a974b6083f52c0dd4a01e5a7d7e671f2d`.
- Witness terminal: `99d4c822bb1f316fe3ad9e3f82e3b7ee33cd7b63`.

### Properties supported by the exact source

1. **B-only candidate binding:** `validate_proposal` requires the ESCALATE object to have exactly `decision`, `alternative_task_id`, and `escalation`; B must be present in the current candidate IDs. The shared escalation validator bounds request/reason to 512 UTF-8 bytes, requires 1–8 non-empty required-data strings up to 256 bytes each, and rejects duplicates after whitespace trimming.
2. **GPT-OSS transport mapping:** the structured adapter maps only a catalogued choice code to B, refuses PARK as an ESCALATE alternative, rejects invented choices and unexpected fields, then applies the same internal proposal validator.
3. **Authority and freshness:** the Supervisor selects only B, checks source freshness, global STOP and the event-count snapshot before staging. `Store.submit` rechecks CAS, global STOP and project STOP inside its transaction.
4. **Database atomicity:** `SUBMITTED` and `ESCALATION_REQUESTED` are written in the same SQLite transaction. A failure writing the escalation event rolls back the task row and both events. This is a database transaction guarantee, not a filesystem transaction.

### Counterexample / residual boundary

`Supervisor.stage` writes and links the final fixture file before calling `Store.submit`. If the later CAS/STOP check or event write fails, the exception path returns BLOCK but does not unlink that final cache file. The event-write regression in `tests/test_supervisor.py` checks that task rows and events are empty, but does not assert that the cache directory is empty. The candidate receipt explicitly acknowledges that an inert cache fixture may remain.

The residual is bounded by the current Store path: `Store.claim` selects work only from task rows, and `run_once` executes only a successfully claimed task. A cache file without a task row is therefore not automatically executable through this path. This is not evidence of task admission or execution, but it means filesystem staging and database admission are not one atomic effect. `PARK_FILESYSTEM_CACHE_CLEANUP`: define cleanup/GC or explicitly retain and bound these orphan fixtures; add a regression assertion if empty-cache rollback is part of the contract.

### Escalation delivery is not demonstrated

The candidate persists an `ESCALATION_REQUESTED` event and returns the descriptive fields. The PR receipt/body explicitly state that no OWNER notification occurred. No notification or OWNER response path is added by this diff. Therefore the candidate demonstrates durable escalation recording, not delivery to a human or an OWNER approval loop. Keep `UNKNOWN_OWNER_ESCALATION_DELIVERY`; do not describe this as operational human escalation.

## Test evidence and limits

- The PR receipt reports a standalone SQLite witness with 7/7 PASS on CPython 3.13.5. This transverse review read the exact witness and terminal but did not rerun them; that result remains author-reported, not independently re-executed here.
- Four Supervisor regressions and two GPT-OSS loopback regressions were added. They were not executed according to the PR receipt/body.
- GitHub Actions workflow-run query for the exact PR head returned an empty list.
- No complete checkout or full-package test run was performed in this review.

Thus `BLOCK_FULL_PACKAGE_REGRESSIONS_NOT_EXECUTED` remains for integration. The PR must stay DRAFT until those six regressions and the required project suite are executed against the exact candidate in a checkout, followed by a distinct reviewer.

## Decision and next action

- `PASS_SCOPE_STATIC_B_ONLY_AND_DATABASE_EVENT_ATOMICITY`: the exact source enforces catalog binding for B and transactional task/event recording.
- `PARK_FILESYSTEM_CACHE_CLEANUP`: orphan fixture cleanup is outside the database transaction; automatic execution from an orphan was not found in the reviewed claim path.
- `UNKNOWN_OWNER_ESCALATION_DELIVERY`: no OWNER notification/response loop is demonstrated.
- `BLOCK_FULL_PACKAGE_REGRESSIONS_NOT_EXECUTED`: six added package regressions and full suite have no executed proof.
- `PARK_PR99_PENDING_DISTINCT_REVIEW_AND_OWNER_DECISION`: no formal review, no merge, no activation, no runtime admission.

Next gesture: M03 owner runs the six new regressions and the required full-package suite against this exact head in a checkout, then requests a distinct review. Cache cleanup and OWNER delivery remain separate boundaries before any operational claim. This transverse role does not rebase, approve, merge, or activate PR #99.

This evidence branch contains no ETAT update. The coordinator retains ETAT consolidation authority.
