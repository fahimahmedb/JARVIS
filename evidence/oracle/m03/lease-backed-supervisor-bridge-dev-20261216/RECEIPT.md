# M03 — Supervisor-owned scoped claim to M04 callback bridge (DEV)

Date: 16 December 2026  
Branch: `m03/lease-backed-supervisor-bridge-dev-20261216`  
Base: `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`

## Verdict

- `PASS_SCOPE_M03_SUPERVISOR_CLAIM_TO_M04_CALLBACK_BRIDGE_18_OF_18`
- `PARK_NATIVE_M04_COMPOSITION_AND_PACKAGE_REGRESSION_PENDING`
- `PARK_TRUSTED_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION_UNBOUND`
- `NO_PROMOTION`

## Source changes

- Reused the existing typed producer from `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`; no second scope implementation was created.
- Added `Supervisor.claim_document_scope(grant, ...)` in `jarvis/supervisor.py`, blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`, commit `3a3df0575649c3363c923c5e8254531064a8927d`.
- The method requires an exact `DocumentGrant` and a matching project represented by a usable `GitMemory` in the Supervisor's trusted project catalog. It calls `Store.claim()` itself with `allowed_projects=(grant.project,)`, then `Store.scope_for_lease()` with the same trusted project, and returns the exact lease plus its bound `scope.is_running` callback.
- The raw lease remains with the trusted caller for its existing renew/finish lifecycle; M04 receives only the callback. Grant, lease and callback must never be exposed as model/tool arguments. The method does not renew, finish, extend or independently admit work.
- Added three maintained regression tests in `tests/test_supervisor.py`, blob `5ee95fe0075f900a2ac626f638e7cb4040e69608`, commit `6a5408309d2ef9fc4996265de0782c6325d51b01`.

## Executed witness

- Environment: CPython `3.13.5`, Linux `6.18.64`, x86_64.
- Executed source-slice witness using the exact `Store.claim`, `Store._active`, `Store.scope_for_lease`, `LeaseScope`, new `Supervisor.claim_document_scope`, and M04 sticky guard bodies from the pinned blobs. SQLite schema and transaction/event collaborators were reduced fixtures; `DocumentGrant`/ `GitMemory` were typed fixtures.
- Result: `18/18 PASS`, exit 0.
- Cases: project-scoped claim despite another project's higher priority; exact callback; caller dictionary mutation cannot retarget captured identity; project STOP and resume remain revoked; second project claim requires its own grant; idle/no pending task returns no lease; expiry closes callback; global STOP closes callback; invalid grant, unknown project and unavailable-memory placeholder refused before claim; M04 exception handling is fail-closed and sticky.
- Witness blob: `c157e7bb15808b5a7db8451e9e832ffbbff5fe4c`; SHA-256 `f01ba2e450047ac184acfc538fdc9e908b8f47d4611f07c0d410dd8ffb06ab7b`.
- Terminal blob: `24e1d97565d6875f592a19e3421c064c9a5d208c`; SHA-256 `8ed1f2798fcff505080ccf21098e24bb506b3e9639a1f6d5b6396fc48f2e467e`.
- Git blob SHA-1 values for the committed witness and terminal were recomputed from the executed source/output bytes and match the GitHub blobs.

The three maintained `tests/test_supervisor.py` cases and the full package suite were **not executed**. The source-slice witness is not a full checkout test, M04 context invocation, binder test, or end-to-end integration.

## Contract and limits

- M04's current ETAT explicitly accepts the `scope.is_running` callback contract for DEV; this bridge now supplies it from a project-scoped claim created inside Supervisor. This is contract acceptance, not proof that the M04 controller or native binder invokes this method. The prior R07 composition receipt (`support/r07-controller-owned-hermes-cas-composition-20261216`, receipt blob `2f51e0792476ecd60134b4ab8b36413708525dbe`) already demonstrated same-thread success and a cross-thread `sqlite3.ProgrammingError`; M04 failed closed before transport. The pinned Hermes dispatch is synchronous inline, but the admitted runtime's thread model remains UNKNOWN. That R07 run predates this Supervisor API and did not consume it; no R07 rerun is claimed here.
- The grant is type-checked and project-bound but its provenance is not authenticated by this method. M04 must supply a controller-owned grant from its trusted path; `DocumentGrant` is not a cryptographic capability.
- The scope binds active lease identity and project only. Request origin and `objective_version` remain unbound/UNKNOWN.
- The existing `Supervisor.cycle()` fixture pipeline and the M04 controller are not yet composed through a real call site. No native binder, package regression, cross-process/thread behavior, remote-effect atomicity, credential isolation, OS STOP or runtime qualification is demonstrated.
- No change to model/tool registry, credentials, runtime, Oracle, Quant, real projects, services, permissions, STOP/C2, cost, deployment or activation.
- No rebase, merge, PR or promotion. The branch remains a DEV candidate based on the earlier producer branch; the existing `core.py` overlap with PR99 remains a reconciliation constraint. The physical activity of the prior M03 chat remains UNKNOWN; no quiescence or exclusive takeover is claimed.

## Next admissible step

On an admitted synthetic DEV checkout, have the trusted M04 caller consume the returned callback from this Supervisor claim path, then run the exact producer-consumer composition, maintained package regression and distinct review. Resolve request origin and objective version separately. Reconcile the `core.py` overlap with PR99 before any rebase or integration. No runtime, Oracle, real project or activation before its own admission.
