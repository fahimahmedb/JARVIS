# M03 — trusted Supervisor to M04 lease-scope callback bridge (DEV)

Date: 16 December 2026  
Branch: `m03/lease-backed-supervisor-bridge-dev-20261216`  
Base: `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`

## Verdict

- `PASS_SCOPE_M03_SUPERVISOR_TO_M04_CALLBACK_BRIDGE_12_OF_12`
- `PARK_M04_OWNER_ACCEPTANCE_AND_END_TO_END_COMPOSITION_PENDING`
- `PARK_TRUSTED_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION_UNBOUND`
- `NO_PROMOTION`

## Source changes

- Reused the existing typed producer from `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe` on the base candidate; no second scope implementation was created.
- Added `Supervisor.document_scope_callback(lease, grant)` in `jarvis/supervisor.py`, resulting blob `9f21c5da995ec490a2582839adeea87964bcf4be`, commit `2b05bbed1739e9b0ebf90500d88ee64ae4b24992`.
- The bridge requires an exact `DocumentGrant` instance and a matching project represented by a usable `GitMemory` in the Supervisor's trusted project catalog. It then calls `Store.scope_for_lease` with the grant project and returns only the bound `scope.is_running` callback.
- Added three maintained regression tests in `tests/test_supervisor.py`, blob `60a0f5f56e59a2b67aa3c1fb21c0147fda3c7568`, commit `131cfa5d36af7ca481ecbaeb8b10afaec0891c61`.

The method does not claim, renew, finish, or extend a lease. The exact lease remains with the trusted caller; only the boolean callback is returned for controller use. The method is not registered as a model tool and the grant, lease, and callback must remain outside model/tool arguments.

## Executed witness

- Environment: CPython `3.13.5`, Linux `6.18.64`, x86_64.
- Executed: source-slice witness using the exact `LeaseScope`, `Store._active`, and `Store.scope_for_lease` bodies from the pinned producer source, the exact new Supervisor bridge body, and the M04 sticky guard wrapper; reduced in-memory SQLite fixture.
- Result: `12/12 PASS`, exit 0.
- Cases: nominal callback; caller dictionary mutation cannot retarget captured identity; project STOP and resume remain revoked; cross-project grant refused; unadmitted project refused; wrong grant type refused; unavailable memory placeholder refused; lease expiry closes callback; global STOP closes callback; M04 exception handling is fail-closed and sticky.
- Witness blob: `391cbcd02126008d7fb72c860c76c13312e8d65a`; SHA-256 `5ca5862fac9284e41aed2078122c179c3a8fbcbd79a694627f073a3709df6e8a`.
- Terminal blob: `0f22a58d8f83ce31add3e4bd823a2fd14b00bc8e`; SHA-256 `8d34f4884da6ce54c5dbc84787b2b618aa9708dd23fbdfdbba0144776d7c33ba`.
- Git blob SHA-1 values for the committed witness and terminal were recomputed from the executed source/output bytes and match the GitHub blobs.

The three maintained `tests/test_supervisor.py` cases and the full package suite were **not executed**. The source-slice witness is not a full checkout test, M04 context invocation, or end-to-end integration.

## Limits and non-effects

- The bridge checks grant type and project membership; it does not authenticate who constructed the grant. M04 must supply a controller-owned grant from its trusted path. `DocumentGrant` is not a cryptographic capability.
- The callback binds active lease identity and project only. Request origin and `objective_version` remain unbound/UNKNOWN.
- M04's code accepts a callable guard, but explicit M04 owner acceptance of this exact bridge and the producer-consumer composition remain pending.
- No change to M04, model/tool registry, credentials, runtime, Oracle, Quant, real projects, services, permissions, STOP/C2, cost, deployment, or activation.
- No rebase, merge, PR, or promotion. The branch remains a DEV candidate based on the earlier producer branch; the existing `core.py` overlap with PR99 remains a reconciliation constraint. The physical activity of the prior M03 chat remains UNKNOWN; no quiescence or exclusive takeover is claimed.

## Next admissible step

Obtain explicit M04 acceptance of this exact callback contract (or an owner-approved typed alternative), then run the exact producer-consumer composition and package regression on an admitted synthetic DEV checkout with a distinct review. Resolve request origin and objective version separately. Reconcile the `core.py` overlap with PR99 before any rebase or integration. No runtime, Oracle, real project, or activation before its own admission.
