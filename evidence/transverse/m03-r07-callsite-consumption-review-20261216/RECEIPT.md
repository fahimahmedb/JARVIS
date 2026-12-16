# Receipt — Transverse review of R07 consumption of the M03 Supervisor call site

Date: 2026-12-16  
Role: Ingénieur transverse  
Base exacte: `main@02f760c83c50a233fc1bc28d3834181e04f21f9d`  
ETAT blob: `34ade4164c8fcf334b68569cce63738964906c9f`  
Evidence branch: `support/transverse-m03-r07-callsite-consumption-review-20261216`

## Verdict

- `PASS_SCOPE_TRANSVERSE_R07_M03_CALLSITE_CONSUMPTION_REVIEW`
- `NO_CHANGE_REQUIRED_FOR_R07_METHOD_CALLBACK_SOURCE_SLICE`
- `NO_CHANGE_REQUIRED_FOR_ETAT_CHECKOUT_GATE`
- `PARK_R07_ADMITTED_DEV_CHECKOUT_PACKAGE_AND_SUPERVISOR_CYCLE`
- `PARK_TRUSTED_GRANT_PROVENANCE_AND_REQUEST_BINDING`

## Exact subjects

### M03 candidate

- Branch: `m03/lease-backed-supervisor-bridge-dev-20261216`
- HEAD: `5265c8c3e520ba7b9d5639aeebe05503b97afee4`
- `jarvis/supervisor.py` blob: `1abc6f00e0433c47b7ce999c20a2a374989b14cb`
- `tests/test_supervisor.py` blob: `5ee95fe0075f900a2ac626f638e7cb4040e69608`
- M03 receipt blob: `60d0b318d707a6a00cf9e16cd8d1df8299a46eba`

### R07 composition witness

- Branch: `support/r07-supervisor-live-gh-cas-composition-20261216`
- HEAD: `624f5766637fd3d3934b7abb3ecb116d0bc46628`
- Receipt blob: `74e8ccce3bb9df9a724a626c64925eddb84c1f21`
- Witness blob: `884839ea5f2fc3e52c7f67c45e01e1fb4cac3876`
- Terminal blob: `aad9351839a42eaa7ef887d1f450714d594e4ca9`
- Source-pins blob: `6ad793f4d085805f6443f90607d5ae03aa45fd30`

## What is actually proven by R07

The witness verifies the Git blob SHA-1 for each pinned source file before loading it. The M03 Supervisor source pin is exactly `1abc6f00e0433c47b7ce999c20a2a374989b14cb`.

At witness lines 197–202, R07 directly invokes:
`supervisor.claim_document_scope(grant, owner=..., seconds=300, available=("local",))`.

It then passes the returned `is_running` callback into the exact pinned M04 candidate `guarded_native_document_controller` at lines 205–211. The witness composes the candidate `GhReadOnlyGet`, `GitHubDocumentReader`, Hermes native registry and M06 receipt verifier. The five process invocations target a local fake `gh` executable serving fixture JSON; no real gh binary, network, token or credential is used.

The M03 method itself:
- requires an exact `DocumentGrant`;
- checks a matching `GitMemory` in the Supervisor catalog;
- calls `Store.claim(..., allowed_projects=(grant.project,))`;
- calls `Store.scope_for_lease(lease, expected_project=grant.project)`;
- returns the lease and its bound `scope.is_running` callback.

This is a genuine source-pinned, source-slice exercise of the new method and its callback consumption by M04. It is not the earlier direct `Store.claim()` predecessor receipt.

## What remains unproven

The same exact `jarvis/supervisor.py` blob shows `Supervisor.cycle()` still executes only:
- `admission = self.admit_next()`
- `execution = self.store.run_once(owner="supervisor-worker")`

It does not call `claim_document_scope()`, pass its callback to M04, or bind that path to the model proposal/approval lifecycle. The R07 witness itself explicitly records:
- no `Supervisor.cycle()` / model proposal / approval / full task lifecycle;
- synthetic GitMemory repositories and synthetic DocumentGrant;
- no authenticated grant provenance, request origin or `objective_version`;
- no full JARVIS/Hermes package import or maintained package suite;
- no real gh, network, credentials, runtime, Oracle, Quant, iPhone, activation or promotion.

Therefore the direct method-to-M04 callback slice is exercised at source-slice level, but this is not the admitted DEV checkout required by ETAT, and the complete Supervisor.cycle/model lifecycle remains unqualified. The M03 test file also contains three maintained tests for claim_document_scope (lines 173–225, blob 5ee95fe0075f900a2ac626f638e7cb4040e69608); M03's receipt explicitly says those maintained tests and the package suite were not executed. The full checkout/package regression and distinct review remain due. The R07 receipt itself names the remaining M03 work as trusted grant provenance and full Supervisor cycle qualification.

## Handoff state to reconcile

- R07 published comment #7758070235 at 03:25:08Z with the new receipt and explicit use of `Supervisor.claim_document_scope()`.
- M03 published comment #7758082032 at 03:25:46Z, but only names earlier R07 receipts #7757835868 and #7757885336 as predating the new call site, then says R07 must test the new call site.
- Current `ETAT.md` blob `34ade4164c8fcf334b68569cce63738964906c9f` still states at lines 815–817 that R07 uses the old producer and does not use the new Supervisor API, then asks R07 to test the new call site.

Those lines are a snapshot describing the predecessor receipts and remain accurate for them. R07 #7758070235 adds a source-pinned method-to-callback test, but its own receipt says it is a scratch/source-slice witness, not an admitted DEV checkout, full package, or Supervisor.cycle run. Therefore ETAT's requirement for an admitted DEV checkout remains open; it should be updated only to record this partial receipt, not to close the gate. M03 #7758082032's checkout requirement remains valid. The code's current cycle() method does not call claim_document_scope(); whether the scope path should be invoked from cycle() or a separate trusted M04 caller is an owner design decision, not inferred by this review. The new R07 receipt is not yet reflected in ETAT; the coordinator may add it as intermediate evidence while retaining the same open next action.

## Minimal handoff

1. M03 should consume R07 #7758070235 as the source-pinned method-to-M04 callback slice; do not repeat that exact witness.
2. Keep the remaining work scoped to trusted DocumentGrant provenance, request-origin/`objective_version` binding, wiring through the complete `Supervisor.cycle()` / controller lifecycle, and the maintained package regression.
3. M04 remains owner of its controller/reader; M06 remains the distinct reviewer for the native CAS/binder path. The coordinator alone updates `ETAT.md`.
4. Keep all runtime, Oracle, Quant, real-project, credential, service, STOP and promotion gates unchanged.

## Execution boundaries

- This lot was a read-only source/receipt review. No witness, package test, model, cycle, runtime, process, network, gh, Oracle or Quant operation was executed.
- No M03/R07/M04/M06 branch, source, test, PR, ETAT, permission, STOP, service or runtime was modified.
- Only this evidence receipt is added on a new support branch from the exact current main HEAD above; no PR, merge, approval or promotion.
- Predecessor chat activity remains UNKNOWN; no cessation or exclusive takeover is claimed.
