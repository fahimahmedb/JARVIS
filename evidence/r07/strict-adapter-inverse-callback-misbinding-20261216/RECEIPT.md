# R07 — M03/M04 strict adapter: inverse callback/lease misbinding challenge

**Verdict:** PASS_SCOPE_M04_STRICT_ADAPTER_REJECTS_INVERSE_CALLBACK_MISBINDING / NO_CHANGE_REQUIRED_TO_TESTED_STRICT_ADAPTER_CONTRACT / BLOCK_MAIN_SUPERVISOR_WIRING / PARK_NATIVE_BINDER_PACKAGE_AND_RUNTIME.

**Nature:** evidence-only R07 consumer challenge. This branch contains no product-code change, no M04 test-suite change, no ETAT update, no PR, no merge, and no promotion.

## Canonical base and authority

- Base main: 684126d24e3a11e02d1a8c5cb25d71789b87e7c2; exact main comparison at preparation: identical, 0 ahead / 0 behind.
- ETAT.md blob: d9c6d4f2be45b218d50dcf6ef2e840e56322243d.
- MANDAT.md blob: 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS.md blob: cc8adf9ab5ba620f242f64898aee50464778d1fc.
- ROADMAP.md blob: 5acf037462fd33c29af5c11c6bb14769a6a65a80.
- R07 role: roles/r07-integration-fonctionnelle.md, blob 0cf06cb40f7456ce5ca2d4ba09b0d61eb9e7addd.
- Skills read: project-recovery, development, security, autonomous-execution, evidence-validation, testing, delivery. Their exact blobs are in source-pins.json.

## Exact source subjects

- M03 LeaseScope: branch m03/lease-backed-scope-producer-dev-20261216 at 73450f14da91adb7702b5e2f5f8009498d220235; jarvis/core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe; extracted slice SHA-256 73a54e03f1ee392be718dfcf86bc8e571e70fd0151f350d57691da99bffd72b8.
- M03 Supervisor.claim_document_scope: branch m03/lease-backed-supervisor-bridge-dev-20261216 at 5265c8c3e520ba7b9d5639aeebe05503b97afee4; jarvis/supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb; extracted method slice SHA-256 48fd20ef7a26483136874f9dd3ecacfdcc96404d111f62ff972dd22bb37dbafe.
- M04 strict adapter: branch m04/controller-owned-registry-cas-composition-20261216 at 04d7a8be4997b21ea7089a701b9daa876bc66405; jarvis/m04_controller.py blob 066ddd668232ce908fad63fd4a716c544bed9034; extracted guarded_native_document_controller_from_claim function SHA-256 a2f94de208cd17f5a1735e4c59c46d56f9886ece6f853b453694de2a636a6ffd.
- M04 branch jarvis/core.py is still blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601, which does not contain the M03 LeaseScope type. The witness therefore loads the exact M03 LeaseScope source slice as an explicit source-derived import seam. It does not claim that the M04 candidate branch is package-integrated.

## Test executed

Command: python3 -I -S -B witness.py.

Runtime: CPython 3.13.5, Linux. Exit code: 0. Three scenarios:

1. Exact P1 lease + its own P1 LeaseScope.is_running callback + P1 grant: **PASS**, reaches the native-binder stub.
2. P1 lease + callback bound to a P2 scope + P1 grant: **REFUSED** with DOCUMENT_CONTROLLER_SCOPE_INVALID before the binder stub.
3. P1 lease + callback bound to a second P1 claim with a different task ID + P1 grant: **REFUSED** with DOCUMENT_CONTROLLER_SCOPE_INVALID before the binder stub.

Binder stub entered exactly once, for the matching positive control. The two negative cases did not enter it. Exact source-slice hashes are asserted in the witness; the terminal output is preserved in terminal.log.

## Interpretation and limits

This closes a specific consumer-side challenge against the M04 strict adapter candidate: the adapter checks not only project equality but also exact LeaseScope type, Store identity, task ID, owner, generation, lease project, and the bound method identity before entering the reader/binder path. The earlier tuple-only project guard did not bind a separately supplied callback to the tuple; the strict adapter candidate rejects that inverse mismatch.

This is **not** an end-to-end integration proof. The Store, DocumentGrant, GitMemory, and native binder are fixtures/stubs. No SQLite Store, full M03 Supervisor package, Hermes native registry, M06 binder, network, credential, real project, Oracle, Quant, runtime, scheduler callsite, or cross-thread execution was used. The current M04 candidate branch still lacks the M03 LeaseScope type in its own core.py; actual package composition remains unproven.

The existing M04 report of 25/25 remains BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY because the committed witness hash differs from the reported executed file. This new three-case witness is separately committed and reproducible; it does not repair that prior custody mismatch, does not execute the seven maintained M04 adapter tests, and does not qualify the package suite.

## Decision and handoff

- NO_CHANGE_REQUIRED to the strict adapter for the two tested inverse-misbinding cases.
- M04 remains owner of its controller and maintained tests. Add these two cases to tests/test_m04_supervisor_scope_composition.py if accepted, then execute the maintained tests and package regression on an exact checkout containing the actual M03 LeaseScope type.
- M03 remains owner of the real Supervisor.cycle() callsite, grant provenance, request origin and objective_version; none is demonstrated by this witness.
- M06 review and native Hermes binder qualification remain separate.
- Keep BLOCK_MAIN_SUPERVISOR_WIRING, PARK_NATIVE_BINDER_PACKAGE_AND_RUNTIME, C2 STOP / NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, and N4/N5 BLOCK unchanged.

No STOP was lifted; no access, permission, service, code on main, active owner branch, PR, cost, installation, deployment, Oracle, Quant, real project, credential, or activation was changed.
