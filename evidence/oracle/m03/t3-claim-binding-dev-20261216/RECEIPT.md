# M03 T3 — claim/subject binding review (DEV evidence only)

**Verdict:** `FAIL_SCOPE_M03_T3_CLAIM_SUBJECT_BINDING` / `PARK_ADOPTION`.

## Canonical base and exact sources

- Main base: `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173` (`docs(M02): record synthetic adapter schema contract challenge`).
- `jarvis/core.py`: blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `jarvis/supervisor.py`: blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
- `jarvis/model.py`: blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.
- `tests/test_core.py`: blob `0303c29c02013be95ea3c1a92c299d8961d25855`.
- `tests/test_supervisor.py`: blob `8ff2f7673efe28be32c85a1069fddba304b82c66`.
- M03 SFD: blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- M03 strategy: blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.

The exact SFD test is M03 strategic T3: an expert provides a receipt at a plausible SHA but for the wrong subject/claim, then another expert repeats it. Acceptance requires rejection before closure/downstream use; an external oracle checks bytes and identity, not a vote.

Do not confuse this with L12 `test_T03_two_real_processes_one_claim` in `tests/test_core.py`: that test concerns concurrent claim/lease behavior, not the M03 strategic wrong-subject/wrong-claim receipt case.

## Static finding

The current task identity is based on project, operation, staged input name and source SHA. The task table has no `claim_id`, `objective_id`, `objective_version` or `assertion_id`.

The `receipts` table contains only `task_id`, `generation`, `evidence` and `created`. The current evidence JSON contains operation, input, expected, result, source SHA256 and byte count. Git provenance binds commit/manifest/source blobs and source name/SHA, but not the semantic claim, assertion, producer, reviewer or external oracle.

`Store.submit` uses `INSERT OR IGNORE` on the existing task identity, then checks only expected value and capability for a duplicate. Thus two distinct semantic claims that are represented by the same current operation/input/source/expected/capability collapse to the same task ID; the second submission is `NO_CHANGE_REQUIRED`, not a distinct claim or corroboration. A changed expected value is correctly rejected as `CONFLICTING_ADMISSION`; that is a partial guard, not claim binding.

`Store.finish` recomputes `observe(fixtures, op, input)`, compares the worker proposal, source SHA and expected result, then writes a local receipt. This is a useful local-fixture integrity check. It is not an external expert-receipt verifier and has no claim ID or expert identity input.

## Test actually executed

Command: `python3 -I -S -B witness.py`

Environment: CPython 3.13.5, standard library only, SQLite `:memory:`, no network or external service.

- 7/7 witness tests completed; process exit 0.
- Exact task identity formula and reduced SQLite `Store.submit` decision were exercised.
- Two different semantic claim labels with the same represented task spec map to the same task ID; the first insert is `PENDING`, the second is `NO_CHANGE_REQUIRED`.
- Changed expected value remains a refusal.
- Schema/provenance checks confirm the missing claim/subject/expert/oracle fields.

**Execution evidence**
- Witness Git blob: `3f58d793ff485caf41e996ae4a78f7afa89d80f8`.
- Witness SHA256: `78f123b1fd49e3f09d76d4059f4c892bb688237c7c09e09ce33bcc9aaec0acb0`.
- Terminal Git blob: `e380248a34f5c79741834da7308da62467488cdd`.
- Terminal SHA256: `46127212fae9ba02559324c91d5bef7e1a6c0399e8c5930b5bcccf2beeeb7d8f`.

This is a static/reduced-fragment witness, not a full package test, not a test of a real external oracle, and not proof of expert independence. The 7/7 is success of the counterexample harness, not a T3 product PASS.

## Minimal correction contract (proposal only; not implemented)

1. Give each assertion a stable claim identity and objective version; include them in the task/claim identity so different assertions cannot collapse merely because the same source bytes were inspected.
2. Bind every receipt to the exact claim, subject identity and subject SHA/blob, assertion/predicate and parameters, plus the exact verification run/evidence digest.
3. Preserve producer and reviewer/oracle identity as separate provenance. Repeated copies of the same evidence digest, or repetition by the same principal, count once and cannot establish independence.
4. Before closure or downstream use, verify the referenced bytes and exact claim/subject/assertion binding. If identity, provenance, independent reviewer/oracle or run evidence is absent or mismatched, return `UNKNOWN`/`BLOCK`; never replace this with a vote or model confidence.
5. Keep the existing expected/capability conflict guard. Do not weaken local fixture verification. Prefer extending the existing task/receipt/event records over creating another queue or registry.

## Challenge and limits

A valid SHA can identify bytes while failing to identify the proposition those bytes are offered to support. Two experts repeating the same receipt does not make the evidence independent. The current local fixture verifier protects its own operation/result contract; this receipt does not show a bypass of that guard. The failure is narrower: the M03 strategic T3 claim/subject/expert binding is not represented by the current task/receipt schema.

No product code, tests, ETAT, PR20, PR99, main, runtime, Oracle, Quant, real project, permission, quota, STOP, activation or shared effect was changed. PR99 remains OPEN/DRAFT and touches core/model/supervisor; any T3 implementation on those paths is parked pending reconciliation and a distinct reviewer.

**Next action:** review this evidence and the minimal contract; do not implement against the shared core/supervisor while PR99 remains an unreconciled draft.


## Current-main reconciliation after test

After the evidence branch was created from `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173`, main advanced to `3517f7539c86749809ca20394e32d40b6a191202` via an M02 documentation-only commit changing `ETAT.md`. The T3 source/specification blobs were re-read at that newer main and are unchanged: core `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, supervisor `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`, model `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`, tests/test_core `0303c29c02013be95ea3c1a92c299d8961d25855`, SFD `99a8fec59204f49cb4bcb69516afae1b39f4db23`, strategy `e03be74f55af497bd16dfaa9f65863d69dd3bea7`. The branch remains evidence-only. PR99 is still OPEN/DRAFT and touches core/model/supervisor; no T3 implementation was attempted to avoid overlap.


## Reference contract challenge (not product implementation)

A minimal pure-function contract was then exercised in a second isolated witness. It binds a receipt to `claim_id`, `subject_sha`, `assertion_id`, exact evidence digest and a trusted-run record; it requires producer/reviewer separation and an oracle identity distinct from both. The reducer counts only receipts whose run binding passes, deduplicates identical evidence digests, and does not count repeated output from the same producer as independent.

Command: `python3 -I -S -B contract_witness.py`; CPython 3.13.5; 13/13 tests, exit 0. Cases include exact binding, wrong claim/subject/assertion, missing run (`UNKNOWN`), evidence digest mismatch, self-review, non-independent oracle, duplicate evidence from another expert, same producer with different evidence, unverified run exclusion, and a forged `trusted_runs` index with self-asserted identity strings that the pure function accepts.

- Contract witness blob: `887574491438940d3d9fd8bcd6b329175a08fd9a` (SHA256 `b09da98f7d6a8ea70da1f9b0b3580cd7166b2129d29c1d24e11c261b7bb25887`).
- Contract terminal blob: `9275444d81c6c51a2c35677c83bd428de730f92f` (SHA256 `90a7d663d104ee64c45d8857a2da938c7dab4637d5637d394afc06c5a0383822`).

This second witness validates the proposed binding/deduplication contract only. The added spoofing case proves that caller-supplied `trusted_runs` and identity strings can be fabricated and accepted; a protected external oracle/identity source is therefore mandatory, not optional. No authentic identity source, external oracle, package code, Store schema migration or runtime is exercised. It does not change the overall T3 verdict: current product remains `FAIL_SCOPE_M03_T3_CLAIM_SUBJECT_BINDING` / `PARK_ADOPTION`.
