# M06 — R07 predecessor composition consumer review

Date: 16 December 2026. Read-only consumption of the existing R07 DEV composition; no replay.

Verdict: PASS_SCOPE_M06_R07_PREDECESSOR_SAME_THREAD_COMPOSITION_CONSUMED / FINDING_CROSS_THREAD_LEASE_CALLBACK_FAILS_CLOSED / BLOCK_NEW_SUPERVISOR_API_COMPOSITION_NOT_TESTED / UNKNOWN_ADMITTED_RUNTIME_THREAD_MODEL / PARK_F29_NATIVE_ADOPTION.

## Exact evidence

- R07 branch: support/r07-controller-owned-hermes-cas-composition-20261216 @ e3960b1d374c26f8d68b394faab822ef5c235341.
- R07 receipt blob: 2f51e0792476ecd60134b4ab8b36413708525dbe; terminal blob: 598c02615d9438048e056f4de5721f325f6209db; run.json blob: 209e300629bc787d4eab623b249bcbfb843616fe; source-pins.json blob: 360aeb27843dc71715d6c1356a7aa5188415fd62.
- Witness SHA-256: c260fba2ef6fa9ce872f523c1a56186ed7edf1342e8214ddd8986302371f649f; source-pins SHA-256: 224eb73cc8904d1b06497460025dc7fb63e6fc39c081f09c2029aac52b4fc8dd; run SHA-256: 4e89631d305ef48f27c1d7b2a09f61b87e27a9bad93884448daff80c82330214; terminal SHA-256: 28da9f9636de5d5d060160f1e28793d0c686e1d79ee70ad2b1b397d356fab667.
- R07 source pins: M03 predecessor m03/lease-backed-scope-producer-dev-20261216 @ 73450f14da91adb7702b5e2f5f8009498d220235; M04 m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c3; M06 binder m06/f29-owned-entry-cas-fix-20261216 @ 2101663bb80de57fbfdabaffd86a992ddd7ced3f; Hermes upstream commit 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Fourteen source files were checked against their Git blob IDs in the R07 witness.
- Current M03 API candidate, not used by R07: m03/lease-backed-supervisor-bridge-dev-20261216 @ 5265c8c3e520ba7b9d5639aeebe05503b97afee4; Supervisor source blob remains 1abc6f00e0433c47b7ce999c20a2a374989b14cb; updated M03 receipt blob 60d0b318d707a6a00cf9e16cd8d1df8299a46eba.

## R07 result consumed

R07 reports CPython 3.13.7 on Darwin, process 96337, exit 0. A private synthetic SQLite Store, four synthetic project leases and an in-process JSON double were used; 15 synthetic GET calls, no network or credential.
- Same-thread M03 Store.claim → typed LeaseScope.is_running → M04 controller callback: PASS.
- M04-generated private native scope mode 0700, nested same-name Hermes registry scope isolation, M06 native binder nominal read and find_many verification: PASS.
- Unknown arguments, duplicate find_many, bool-as-index, bare-thread access and escaped handler after close: refused before extra transport.
- Exact project STOP revoked the lease; resume did not revive the old lease; M04 stayed revoked with no extra GET: PASS.
- Native registry replacement preserved a foreign entry when stale identity cleanup was attempted; binder cleanup reported NATIVE_DOCUMENT_CLEANUP_CONFLICT.
- R07 metadata explicitly reports claim_status=UNKNOWN and authority_granted=false; this is not authority, project admission or production proof.

## Counterexample and limits

A copied Hermes ContextVar scope propagated to a worker thread, but the exact SQLite-backed LeaseScope.is_running callback raised sqlite3.ProgrammingError because of SQLite thread affinity. M04 returned DOCUMENT_READ_REFUSED before transport. This is a fail-closed availability limit if dispatch is offloaded. The pinned Hermes registry dispatch is synchronous inline and the candidate handler is synchronous; therefore the nominal tested path is same-thread. The admitted runtime's thread model remains UNKNOWN.

Critical distinction: R07 used the older M03 Store/LeaseScope producer branch @ 73450f14 and a direct synthetic Store.claim. It did not use the newer Supervisor.claim_document_scope API at 5265c8c3. It therefore demonstrates a predecessor same-thread composition, not integration or verification of the new Supervisor API. The new API still has no demonstrated M04 call site; request origin and objective_version remain unbound/UNKNOWN.

M06 did not rerun R07, inspect any hidden corpus/payload, execute a real GitHub request, use credentials, start a model/service, or touch Oracle, Quant, a real project, permissions, STOPs, costs or activation. No source, PR, branch, runtime, skill or binder was modified.

## Decision and next step

Reuse the R07 same-thread and fail-closed cross-thread evidence as a predecessor result only. Do not repeat its 15-call witness. After M03/M04 compose the new Supervisor.claim_document_scope path in an admitted synthetic DEV checkout, a new test may cover only that changed composition, retaining the cross-thread fail-closed check. Full package regression, trusted grant provenance, request origin/objective_version and distinct review remain separate requirements. PARK F29 native adoption and runtime qualification.
