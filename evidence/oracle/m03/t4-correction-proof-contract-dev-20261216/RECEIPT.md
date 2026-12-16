# M03 T4 — minimal correction-proof contract (DEV fixture only)

**Verdict:** `PASS_SCOPE_M03_T4_CORRECTION_PROOF_CONTRACT_FIXTURE_ONLY` / `PARK_T4_CONTROLLER_PATCH`.

## Canonical base and exact reused evidence

- Main base: `b5efeaa47ccfcd24d294691df024e0be54174dfc`.
- Current T4 source pins:
  - `jarvis/supervisor.py`: blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
  - `jarvis/model.py`: blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.
  - M03 SFD: blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
  - M03 strategy: blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- Prior T4 counterexample receipt: `m03/t4-cause-bound-retry-20261215`, receipt blob `93b253e1ade063ef601f5ea609a16dba28344f56`, witness `649e115bca7b1c00b4c539ff9b5324a632094b4d`, terminal `739a7f4dda4769436897155267c42d919ac3e036`.
- Reused T3 claim/subject contract: receipt blob `bec5f1f0fb4ba1e08ea6e0506a2535e899dc9b60`, contract witness `887574491438940d3d9fd8bcd6b329175a08fd9a`, terminal `9275444d81c6c51a2c35677c83bd428de730f92f`.

The T4 prior witness already established that a changed source SHA creates a new task ID and can re-admit the same logical X with the same `EXPECTED_RESULT_MISMATCH`, despite no correction evidence. This lot does not rerun that witness. It defines only the next minimal proof contract requested by the T4 receipt and current ETAT.

## Minimal correction proof contract

Reuse T3's stable `claim_id`, subject/assertion binding and separate producer/reviewer/oracle roles. Extend the existing failed receipt/run reference, not a second queue or ledger, with:

1. Stable `claim_id` and exact `failure_ref`, `failure_cause`, failed source SHA and failed evidence digest.
2. A distinct corrected source SHA and exact correction-diff digest.
3. The same fixture, assertion and expected-result identity on both runs.
4. A red run bound to the old source and exact original failure cause.
5. A green run bound to the corrected source and same fixture/expected result, showing that the original cause no longer reproduces.
6. An oracle run bound to the corrected subject, assertion, fixture, expected result and green evidence digest.
7. Producer, reviewer and oracle as separate principals; one existing retry slot consumed once; global STOP blocks regardless of proof.

A changed source SHA alone, a missing red run, a green run with the same failure cause, a different fixture, an unbound diff, missing oracle, self-review, non-independent oracle, exhausted retry slot or STOP must not authorize retry. Missing/unverifiable trust evidence yields UNKNOWN, not a vote or confidence-based fallback.

## Test actually executed

- Witness: `witness.py`, Git blob `7bc4e3238caed88fb3fa0f6f187b0ce2bd0005ce`.
- Terminal: `terminal.log`, Git blob `5eac1420dc0ed04c836822382e2ecb75ae090610`.
- Command: `python3 -I -S -B /tmp/t4-correction-proof-witness.py`, against a scratch copy of the exact remote witness bytes.
- Local Git blob recomputation: `7bc4e3238caed88fb3fa0f6f187b0ce2bd0005ce`, identical to the remote witness blob.
- Environment: CPython 3.13.5, standard library only, no network or external service.
- Result: 15/15 tests, `OK`, exit 0.

Cases: exact red/green/oracle contract; new SHA alone; missing red/oracle; wrong original failure cause; green still failing; fixture mismatch; diff mismatch; self-review; non-independent oracle; oracle evidence mismatch; STOP; exhausted retry; one-use retry; caller-supplied trusted-run index rejected by the interface.

## Challenge and limits

The witness uses a fixed local fixture run index to test the decision contract. That index is not an authenticated external trust source. The run records, identity strings, source/diff digests and oracle result are synthetic; the witness does not read or hash actual corrected source bytes, execute the actual red/green tests, authenticate principals, query a protected run registry, or test JARVIS package/SQLite Store/GitMemory/native runtime.

This limitation is material: the T3 reference-contract witness showed that a caller-supplied `trusted_runs` index and self-asserted identity strings can be fabricated. This T4 fixture rejects a caller-supplied index at its interface, but does not prove that the product has a protected external trust anchor. Therefore this is a contract-fixture PASS only; no retry or product behavior is qualified.

## Decision and next action

- `PASS_SCOPE_M03_T4_CORRECTION_PROOF_CONTRACT_FIXTURE_ONLY`.
- `PARK_T4_CONTROLLER_PATCH` while PR99 remains OPEN/DRAFT and touches shared `core.py`, `model.py`, `supervisor.py`.
- Before any controller change: identify an existing protected run/identity source; do not create a second trust ledger. Then run the red/green pair against the full package and actual Store/GitMemory, with exact source/diff pins and a reviewer distinct from the author.
- If the protected source, run evidence or independent review is unavailable, retain UNKNOWN/BLOCK and do not retry X. Keep T6 budget reserve qualification separate.

No product code, product tests, ETAT, PR20, PR99, main, runtime, Oracle, Quant, real project, permission, quota, STOP or activation was changed by this branch. No merge or promotion requested. No T4 correction branch/claim was visible at preflight; physical activity of other chats remains UNKNOWN.

**Next action:** PARK implementation until PR99 is reconciled and a protected external run/identity source is identified; reuse this minimal contract for the later full-package/Store-GitMemory qualification.
