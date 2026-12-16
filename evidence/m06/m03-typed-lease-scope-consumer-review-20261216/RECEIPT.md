# M06 — M03 typed lease-scope producer consumer review

Date: 16 décembre 2026

**Verdict:** PASS_SCOPE_M06_TYPED_LEASE_SCOPE_FACTORY_CONSUMER_REVIEW / BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT / PARK_M03_M04_HANDOFF_PENDING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN / KEEP_UNKNOWN_OBJECTIVE_VERSION / NO_CHANGE_REQUIRED_TO_MAIN_SOURCE / NO_PROMOTION.

## Scope

Read-only M06 consumer review of the new M03 typed LeaseScope producer DEV candidate. This review consumes the producer receipt and exact source pins; it does not rerun the 8/8 source-slice witness or the maintained tests. It is distinct from the already-published M06 immutable-identity reconciliation receipt. No M03/M04 source, test, skill, threshold, model, runtime, permission, STOP, service, Oracle, Quant, project, credential or shared state was changed by M06.

## Canonical state and source identities

- Current main observed: 9ff3371939852038c6c3986a1ada93cae6b41fca; ETAT blob 109b8a7f96d0568c40394edb0f272984297c3cae.
- Candidate branch: m03/lease-backed-scope-producer-dev-20261216 @ 73450f14da91adb7702b5e2f5f8009498d220235; base b9c46a2903f9486bf77e11f99ee4ca429df0eeb8. Compare to current main: 8 ahead / 7 behind, merge-base b9c46a2903f9486bf77e11f99ee4ca429df0eeb8. Seven changed paths: five evidence files plus jarvis/core.py and tests/test_core.py. No Supervisor, M04 controller, memory, or runtime path changed.
- M03 receipt blob 2683e497b4a8a8ca57bb4ca616e269dab13ce7bd; witness blob 0a1b71af7ab09aefb920543f4af6626ce2df9fca; terminal blob ab19609c84994030acf3586dfd3a93a8304c666a.
- Candidate core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe; candidate tests/test_core.py blob fccd5edd90bbccb9e13f99ae159a18be4faf4953.
- Current main remains core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601; tests/test_core.py 0303c29c02013be95ea3c1a92c299d8961d25855; supervisor.py d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea; m04_controller.py 044a820bccb84ff87db9744c21e6953feddf1538; memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56. The candidate is not on main.

## Consumer contract review

1. The candidate adds frozen LeaseScope and public Store.scope_for_lease(lease, expected_project). The factory validates exact lease shape, task ID, project, owner and generation; calls DB-backed _active(); requires the DB project to equal both lease.project and trusted expected_project; and constructs LeaseScope from the DB row's task ID, project, owner and generation.
2. LeaseScope.is_running() reconstructs a private identity key from the frozen snapshot and polls _active() again. It returns false for Refusal or a project-row mismatch. The current M04 guarded_document_controller accepts a callable is_running; passing scope.is_running is structurally compatible. Its wrapper catches callback exceptions and latches revocation, so an SQLite exception also fails closed at the M04 boundary.
3. The producer-reported CPython 3.13.5 witness is reduced source-slice/SQLite, 8/8 PASS, exit 0. It uses the exact LeaseScope, _active and scope_for_lease bodies, with reduced claim/STOP/finish/schema collaborators. Cases cover input mutation, wrong project, malformed lease, stale generation, DB project drift, expiry, completion and STOP/RESUME. M06 re-fetched the receipt, source, witness and terminal blobs; M06 did not rerun the witness. The new maintained tests in tests/test_core.py were not run in a full package checkout.
4. Material boundary: the current main Supervisor.admit_next() returns admission metadata, not the exact claimed lease. Supervisor.cycle() calls Store.run_once() and does not retain/export the lease or pass scope.is_running to M04. The M03 candidate changes only core.py and tests/test_core.py; it does not wire the producer into Supervisor or an M04 controller. Therefore the typed factory is a useful DEV component, not an end-to-end producer path. Keep BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT.
5. The LeaseScope is explicitly an in-process typed handle, not a cryptographic capability or proof of caller identity. It retains a mutable Store reference in _store; frozen=True prevents field reassignment but does not make the underlying Store immutable or authorize an untrusted caller. expected_project must come from trusted M03 code and a trusted grant, never model/mobile/user-controlled input. Do not expose LeaseScope or the Store to model/tool arguments.
6. The current DocumentGrant remains frozen over project, commit and sources only. Neither this candidate nor the callback binds request origin or objective_version. Keep those as separate UNKNOWN/BLOCK items; do not infer them from the lease identity.
7. Polling does not make a remote effect atomic with STOP or lease expiry. No cross-process/thread behavior, native Hermes binder, real registry, credential isolation, OS STOP, package regression, model, network, Oracle, Quant or real project was exercised.

## Decision and next action

Accept only the bounded source-slice typed-handle contract. The callback shape is compatible with the existing M04 callable guard, but no trusted Supervisor handoff or M04 acceptance is demonstrated. Keep the candidate isolated; no rebase, merge, PR update, source patch, runtime admission or promotion is justified by this consumer review.

Next useful action: M03 wires the exact claim returned by Store.claim() through a trusted, non-model-facing Supervisor/controller path to Store.scope_for_lease(); M04 explicitly accepts the callable contract (or a typed alternative) and composes it with the controller-owned registry scope; request origin and objective_version are resolved separately. Only after an admitted synthetic DEV checkout should R07 test the exact producer→consumer→binder path, maintained package regression, STOP/expiry/revocation and distinct review.

C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. No permissions, STOPs, costs, services, Oracle, Quant, credentials, projects, runtime or activation were changed. The previous M06 chat's physical activity remains UNKNOWN; no global quiescence is claimed.