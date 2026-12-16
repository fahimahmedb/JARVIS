# M03 — lease-backed M04 scope guard (source-derived DEV witness)

Date: 16 décembre 2026  
Branch: m03/lease-backed-m04-scope-guard-20261216  
Base: main@d2f0235f8e636a1106008ac59e32316682d63e48

## Verdict

- PASS_SCOPE_M03_LEASE_TO_M04_CALLBACK_SOURCE_WITNESS_12_OF_12
- FINDING_STORE_ACTIVE_DOES_NOT_BIND_LEASE_PROJECT_FIELD
- FINDING_MUTABLE_LEASE_IDENTITY_REQUIRES_IMMUTABLE_CAPTURE
- LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND
- PARK_M03_M04_SCOPE_HANDOFF_PENDING_PUBLIC_PRODUCER_API_AND_M04_ACCEPTANCE

Evidence-only M03 producer-contract work. No product code, M04 code, PR, main branch, permission, STOP, service, runtime, credential, Oracle, Quant or real project was modified.

## Mandat and ownership

The active M03 mandate remains **Autonomie sans chat, ressources dédiées**. This receipt does not assume the historical coordinator role and does not take ownership of M04 or R07 integration. It provides only an M03-side source contract proposal for the unresolved M03→M04 trusted-scope boundary.

## Question

Can M03 provide M04 with a project-scoped, fresh execution guard by reusing the existing claimed lease and M04's existing is_running callback, without inventing a tuple, a second queue or a new authority?

## Exact source pins

All source files below were re-fetched from main at d2f0235f8e636a1106008ac59e32316682d63e48:

- MANDAT.md: blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- jarvis/core.py: blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
  - Store.stop: lines 220–234.
  - Store.claim: lines 243–287.
  - Store._active: lines 289–298.
- jarvis/supervisor.py: blob d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea.
  - Supervisor.admit_next: lines 56–111.
  - Supervisor.cycle: lines 113–117.
- jarvis/m04_controller.py: blob 044a820bccb84ff87db9744c21e6953feddf1538.
  - guarded_document_controller: lines 16–39 and 44–69.
- jarvis/memory.py: blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56.
  - DocumentGrant is frozen and carries project, commit, sources.
- docs/oracle/m03/03_SFD.md: blob 99a8fec59204f49cb4bcb69516afae1b39f4db23.
- docs/oracle/m03/04_STRATEGIE_TESTS.md: blob e03be74f55af497bd16dfaa9f65863d69dd3bea7.
- Prior R07 source receipt: evidence/r07/m03-status-m04-scope-20261216/RECEIPT.md, blob f46efc319e181f20aa87ad7ae7cf1a1ac135c814.
- M06 consumer reconciliation: evidence/m06/r07-source-derived-bridge-reconciliation-20261216/RECEIPT.md, blob f91f455524fe2991cbfadbdec9cd6e31d02801b5.

## Source findings

1. Store.claim() returns the actual claimed task row, including id, project, owner, generation, status and lease_until. This is a better M03 origin than Store.status() or Supervisor.admit_next() because it identifies one active claim.
2. Store._active(lease, now) reads the task and current project/global STOP state from SQLite. It checks status, owner, generation, expiry, project STOP and global STOP.
3. **Important counterexample:** _active() does not compare the database row's project with the mutable lease["project"] field. A consumer that trusts only the dictionary field can bind a lease for p1 to a grant for p2. The adapter must compare the project read back from _active() with DocumentGrant.project at bind time and on each poll.
4. **Second counterexample:** a callback that closes over the mutable lease dictionary can be retargeted if id, owner and generation are changed to another valid lease in the same project. The witness reproduces this with an intentionally naive control. The corrected candidate captures the immutable tuple (task_id, owner, generation) at bind time and reconstructs a private key for each _active() poll.
5. The canonical M04 guarded_document_controller() already accepts a trusted is_running callback. Its running() wrapper treats false, unknown or exceptions as terminal and latches revocation for that context. The M04 controller documentation explicitly says this helper does not establish atomicity with remote effects, credential isolation or OS STOP.
6. Supervisor.admit_next() returns admission status, task ID, origin and blocks; it does not return a lease or m03_scope. Supervisor.cycle() calls Store.run_once() and does not currently pass the claimed lease to M04. Therefore the producer interface is **not exported or integrated** today.
7. The non-main M04 candidate tested by R07 expects a tuple/list m03_scope; that candidate is not the canonical main controller. This receipt does not endorse or modify that candidate. M03 should not manufacture a tuple to satisfy a divergent consumer.
8. The lease callback below proves only active-claim freshness (owner, generation, expiry and STOP). It does **not** bind a trusted user-request origin or an objective version. The current task schema has no objective_version; T5's objective-withdrawal finding remains separate and open.

## Minimal M03-side contract proposal

At the trusted M03 controller boundary, capture an immutable identity tuple from the exact object returned by Store.claim(): task ID, owner and generation. Do not retain or close over the mutable lease dictionary. On each poll, reconstruct a private lookup key from that tuple, read the active row and require its database-backed project to equal the immutable DocumentGrant.project. Pass a closure as M04's existing is_running argument:

    identity = (lease["id"], lease["owner"], lease["generation"])

    def current_row():
        key = {"id": identity[0], "owner": identity[1], "generation": identity[2]}
        return store._active(key, now())

    row = current_row()
    if row["project"] != grant.project:
        raise Refusal("M03_SCOPE_GRANT_MISMATCH")

    def is_running():
        try:
            return current_row()["project"] == grant.project
        except Refusal:
            return False

The immutable identity tuple and closure remain inside the trusted controller; neither is derived from the model, client/mobile input or grant alone, and neither is exposed as tool arguments. The mutable lease dictionary is not retained. M04's existing sticky latch closes the context after the first false/exception. A future public M03 wrapper may replace direct use of the private _active() method, but that is a product API decision and was not implemented in this evidence-only lot.

This is a proposal for the canonical M04 callback signature only. It requires M04 owner acceptance and a real producer wiring change before it can be called an exported interface.

## Test executed

Environment: CPython 3.13.5.  
Command: python3 -I -S -B m03_lease_scope_witness.py  
Result: Ran 12 tests; 12/12 PASS; exit 0. The earlier 11/11 witness was superseded after the mutable-identity challenge; this 12/12 run is authoritative for the corrected candidate.

The witness uses the exact source bodies of M03 Store.claim, Store.stop, Store._active, and M04's running() latch in a minimal in-memory SQLite fixture. It is a source-slice witness, not a full package import.

Cases:
1. Exact claim lease admitted for the matching project.
2. Cross-project grant refused at bind.
3. Mutable lease["project"] counterexample rejected using the actual Store row.
4. Naive callback retargets to a second active lease after dictionary mutation; corrected immutable-identity callback remains bound to the original task.
5. Exact project STOP/RESUME revokes the old context; a new claim has a different generation.
6. Exact global STOP revokes.
7. Lease expiry fails closed at the exact boundary.
8. Stale generation/owner fails closed.
9. Live project-row drift revokes.
10. M04 revocation latch remains closed after a later true callback.
11. Callback exception fails closed.
12. Missing task row fails closed.

Harness corrections: an initial fixture incorrectly made nullable lease_until NOT NULL; this was corrected to match the M03 schema. A second setup attempt had an over-escaped SAFE_NAME terminator; it was corrected. Neither was a product failure. The final script and terminal are pinned in SHA256SUMS.

## Limits and challenge

- No full JARVIS/Hermes package import or maintained package suite was executed.
- No actual M03 supervisor path exported a lease to M04; no producer/consumer integration was run.
- No binder, reader, transport, HTTP, GitHub GET, model, Oracle, Quant or real project was used.
- No remote effect atomicity or cancellation is established. An in-flight read/effect may outlive a polling boundary; the M04 helper itself documents this limit.
- Request origin and objective-version freshness remain UNKNOWN; this callback must not be promoted as a complete trusted request scope.
- The old M03 chat's physical activity remains UNKNOWN. A later published M03 comment on issue #21 is #7756941028 at 2026-12-16T02:26:03Z (T9×PR99, a separate lot). This proves activity at that time, not current activity or quiescence; this M03→M04 scope lot is independent and does not touch T9/PR99.

## Decision and next action

PASS_SCOPE_M03_LEASE_TO_M04_CALLBACK_SOURCE_WITNESS_12_OF_12 is limited to the source-slice contract above. The mutable-project-field counterexample is real in the inspected method body; the mutable-identity retarget is reproduced by the naive control and rejected by the corrected immutable tuple. The proposed adapter compares the active database row's project with the grant.

Keep BLOCK_M03_SCOPE_INTERFACE_NOT_EXPORTED until:
1. M04 owner accepts this callback contract or supplies a typed alternative;
2. M03 exposes the exact claimed lease through a trusted, non-model-facing producer API;
3. request origin and objective-version freshness are separately resolved;
4. R07 retests the exact producer→consumer composition on an admitted checkout, followed by maintained package regression and distinct review.

No STOP is lifted. BLOCK_RUNTIME_ACCESS, C2, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, and all existing PARK/BLOCK states remain unchanged.
