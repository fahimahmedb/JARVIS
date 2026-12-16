# M04 — M03 Supervisor LeaseScope consumer composition

**Verdict:** PASS_SCOPE_M04_EXACT_LEASE_GRANT_MISBINDING_REFUSAL_SOURCE_SLICE_25_25 / BLOCK_M03_M04_CALLSITE_INTEGRATION_AND_FULL_PACKAGE_REGRESSION / UNKNOWN_ADMITTED_RUNTIME_THREAD_MODEL.

## Canonical pins

- Current main at final check: 881833bdc61f3c2ba280eb3d455889241faa8d4d; ETAT blob 44b2b3a369911e146c2d50186f1a567b0c45b3c0.
- M03 bridge branch: m03/lease-backed-supervisor-bridge-dev-20261216 @ 5265c8c3e520ba7b9d5639aeebe05503b97afee4.
- M03 LeaseScope producer: jarvis/core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe.
- M03 Supervisor producer: jarvis/supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb; Supervisor.claim_document_scope returns the exact lease plus its bound scope.is_running callback after checking the exact DocumentGrant and a matching GitMemory.
- M03 prior receipt: evidence/oracle/m03/lease-backed-supervisor-bridge-dev-20261216/RECEIPT.md blob 60d0b318d707a6a00cf9e16cd8d1df8299a46eba; 18/18 source-slice assertions. Reused, not rerun.
- M04 consumer branch: m04/controller-owned-registry-cas-composition-20261216. M04 controller source blob before this adapter: be9c32b853a01f267f4903a2d2ca3217d53083fa; current branch controller blob after adapter: 066ddd668232ce908fad63fd4a716c544bed9034.
- M06 CAS binder source: jarvis/hermes_document.py blob c23e7d688a330862a7617a2e52765e6b1a83c19a; pinned Hermes registry source already checked at NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64, tools/registry.py blob cdb33762d9fdf370ddba65d7f7445e7403ab9d7f.
- New maintained M04 adapter test: tests/test_m04_supervisor_scope_composition.py blob 3f69ac128909f9af09475f331a3a9ebdf8a8c971.

## M04 consumer change

Added guarded_native_document_controller_from_claim(supervisor, native, ..., grant, claim, ...). It consumes a claim already obtained by the trusted caller from Supervisor.claim_document_scope(grant); it does not claim, renew or finish work itself. The caller retains the lease for its existing lifecycle and the lease is not passed to model/tool arguments.

Before opening the M04 reader, the adapter requires:
- an exact DocumentGrant and a two-element claim tuple;
- an exact LeaseScope type imported from jarvis.core (if M03 has not supplied this type, it refuses with DOCUMENT_SCOPE_TYPE_UNAVAILABLE);
- scope._store is supervisor.store;
- scope.project equals grant.project;
- scope.task_id, _owner and _generation equal the lease id, owner and generation;
- lease.project equals grant.project and generation is an exact int;
- the callback is the bound LeaseScope.is_running method, not a caller-owned lambda or a different callback.

It then forwards that callback unchanged to guarded_native_document_controller, which composes it with M04's sticky fail-closed guard and the controller-owned native scope/CAS binder. The caller retains the lease outside the context for renew/finish.

## Test actually executed

- Runtime: CPython 3.13.5, Linux 6.18.64 x86_64, UID/EUID 1000.
- Command: python3 -I -S -B /mnt/data/m04-supervisor-lease-cas-composition-20261216.py.
- Exit 0; 25/25 PASS.
- Nominal path: SupervisorSlice claims only the grant project, produces a bound LeaseScope callback, M04 validates exact Store/project/task/owner/generation/type, the controller registers a scoped handler, projection succeeds, and M06 CAS removes the exact owned entry.
- STOP path: a project STOP invalidates the lease; M04 latches revocation; the handler fails closed; resume does not revive the old context; no second source read occurs.
- Additional fail-closed check: when the M03 LeaseScope type is absent from core, the adapter refuses with DOCUMENT_SCOPE_TYPE_UNAVAILABLE before registry creation.
- Counterexamples: alpha claim cannot bind beta grant; claim from another Store refused; caller-owned lambda refused; mutated lease generation refused; unadmitted memory refuses before Store.claim; None claim refuses before native scope creation.
- The witness imports the prior committed M04/M06 fragment witness from the same directory; that prior witness is the fake native registry harness. The Store and registry are synthetic fixtures, not the actual SQLite Store or native Hermes registry.
- Executed local witness SHA-256: 824f8a2bf78e171cf048c8b3f5d51854b7c5782b1fed7d691a802d7cd60523ad.
- Committed witness file blob: cd86f3a8a5a12292e492124e28db9696d32e8456; its SHA-256 is 2486cf844cfedd09ac29953fc2c481d3e1d419ae594180cc6f3826546e365465. The committed witness is a source-derived copy with the same 25 assertions but is not byte-identical to the local file executed above; do not treat the committed copy as the executed artifact.
- Terminal SHA-256: 7e2082649728943cc738f4ea77e24c7f99f7023f13e154fa8fe3667803acf52a (the committed terminal bytes match the locally executed terminal output).

## Limits and remaining blockers

- Main still does not contain LeaseScope or Store.scope_for_lease in jarvis/core.py, nor Supervisor.claim_document_scope in jarvis/supervisor.py. The M03 bridge remains a branch candidate. This M04 adapter therefore refuses on current main until the exact M03 type/API is present; no M03 files were modified.
- Supervisor.cycle() still calls admit_next() then Store.run_once(); no real call site invokes claim_document_scope and this M04 adapter. The branch exposes the consumer API but does not integrate the scheduler call site.
- Prior R07 evidence (support/r07-controller-owned-hermes-cas-composition-20261216, receipt blob 2f51e0792476ecd60134b4ab8b36413708525dbe, run 209e300629bc787d4eab623b249bcbfb843616fe) already showed same-thread callback success and cross-thread sqlite3.ProgrammingError, with M04 refusing before transport. That witness used the predecessor direct Store.claim path, not this new Supervisor API; it was reused, not rerun. Hermes pinned dispatch is synchronous inline, but the admitted runtime thread model remains UNKNOWN. The new witness is same-thread only.
- Request origin and objective_version remain unbound/UNKNOWN. DocumentGrant provenance must come from the trusted controller; this adapter does not authenticate it cryptographically.
- The maintained adapter test file was added but not executed in a full package checkout. The actual native Hermes registry, real session overlay, full M04 regression suite, package suite and end-to-end scheduler call site were not executed.
- C2 remains STOP/NON_EXECUTED; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION; N4/N5 remain BLOCK. No real model, credential, gh binary, network, process child, Oracle, Quant, project, service, permission, cost, deployment or activation was touched. No rebase, merge, PR or promotion was performed.

## Next action

R07/M03 must consume the new M04 adapter on an admitted synthetic DEV checkout and prove the exact Supervisor claim → M04 adapter → native CAS binder path, including the actual runtime thread model and package regression. The real Supervisor.cycle call site, request origin and objective_version remain separate work. Do not replay the predecessor R07 witness; do not activate or hand off credentials.


## Registry API challenge

The pinned registry's `restore_registration` is a cleanup CAS, not a general insert-if-absent primitive: after comparing identity and restoring/removing the entry, it dereferences `current.toolset`. Calling it with `current=None` is not a valid atomic initial registration path. `register` itself holds the registry lock while writing, but the binder's preflight checks and subsequent register call are separate critical sections. The M04 controller-generated scope is private and not yielded to the model/caller, so ordinary concurrent M04 contexts receive different scopes; a hostile same-process actor that can inherit/read the exact context scope remains UNKNOWN. Keep CAS for exact-entry cleanup; do not claim a complete hostile in-process isolation guarantee.


## R07 counterexample — same-grant identity must be enforced by M04

R07's later source-slice receipt `evidence/r07/supervisor-m04-source-slice-composition-20261216/RECEIPT.md` blob `4eaa173d92ad7cd0250645e6371105b710f0a296`, branch `support/r07-supervisor-m04-source-slice-composition-20261216` @ `9470b00fe6d8717d674b31036806b296b2aab013`, records `FINDING_TRUSTED_CALLER_MUST_FORWARD_SAME_GRANT_TO_M03_AND_M04`: the exact M03 `Supervisor.claim_document_scope()` callback for project P1 was paired with a different M04 `DocumentGrant` for P2; the existing direct M04 callback boundary accepted it and read P2 synthetically. The callback alone is only a boolean and does not carry project identity.

The new `guarded_native_document_controller_from_claim()` adapter on this branch is a targeted M04 correction candidate for that exact finding. It imports the exact M03 `LeaseScope` type and requires the same Store object, project, task id, owner and generation across Supervisor, bound callback, lease and DocumentGrant before entering the native binder. The new test `test_wrong_project_refuses_before_native_binder` and the local 25/25 source-slice witness exercise the P1-claim/P2-grant refusal. This is not a general authentication of DocumentGrant provenance: the trusted controller must still create the grant, and request origin / `objective_version` remain UNKNOWN.

R07's earlier composition receipt `evidence/r07/supervisor-live-gh-cas-composition-20261216/RECEIPT.md` blob `74e8ccce3bb9df9a724a626c64925eddb84c1f21`, branch `support/r07-supervisor-live-gh-cas-composition-20261216` @ `624f5766637fd3d3934b7abb3ecb116d0bc46628`, proves the intended same-grant direct callback path through M03 Supervisor → existing M04 controller → native Hermes registry/CAS → M06 verifier, with five synthetic Popen calls and sticky STOP. It did not use this new strict adapter. Both receipts are reused, not replayed.

Decision: keep the adapter as a **targeted correction candidate**, not as a duplicate composition proof. New M03→M04 callsites should not use the boolean-only direct callback boundary with independently supplied grant data; they should use the strict adapter or an equivalently project-bearing contract. Integration remains BLOCKED until the exact M03 source/API is available in the checkout, M04 package tests pass, and the core.py/PR99 overlap is reconciled. The 7 maintained adapter tests were added but not executed in a full package checkout.

R07 also leaves `Supervisor.cycle()`, proposal/model/approval lifecycle, request origin, `objective_version`, DocumentGrant provenance and admitted runtime thread affinity unqualified. Its M04 reader used the parent-chain candidate, not the later combined ELF guard. No activation or promotion follows from this evidence.
