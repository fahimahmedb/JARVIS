# M04 — M03 Supervisor LeaseScope consumer composition

**Verdict:** PASS_SCOPE_M03_TO_M04_TO_M06_FRAGMENT_COMPOSITION_23_23 / PARK_NATIVE_RUNTIME_AND_PACKAGE_REGRESSION / BLOCK_MAIN_SUPERVISOR_WIRING / UNKNOWN_ADMITTED_RUNTIME_THREAD_MODEL.

## Canonical pins

- Current main at review: 480c7e7220920af33bbbbdb8556c2a4cda3770e9; ETAT blob f6fb9d20a38ae7acbf329556b4270449113d774b.
- M03 bridge branch: m03/lease-backed-supervisor-bridge-dev-20261216 @ 5265c8c3e520ba7b9d5639aeebe05503b97afee4.
- M03 LeaseScope producer: jarvis/core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe.
- M03 Supervisor producer: jarvis/supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb; Supervisor.claim_document_scope returns the exact lease plus its bound scope.is_running callback after checking the exact DocumentGrant and a matching GitMemory.
- M03 prior receipt: evidence/oracle/m03/lease-backed-supervisor-bridge-dev-20261216/RECEIPT.md blob 60d0b318d707a6a00cf9e16cd8d1df8299a46eba; 18/18 source-slice assertions. Reused, not rerun.
- M04 consumer branch: m04/controller-owned-registry-cas-composition-20261216. M04 controller source blob before this adapter: be9c32b853a01f267f4903a2d2ca3217d53083fa; current branch controller blob after adapter: 066ddd668232ce908fad63fd4a716c544bed9034.
- M06 CAS binder source: jarvis/hermes_document.py blob c23e7d688a330862a7617a2e52765e6b1a83c19a; pinned Hermes registry source already checked at NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64, tools/registry.py blob cdb33762d9fdf370ddba65d7f7445e7403ab9d7f.
- New maintained M04 adapter test: tests/test_m04_supervisor_scope_composition.py blob b2d0b8feef211854d3c61633b12c24bed3e851d9.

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
- Exit 0; 23/23 PASS.
- Nominal path: SupervisorSlice claims only the grant project, produces a bound LeaseScope callback, M04 validates exact Store/project/task/owner/generation/type, the controller registers a scoped handler, projection succeeds, and M06 CAS removes the exact owned entry.
- STOP path: a project STOP invalidates the lease; M04 latches revocation; the handler fails closed; resume does not revive the old context; no second source read occurs.
- Counterexamples: alpha claim cannot bind beta grant; claim from another Store refused; caller-owned lambda refused; mutated lease generation refused; unadmitted memory refuses before Store.claim; None claim refuses before native scope creation.
- The witness imports the prior committed M04/M06 fragment witness from the same directory; that prior witness is the fake native registry harness. The Store and registry are synthetic fixtures, not the actual SQLite Store or native Hermes registry.
- Witness SHA-256: 8ea15613e892a0761c978ed4bdf32d2c630317e400910f443434362fc0a1f333.
- Terminal SHA-256: af474407688d8e403131957b71878728fb58629f87b7fc2b2134197b36501a51.

## Limits and remaining blockers

- Main still does not contain LeaseScope or Store.scope_for_lease in jarvis/core.py, nor Supervisor.claim_document_scope in jarvis/supervisor.py. The M03 bridge remains a branch candidate. This M04 adapter therefore refuses on current main until the exact M03 type/API is present; no M03 files were modified.
- Supervisor.cycle() still calls admit_next() then Store.run_once(); no real call site invokes claim_document_scope and this M04 adapter. The branch exposes the consumer API but does not integrate the scheduler call site.
- Prior R07 evidence (support/r07-controller-owned-hermes-cas-composition-20261216, receipt blob 2f51e0792476ecd60134b4ab8b36413708525dbe, run 209e300629bc787d4eab623b249bcbfb843616fe) already showed same-thread callback success and cross-thread sqlite3.ProgrammingError, with M04 refusing before transport. That witness used the predecessor direct Store.claim path, not this new Supervisor API; it was reused, not rerun. Hermes pinned dispatch is synchronous inline, but the admitted runtime thread model remains UNKNOWN. The new witness is same-thread only.
- Request origin and objective_version remain unbound/UNKNOWN. DocumentGrant provenance must come from the trusted controller; this adapter does not authenticate it cryptographically.
- The maintained adapter test file was added but not executed in a full package checkout. The actual native Hermes registry, real session overlay, full M04 regression suite, package suite and end-to-end scheduler call site were not executed.
- C2 remains STOP/NON_EXECUTED; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION; N4/N5 remain BLOCK. No real model, credential, gh binary, network, process child, Oracle, Quant, project, service, permission, cost, deployment or activation was touched. No rebase, merge, PR or promotion was performed.

## Next action

R07/M03 must consume the new M04 adapter on an admitted synthetic DEV checkout and prove the exact Supervisor claim → M04 adapter → native CAS binder path, including the actual runtime thread model and package regression. The real Supervisor.cycle call site, request origin and objective_version remain separate work. Do not replay the predecessor R07 witness; do not activate or hand off credentials.
