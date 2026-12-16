# M06 — consommation R07 M03 status → M04 scope/STOP guard

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_R07_STATUS_SCOPE_EVIDENCE_CONSUMED` / `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED` / `PARK_F29_NATIVE_BRIDGE_AND_RUNTIME` / `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL` / `NO_PROMOTION`.

## Canon and source identities

- Main base for this evidence-only consumer branch: `e39d028587001fe3d127dddc77b7f9c504c0f224`.
- ETAT blob at base: `7b01460a515d4cf6da32fde052c851901b095354`.
- R07 producer branch: `support/r07-m03-status-m04-scope-20261216`, HEAD `3b7875f37b0ba39e610d76a698ac1fed37d7358f`.
- R07 receipt blob: `f46efc319e181f20aa87ad7ae7cf1a1ac135c814`.
- R07 source pins blob: `0e55600e6026db97c5473b93c5a064a905ef6a1e`.
- R07 witness blob: `05d11d9aa389c875e40c417ba94ffc7ffd9d4a2f`, SHA-256 `055a2a545b2f8f74a01eb2486cd3373b416ff4bca4afcd554b90ee1ceb26c46a`, 13,902 bytes.
- R07 terminal blob: `ad24c4719a0c04b0a016840e39e26036bc033683`, SHA-256 `e88f12e895702916146419491180ee8d52eb480ddbbc06c80f7c9ce0a1916e5f`.
- R07 compare to current main at consumption: 1 commit ahead / 3 behind; exactly four evidence files added, no product source or ETAT changed on the producer branch.

Current main source blobs re-fetched at consumption:
- `jarvis/core.py`: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `jarvis/supervisor.py`: `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
- `jarvis/m04_controller.py`: `044a820bccb84ff87db9744c21e6953feddf1538`.
- `jarvis/hermes_document.py`: `e77afaed5b0722eb708af82a577d1851cda19d8b`.

The exact M04 candidate tested by R07 remains on `m04/controller-m03-project-binding-20261216` HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, test blob `4aca563e93969bab07b9b9713072bf7b6648f237`. It is still divergent from current main (16 commits ahead / 91 behind at this recheck), not integrated.

## Consumer reading — no replay

The R07 producer terminal reports CPython 3.13.5, isolated `python -I -S witness.py`, exit 0. M06 did not execute or replay the witness.

The source-derived witness/terminal establish within their bounded fixture:
- M03 `Store.status/_snapshot` output is a status dictionary and does not contain `m03_scope`.
- M03 `Supervisor.admit_next` output contains status/task_id/origin/blocks but no scope.
- Passing the actual M03 status dictionary directly to the M04 candidate guard is refused before transport construction.
- A project mismatch is refused before transport construction.
- Project STOP causes sticky callback revocation; clearing the flag does not reopen the same context.
- Global STOP blocks a fresh context before transport construction.
- Two transport constructions are stubs only; no HTTP was emitted.

The witness's tuple `(snapshot, project_id)` is explicitly a test-only adapter, not an M03 product output. The candidate M04 guard validates `m03_scope[1] == grant.project` but does not authenticate the first element. The producer explicitly leaves trusted request-origin provenance caller-owned/unknown.

## M06 decision

This is new consumer evidence for the existing F29 boundary, not a new product finding or a new execution:
- `PASS_SCOPE_M06_R07_STATUS_SCOPE_EVIDENCE_CONSUMED`.
- `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED`: current M03 main APIs do not expose the trusted scope contract the M04 candidate expects.
- `PARK_F29_NATIVE_BRIDGE_AND_RUNTIME`: the candidate is not integrated; the witness is method-slice/source-derived, with synthetic collaborators and no full Hermes/JARVIS import, native binder dispatch, live route, or admitted DEV runtime.
- `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL`; no intellectual gain, task transfer, F29 gain, N4/N5 or R8 qualification is established.
- The M03 scope fixture is not a trusted request-origin proof. Do not derive the missing scope from a grant, model output or mobile caller.

**Next admissible action:** M03 owner publishes a typed, freshness/STOP-bound trusted scope object or agrees an explicit adapter contract with M04; M04 owner reconciles its candidate against current main and runs the maintained full-package tests in an admitted synthetic DEV environment. M06 then consumes the exact new receipt without replaying this witness.

No product source, main, PR, skill, permission, credential, service, STOP/C2, cost, Oracle, Quant, real project, runtime, installation, activation or promotion was changed.
