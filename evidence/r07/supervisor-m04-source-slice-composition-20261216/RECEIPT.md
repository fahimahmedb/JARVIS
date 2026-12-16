# R07 — composition source-slice Supervisor.claim_document_scope → M04 controller

Date: 16 décembre 2026  
Type: evidence-only DEV scratch. No product source changed.

## Verdict

PASS_SCOPE_R07_SUPERVISOR_API_TO_M04_CONTROLLER_SOURCE_SLICE /  
FINDING_TRUSTED_CALLER_MUST_FORWARD_SAME_GRANT_TO_M03_AND_M04 /  
BLOCK_SUPERVISOR_CYCLE_CALLSITE_AND_FULL_PACKAGE_REGRESSION /  
PARK_NATIVE_HERMES_BINDER_AND_RUNTIME.

This is a bounded composition of the new M03 Supervisor-owned claim API with the exact M04 controller candidate. It is not a full JARVIS checkout test, native Hermes binder execution, a Supervisor.cycle() integration, or an end-to-end runtime qualification.

## Canon and exact subjects

- Main at branch creation: 5f63f5bd0cd122d0abf3af4ef5b627cae0ac81c2; ETAT.md blob e7cfc8a96f6107d26c5309d03c86716ce165f60f.
- R07 mandate: roles/r07-integration-fonctionnelle.md blob 0cf06cb40f7456ce5ca2d4ba09b0d61eb9e7addd.
- M03 candidate: m03/lease-backed-supervisor-bridge-dev-20261216 @ 5265c8c3e520ba7b9d5639aeebe05503b97afee4.
  - jarvis/supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb, exact method Supervisor.claim_document_scope (lines 51–65).
  - jarvis/core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe; source-derived bodies used for LeaseScope, Store.claim, Store._active, Store.scope_for_lease and Store.stop.
- M04 candidate: m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c3; jarvis/m04_controller.py blob be9c32b853a01f267f4903a2d2ca3217d53083fa. The evidence copy m04_controller.py was Git-blob checked against this exact SHA before execution.
- M04 callback-contract acceptance remains scoped to DEV: m04/lease-scope-callback-contract-acceptance-20261216 @ f6f7904d7669690a640ef3e7fca97cd53604ed3d, receipt blob 5e7cafff7832051485b677a0a80b6b0a90bcc6f0.
- PR99 is still OPEN/DRAFT (a1b8c0c180a0661059223985c967eef91091ef9b) and also changes jarvis/core.py. No rebase, merge, PR, or product-source change was attempted.
- Prior R07 receipts were read and not replayed: support/r07-m03-lease-to-m04-controller-composition-20261216 @ 3a0f8780ad68b08b4754944f995e14598b67f512 (the earlier LeaseScope-only composition), and support/r07-controller-owned-hermes-cas-composition-20261216 @ e3960b1d374c26f8d68b394faab822ef5c235341 (predates the new Supervisor API).

## Question tested

Does the new M03 Supervisor.claim_document_scope(grant) create a claim restricted to the grant project, return its lease-bound callback, and compose with M04's controller-owned scope so that project STOP revokes the existing context before another read?

## Test actually executed

- Environment: CPython 3.13.5, Linux 6.18.64 x86_64.
- Command: python3 -I -S -B witness.py; exit code 0.
- The witness uses the source-derived M03 method bodies listed above and executes the exact full M04 controller source file.
- Reduced in-memory SQLite schema and transaction/event helpers are fixtures. DocumentGrant and GitMemory are typed fixtures. GhReadOnlyGet, GitHubDocumentReader, document_result and bind_document_tool are explicit stubs. No real Hermes registry, HTTP, GitHub GET, credential, service or project was used.

### Results

1. Intended same-grant path — PASS. Two pending projects were seeded; p2 had higher priority than p1. A grant for p1 caused M03's exact Store.claim(..., allowed_projects=(grant.project,)) path to claim p1, leaving p2 pending. The returned callback was passed with that same grant to the exact M04 guarded_native_document_controller. One synthetic read succeeded. Project STOP revoked the callback; clearing STOP did not revive the already-revoked M04 context. No second read occurred. The actual TemporaryDirectory scope was mode 0700 and was removed on exit. Counters: one transport stub, one reader stub, one synthetic document read.
2. Unadmitted project — PASS. A grant for p3, absent from the Supervisor memory catalog, was refused before any LEASED event.
3. Pre-existing project STOP — PASS. A stopped p1 returned no lease; no M04 controller, transport or reader was entered.
4. Counterexample — reproduced. Pairing a callback created for p1 with a different p2 grant passed to M04 was accepted by the current controller and produced one synthetic p2 read. This is an out-of-contract trusted-caller misbinding, not a network or authorization bypass: the accepted contract assumes the trusted caller forwards the same controller-owned DocumentGrant to both M03 and M04. It demonstrates that the boolean-only callback does not independently carry project identity. The real integration callsite must preserve the same grant identity; M04 may decide whether to harden this seam with a typed/project-bearing scope contract.

All four scenario assertions completed; the fourth deliberately demonstrates the misbinding boundary rather than a desired success.

## Material limits

- Supervisor.claim_document_scope is now present on the M03 candidate, but Supervisor.cycle() still follows its separate admit_next() / store.run_once() path. This witness calls the new API directly; it does not prove that the normal Supervisor cycle invokes it or transmits its result to M04.
- The M04 binder is stubbed. The native Hermes registry, real bind_document_tool, full JARVIS/Hermes imports, maintained M03/M04 package tests and full-checkout regression were not executed. The current container has no JARVIS checkout; only the supplied reference dossier is mounted.
- Trusted request origin and objective_version remain UNKNOWN/unbound. The callback is an in-process boolean guard, not a cryptographic capability. No atomicity between a final lease poll and a remote effect is established.
- The known cross-thread SQLite callback limitation from the earlier R07 receipt was not replayed.
- The prior R07 chat's physical activity remains UNKNOWN; this test ran in a separate local scratch. No global quiescence or exclusive takeover is claimed.

## Decision and next action

The new M03 API and M04 controller can compose on the intended same-grant source-slice path, with sticky STOP and cleanup preserved. The next product-level integration is still BLOCKED on a real trusted callsite from the Supervisor path to M04, full-checkout package regression and a distinct review. The M04 owner should decide whether the same-grant caller invariant needs an explicit project-bearing contract; until then R07 must pass the same immutable grant through both calls and must not claim that the callback alone binds the project.

Do not rebase/merge across the PR99 core.py overlap. Do not replay this witness or prior R07 receipts. No product source, ETAT.md, permission, STOP/C2, runtime, service, network, credential, Oracle, Quant, real project, cost, installation, deployment, merge or promotion changed.

## Post-publication reconciliation

After this evidence branch was created, main advanced to e3d24f655bdb141cc1ce22b7dcad832226e2c17e. GitHub compare from the pinned base reports 5 commits ahead, 0 behind, and only ETAT.md changed (current ETAT blob c48fbf3bdde381f456b6b2bebdb6ca850a2dd32e). The tested M03 and M04 source paths did not change; no rebase is warranted. The evidence branch remains intentionally separate.
