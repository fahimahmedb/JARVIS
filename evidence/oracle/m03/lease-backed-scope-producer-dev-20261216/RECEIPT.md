# M03 — typed lease-backed scope producer (DEV candidate)

Date: 16 décembre 2026  
Branch: `m03/lease-backed-scope-producer-dev-20261216`  
Base at branch creation: `b9c46a2903f9486bf77e11f99ee4ca429df0eeb8`

## Verdict

- `PASS_SCOPE_M03_TYPED_LEASE_SCOPE_FACTORY_DEV_8_OF_8`
- `PARK_M03_M04_HANDOFF_PENDING_SUPERVISOR_WIRING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN`
- `NO_PROMOTION`

This is an M03-owned, reversible DEV candidate. It does not modify M04, Supervisor orchestration, runtime, permissions, STOP, Oracle, Quant, credentials, or any real project.

## Source and diff

- Product source: `jarvis/core.py`, blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`.
- Maintained tests added: `tests/test_core.py`, blob `fccd5edd90bbccb9e13f99ae159a18be4faf4953`.
- Existing M04 callback contract unchanged: `jarvis/m04_controller.py`, main blob `044a820bccb84ff87db9744c21e6953feddf1538`; it accepts a callable `is_running`.
- Existing `DocumentGrant` unchanged: `jarvis/memory.py`, main blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.

Minimal code change:
1. Add frozen `LeaseScope` with project identity and a live `is_running()` poll.
2. Add public `Store.scope_for_lease(lease, expected_project)`.
3. Validate lease shape and generation; call the existing DB-backed `_active`; require the database row project to equal both the lease project and the expected trusted project.
4. Snapshot task id/owner/generation in the frozen object. Each poll rechecks the current DB row, lease expiry, owner/generation, project STOP and global STOP, and fails closed on a project-row drift.

The object can be passed to the existing M04 callback as `scope.is_running`. It is an in-process typed handle, not a cryptographic capability or proof of caller identity.

## Tests

- CPython 3.13.5, reduced SQLite source-slice witness: **8/8 PASS**, exit 0.
- The witness uses the exact `LeaseScope`, `Store._active` and `Store.scope_for_lease` method bodies from the pinned product source. Claim/STOP/finish and the SQLite schema are reduced fixture collaborators.
- Covered: frozen scope snapshot; mutated lease project; mismatched expected project; malformed input; stale generation; DB project drift; lease expiry; project STOP/RESUME revocation; global STOP/RESUME revocation; completion revocation.
- Witness SHA-256: `b0fa058140815a48649ae5d462dc324ef44e845d6afc1fb1c8eab2b8e57c942e`.
- Terminal SHA-256: `2adafc3d3885fbec03a2ea2c44384529df2e2f3c72289bcc99c2f2d796ef2779`.
- Maintained `tests/test_core.py` now contains eight new tests; **the JARVIS package test suite and those maintained tests were not executed** in this session.

## Limits

- No `Supervisor` path currently retains and exports the exact lease to this API; no end-to-end producer→M04 wiring is claimed.
- M04 owner acceptance of the callback or a typed alternative remains due.
- `expected_project` must be supplied by trusted M03 code from a trusted grant; it must never come from model, mobile or user-controlled input.
- Request origin and objective version remain unbound/UNKNOWN; this scope does not resolve T5 or T8 provenance.
- Polling cannot make a remote effect atomic with STOP or lease expiry. M04's existing controller documents that limitation; credential isolation and OS STOP are not proven.
- The API is a helper for trusted in-process callers, not an external permission or authorization boundary.

## Collision and state

- Current main at last reconciliation: `e19111e5f3bd258a8cf0d0000b50e94711a7d01f`.
- Main's `core.py`, `tests/test_core.py` and `m04_controller.py` blobs remained identical to the branch base; branch compare was 3 ahead / 5 behind, with only `jarvis/core.py` and `tests/test_core.py` changed on this branch.
- PR99 remains OPEN/DRAFT at HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`. This branch was not rebased, merged, or integrated into PR99. File-level overlap on `core.py` remains a reconciliation item.
- The old M03 chat's physical activity remains UNKNOWN; no exclusive takeover or quiescence is claimed.

## Next action

M03 can retain this API candidate. Before integration: M04 accepts the exact callable contract; M03 wires the actual claimed lease through a trusted, non-model-facing Supervisor/controller path; request origin and objective version are resolved separately; then R07 runs the exact producer→consumer composition on an admitted DEV checkout with maintained package regression and distinct review. No runtime, Oracle, real project, or activation before its own admission.
