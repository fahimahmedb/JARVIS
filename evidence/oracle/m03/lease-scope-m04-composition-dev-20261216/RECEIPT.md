# M03 → M04 — LeaseScope / guarded controller composition

Date: 2026-12-16
Role: M03, active mandate “Autonomie sans chat, ressources dédiées”.
Verdict: PASS_SCOPE_M03_M04_LEASE_CALLBACK_COMPOSITION_SOURCE_SLICE_8_OF_8 / NO_CHANGE_REQUIRED_M04_GUARD_INTERFACE / BLOCK_SUPERVISOR_TRUSTED_CALLSITE_NOT_PRESENT / PARK_M03_SUPERVISOR_WIRING_PENDING_TRUSTED_CALLSITE_AND_PR99_RECONCILIATION.

## Objective and boundary

Verify that the M03 candidate LeaseScope callback can be passed as the trusted is_running callback to the existing M04 guarded_document_controller. This is a source-slice composition check only. It does not claim a Supervisor integration, package qualification, runtime access, or admission.

The existing M04 R3C composition receipt exercises the earlier strict_bound_read callback through the binder. This witness exercises the newer lease-backed M03 callback and the M04 guarded controller boundary; it does not repeat the R3C callback test.

## Exact source pins

- Base main at publication: 59d1374049d7d75dd9a47b2b3e3420bbeb46b508. At latest readback, main was 504bcdfa9fc481bcfdff10f49e29f4f4cbae0b8b, four commits ahead of the base; all four main-side changes touched ETAT.md only. This branch changes only its three evidence files, with no product-source path overlap. No rebase is required for this evidence-only branch.
- Main jarvis/core.py blob: c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601. Exact source slices used: Store.claim, Store._active, Store.stop.
- M03 candidate branch m03/lease-backed-scope-producer-dev-20261216, commit 73450f14da91adb7702b5e2f5f8009498d220235; jarvis/core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe. Exact source slices used: LeaseScope and Store.scope_for_lease. This candidate is not on main.
- Main jarvis/memory.py blob: 74fe8113f3512d58450d3342d33ed8cdaebd8d56. Exact DocumentGrant class used.
- Main jarvis/m04_controller.py blob: 044a820bccb84ff87db9744c21e6953feddf1538. Exact guarded_document_controller body used.
- Main jarvis/supervisor.py blob: d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea. Read-only integration check: Supervisor.cycle calls Store.run_once; it does not retain or pass the exact lease to M04.
- Main jarvis/core.py Store.run_once is in blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601; it claims internally, calls observe, then finish, and returns no lease to a controller.
- The current repository search found no callsite for guarded_document_controller outside its definition. The existing M04 guard accepts the callback; no M04 patch is required for this interface.

## Test execution

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.
Command: base64 -d witness.py.gz.b64 | gzip -dc | python3 -I -S -B -
Result: 8 tests, 8 passed, exit 0.
Uncompressed witness SHA-256: faf3eaa0faa7d50281615ba17a445e4c5d77630b0628cb6aafa8ed8c1c81c957.
Compressed witness payload SHA-256: 690decba707db43603a03fd26d6806bef68ad189a321c81f4c0e3f542beed0f2.
Terminal log SHA-256: 4c6dc0fb9d9a3fbe001759272ae29e1302e2fdad3e5f0c2953e5c35659ee18b3.

Covered cases:
1. Nominal claim → immutable LeaseScope → M04 guarded controller → two synthetic read-only GETs; escaped callbacks are revoked after context closure.
2. Grant project mismatch rejected before controller/transport creation.
3. Project STOP during the first in-flight GET: that one synthetic GET is already in flight; the post-read guard revokes the context and blocks the next GET. RESUME does not restore the old lease generation.
4. Database project drift fails closed before any GET.
5. Expired lease reclaimed with a higher generation: the old scope is refused; the new scope is valid.
6. Expiry observed by the M04 latch remains sticky even if the fixture row is later extended.
7. Global STOP refuses controller creation before transport creation.
8. Malformed lease identity and stale generation are refused.

## Challenge and limits

A read-only GET already in flight may finish after STOP. The callback is polled before subsequent requests and after the read; it is not an atomic cancellation primitive for a remote request already started. This is a documented limitation, not evidence of cancellation.

The SQLite schema is reduced. document_result, GhReadOnlyGet and GitHubDocumentReader are deterministic doubles. No real network, credential, GH executable, GitHub request, Hermes binder, package suite, Supervisor cycle, Oracle, Quant service, or real project was executed. No runtime or end-to-end claim is made. The exact M04 guard function and exact DocumentGrant class were executed against the M03 source slices.

## Integration decision

PASS is scoped to the callback interface composition only.
NO_CHANGE_REQUIRED_M04_GUARD_INTERFACE.
BLOCK_SUPERVISOR_TRUSTED_CALLSITE_NOT_PRESENT: Supervisor.cycle delegates to Store.run_once, while run_once consumes the lease internally and does not expose it; no M04 controller callsite is present.
PARK product wiring until a minimal trusted M03 Supervisor/controller path obtains the exact Store.claim lease and passes LeaseScope.is_running to M04. Reconcile the existing T9/PR99 work before modifying the overlapping Supervisor admission surface. Origin-of-request and objective_version remain separate unresolved bindings.

Old M03 chat activity remains UNKNOWN. Issue #21 was updated at 03:08:06Z; the latest M03 activity observed remains comment 7757226377 at 02:40:47Z, which published the same broader M03→M04 lease-scope producer candidate branch 73450f14da91adb7702b5e2f5f8009498d220235. No newer M03 comment was present at that readback; this absence is not proof of cessation. This relay's witness is a separate source-slice subtest of that candidate against the M04 guard; it did not modify the producer branch, Supervisor, PR99, or the original candidate artifacts. No cessation or quiescence is inferred, and this branch does not claim takeover of the shared Supervisor-wiring lot. ETAT.md consolidation and issue #21 notification are PARKED while that broader M03→M04 lot remains UNKNOWN, to avoid concurrent ownership or an overwrite of the original M03 work.

No product source, PR99, PR106, permission, STOP/C2, service, runtime, Oracle, Quant, real project, cost, credential, installation, deployment, merge, or activation was changed. No distinct reviewer or approval is claimed.
