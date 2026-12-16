# R07 — M03 LeaseScope → M04 controller-owned Hermes scope composition

Date: 16 décembre 2026

## Verdict

`PASS_SCOPE_R07_M03_LEASESCOPE_TO_M04_CONTROLLER_8_OF_8` /
`BLOCK_SUPERVISOR_LEASE_WIRING_AND_TRUSTED_REQUEST_ORIGIN` /
`PARK_NATIVE_HERMES_BINDER_AND_FULL_CHECKOUT`.

This is a new, bounded functional composition. It does not replay the earlier R07 M03→M04→Hermes→M06 witness or the M04→M05→M06 TypeScript composition.

## Exact source identities

- Main at evidence-branch creation: `f9a792a5ac00c070567f9a5b0931697c4ddd90b5`; ETAT blob `dbed19dee2ed50e5a3a69e316d53dd7374cc8aa3`.
- M03 typed producer candidate: `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`; `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`.
  - `LeaseScope`: lines 50–68.
  - `_active`: lines 311–320.
  - `scope_for_lease`: lines 322–341.
- M04 controller-owned scope candidate: `m04/controller-owned-registry-scope-20261216` @ `21f71a58bce9416c61afd181b92023476bfe75c3`; `jarvis/m04_controller.py` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`, lines 1–102.
- M04 callback contract acceptance: `m04/lease-scope-callback-contract-acceptance-20261216` @ `f6f7904d7669690a640ef3e7fca97cd53604ed3d`; receipt blob `5e7cafff7832051485b677a0a80b6b0a90bcc6f0`.

## Composition executed

The witness combines the exact M03 `LeaseScope`, `_active` and `scope_for_lease` method bodies with the exact M04 controller source file. The M03 methods run against a real in-memory SQLite schema/fixture. M04's `DocumentGrant`, GitHub transport/reader, `document_result` and Hermes `bind_document_tool` are explicit test doubles.

The controller receives the bound `scope.is_running` callback. Its own `guarded_native_document_controller` creates a private temporary directory and passes that scope to the binder double. The positive path performs one synthetic document read. Project STOP then revokes the callback; clearing STOP does not reopen the same M04 context. A second read is refused before the reader is called, and the temporary scope is removed after binder exit.

## Tests actually executed

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.
Command: `python3 -I -S -B witness.py`.
Exit code: 0. Eight tests passed:

1. Exact project binding and immutable identity capture; wrong expected project refused.
2. Database project drift revokes the existing scope.
3. Lease expiry revokes the existing scope.
4. Global STOP revokes the existing scope.
5. M03 callback composes with the M04 controller-owned scope; wrong grant is refused before a second read; project STOP latches revocation even after STOP is cleared; temporary scope is `0700` and cleaned up.
6. Stale generation revokes the existing scope.
7. STOP already active before controller entry refuses before binder and transport construction.
8. Truthy non-boolean callback refuses before binder.

Positive-path stub counters: one transport, one reader, one document read. Terminal output is preserved in `terminal.log`; the executable witness is `witness.py.gz.b64` (base64-decoded, then gzip-decompressed).

## Challenge and limits

- This verifies a source-derived M03→M04 callback/lifecycle composition, not the Supervisor producer path. `Supervisor.admit_next()` and `Supervisor.cycle()` still do not export/transmit the exact lease; this remains a hard integration blocker.
- M04's binder is a stub. No native Hermes registry, real binder cleanup, full JARVIS/Hermes import, or maintained package suite ran.
- `DocumentGrant`, transport, reader and `document_result` are fixture doubles. No HTTP, GitHub GET, credential, service, Oracle, Quant, iPhone or real project was used.
- The callback proves only the source-derived active-lease/project/STOP checks. It does not prove trusted request origin, `objective_version`, cryptographic capability, or atomicity between the final poll and a remote effect.
- No product source, ETAT, PR, permission, STOP/C2, service, runtime, installation, deployment, merge or promotion changed. No independent review is claimed. Prior R07 physical chat activity remains `UNKNOWN`; this evidence branch is a separate, isolated lot.

## Next action

M03 must expose the exact claimed lease through a trusted, non-model-facing Supervisor/controller path. M04 must then consume that callback inside its controller-owned native scope with the native binder. Only after those owner changes and a distinct DEV admission should R07 run the exact composition on a complete checkout with the maintained package regression and a separate review. Do not replay this witness or the earlier R07 receipts.
