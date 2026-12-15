# M04 DEV — bind the document grant to M03 project scope

**Verdict:** `PASS_SCOPE_M04_PROJECT_BINDING_GUARD_FUNCTION` / `PARK_FULL_CHECKOUT_TESTS` / `NO_REAL_ADMISSION`.

## Finding and source

R07's DEV producer-chain witness (#7752367318) demonstrated a cross-project mismatch: M03 status scoped to project `p1` paired with an M04 `DocumentGrant` for `p2` still produced a valid-shaped projection accepted by M05's client consumer. The R07 receipt explicitly requires the server-side composition to bind `DocumentGrant.project` to trusted `M03.status.scope[1]` before creating the M05 snapshot.

At the branch base main `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`, `jarvis/m04_controller.py` blob `044a820bccb84ff87db9744c21e6953feddf1538` accepted a grant but did not receive or compare M03 scope. The controller and test blobs on main were re-fetched after main advanced to `b11afcdb08130198aacc965f107d85a64fc91940`; both remained identical to the branch base. That intervening main commit changed ETAT.md only.

## Minimal correction

Branch: `m04/controller-m03-project-binding-20261216`.

- `guarded_document_controller` now requires `m03_scope`.
- It accepts only a list or tuple with at least two elements, with a string project identifier at index 1.
- It refuses unless `m03_scope[1] == grant.project`, using `DOCUMENT_CONTROLLER_PROJECT_SCOPE`.
- The check runs before construction of the GitHub transport, so mismatched, absent or malformed scope cannot reach the credential-bearing transport constructor.
- The caller must pass the exact scope value from the trusted M03 status; the value must not be derived from the grant, model or mobile client.

Changed source: `jarvis/m04_controller.py`, blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, commit `818c6cec17eed67036c3ae216749eecbb2691e5f`.
Regression added (with an independent M03 scope fixture, not derived from DocumentGrant): `tests/test_m04_controller.py`, blob `4aca563e93969bab07b9b9713072bf7b6648f237`, commit `d7b5a8723c6a1e11beebbbbe4d08d4bddf153dbb`.

## Executed evidence

CPython 3.13.5, isolated witness `witness.py`, SHA-256 `a8182be06419bbd0df89fbe7830a22efdd2d3cc70dd5148490ef4c642f3646b8`. Command `python3 -I -B m04_project_scope_binding_witness.py`, exit 0.

- 5 mismatched/malformed/absent scope cases refused before transport construction.
- 2 nominal list/tuple scope cases passed.
- 4 false/unknown/non-boolean/exception guard cases refused.
- Only the 2 nominal scope contexts constructed the stub transport.
- No real credential, GitHub executable, network request, repository read, Hermes runtime, Oracle or Quant service was used.

The witness is a function-level source transcription with minimal stubs, not a byte-identical import of the full M04 package. The first witness draft failed because its script omitted the `json` import; that harness-only defect was corrected. The final isolated command above succeeded.

## Limits

The full repository checkout is not present in the execution environment; `/mnt/data` contained only the supplied reference dossier, and the direct Git remote probe failed at DNS resolution. Therefore `tests/test_m04_controller.py`, the full package suite and the native Hermes registry were **not executed**. The added regression is committed but remains unexecuted in this session.

This guard checks project equality only. It does not authenticate the provenance or freshness of M03 status, prove M03 STOP/quiescence, establish credential isolation, grant a real project admission, qualify the live M03→M04→M05 route, or authorize activation. The caller must still supply the trusted M03 scope and maintain the existing M03/STOP authority.

No main product code, PR, service, permission, STOP, Oracle, Quant state, deployment, cost or activation was changed. The branch is not merged. T03 remains `NON_EXECUTED`; T04 remains `BLOCK_REAL_M04_ADMISSION`; `BLOCK_M04_SOURCE_READER_COMPATIBILITY` remains.

**Next action:** execute the committed M04 controller regression and full relevant package tests on an exact checkout, then reconcile this branch with current main before any integration.

## Addendum — exact witness and reconciliation (16 December 2026)

- The committed `witness.py` now matches the locally executed file byte-for-byte: Git blob `978c875cb5ae565ea3194738392f830a7617e08c`, SHA-256 `a8182be06419bbd0df89fbe7830a22efdd2d3cc70dd5148490ef4c642f3646b8`. The command in `terminal.log` was run on this exact content.
- The maintained regression was corrected so its M03 scope fixture is the independent literal `["fixture-root", "fixture"]`, not derived from `DocumentGrant.project`; current test blob `4aca563e93969bab07b9b9713072bf7b6648f237`, commit `d7b5a8723c6a1e11beebbbbe4d08d4bddf153dbb`. The regression itself remains unexecuted because the full checkout is unavailable.
- At reconciliation, main was `d112229f728c60dd3d821f8088ab5bf6b97e1304`, eight commits ahead of branch base `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`; comparison showed only `ETAT.md` changed on main, and the main M04 controller/test blobs remained at their baseline values. No rebase or merge was performed.

## Addendum — syntax check of exact committed blobs (16 December 2026)

The exact contents fetched from the branch were materialized under `/mnt/data/m04_scope_syntax/`. Before compilation, `git hash-object` matched the GitHub blob IDs exactly: controller `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, test `4aca563e93969bab07b9b9713072bf7b6648f237`.

Executed `PYTHONPYCACHEPREFIX=/tmp/m04-pycache python3 -I -B -m py_compile ...` under CPython 3.13.5; exit 0 for both exact files. This is syntax/bytecode compilation only. It does not import the package, run `tests/test_m04_controller.py`, or qualify the controller, GitHub transport, Hermes registry or live route.
