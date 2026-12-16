# M06 — M04 typed LeaseScope callback acceptance consumer review

Date: 16 décembre 2026

Verdict: PASS_SCOPE_M06_M04_TYPED_LEASE_CALLBACK_ACCEPTANCE_CONSUMED / BLOCK_M03_SUPERVISOR_LEASE_WIRING / KEEP_UNKNOWN_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION / PARK_NATIVE_BINDER_AND_RUNTIME / NO_PROMOTION.

## Scope

Read-only M06 consumption of M04's explicit DEV callback-contract acceptance for the M03 LeaseScope candidate. This supersedes only the earlier pending-M04-acceptance status; it does not supersede the outstanding Supervisor wiring, trusted-origin, objective-version, native binder, or runtime blockers. No witness was rerun.

## Exact objects

- Main base observed: f6072ba3f8988afeba12537ef7afd7a7619f1a74; ETAT blob 23c211034eebd7cf1c1275b8064b3349cfeb99d5.
- M04 evidence-only branch: m04/lease-scope-callback-contract-acceptance-20261216 @ f6f7904d7669690a640ef3e7fca97cd53604ed3d. Compare to current main at review: 4 ahead / 6 behind, merge-base 9ff3371939852038c6c3986a1ada93cae6b41fca; four evidence-only files, no code modifications.
- M04 receipt blob 5e7cafff7832051485b677a0a80b6b0a90bcc6f0; witness blob 84b6de5f6d26a298c928652f001543b34508f0b6; terminal blob 735c5efb5101391dfa48d30fb356eed28fae10fe; manifest blob 9dc738a18bd1f88db99b668eb903573a684a96d3.
- M03 candidate remains m03/lease-backed-scope-producer-dev-20261216 @ 73450f14da91adb7702b5e2f5f8009498d220235; core blob 8d94f837c7c40f39e9478fda6715012883c5c6fe; tests blob fccd5edd90bbccb9e13f99ae159a18be4faf4953; receipt blob 2683e497b4a8a8ca57bb4ca616e269dab13ce7bd.
- M04 main consumer remains m04_controller.py blob 044a820bccb84ff87db9744c21e6953feddf1538. M04 controller-owned Hermes scope candidate remains separate, non-main branch m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c, source blob be9c32b853a01f267f4903a2d2ca3217d53083fa.

## M06 consumer conclusion

1. M04 explicitly accepts the DEV callback shape: M03 creates Store.scope_for_lease(lease, grant.project) in a trusted path and passes the bound method scope.is_running, not a frozen bool. M04 requires a callable and exact True; False, a non-bool value, or an exception closes the context with sticky revocation.
2. The callback shape is structurally compatible with the existing M04 guarded_document_controller and with the separate controller-owned scope candidate. No M04 source change was made or is required for this interface contract.
3. M04's source-derived witness reports 5 assertions PASS under CPython 3.13.5 for callback acceptance, sticky revocation after resume, database project drift, exceptions and non-bool values. It uses a reduced StoreFixture, not SQLite or the full package. M06 re-fetched the receipt, witness, terminal and manifest; M06 did not rerun them. M03's 8/8 witness is reused without replay; maintained M03/M04 package tests remain unexecuted.
4. This is an interface acceptance, not an integration. The current Supervisor still does not retain/export the exact claim returned by Store.claim() or pass scope.is_running to M04. The M03 candidate modifies core.py and tests only; it does not change Supervisor. Keep BLOCK_M03_SUPERVISOR_LEASE_WIRING.
5. M04's acceptance is conditional on trusted provenance: expected_project must come from the trusted DocumentGrant and the callback must be created by M03/Supervisor code, never model/mobile/user input. LeaseScope remains an in-process typed handle, not a cryptographic capability; its Store reference is mutable. Request origin and objective_version remain unbound/UNKNOWN.
6. The controller-owned Hermes scope and CAS binder candidate remain independent and unqualified. No native registry, real thread/process behavior, full package regression, credential isolation, remote-effect atomicity, OS STOP or runtime was tested.

## Decision and next action

Update the M06 status: M04 callback-contract acceptance is PASS for the bounded DEV interface. Keep BLOCK_M03_SUPERVISOR_LEASE_WIRING and the trusted-origin/objective-version limitations; keep PARK_NATIVE_BINDER_AND_RUNTIME and NO_PROMOTION.

Next useful action: M03 wires the exact Store.claim() lease through a trusted, non-model-facing Supervisor/controller path and passes scope.is_running to M04. Request origin and objective_version are resolved separately. Only after an admitted synthetic DEV checkout should R07 test the exact producer→consumer→binder path with maintained package regression and distinct review.

C2 remains STOP/NON_EXECUTED; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION; N4/N5 remain BLOCK. No permission, STOP, cost, service, Oracle, Quant, credential, real project, network, runtime, installation, deployment, activation, merge or promotion was changed. The previous M06 chat's physical activity remains UNKNOWN; no global quiescence is claimed.