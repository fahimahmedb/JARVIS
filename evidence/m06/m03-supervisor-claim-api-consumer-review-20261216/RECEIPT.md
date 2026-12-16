# M06 — M03 Supervisor-owned claim API consumer review

Date: 16 December 2026. Read-only consumer/source reconciliation; no execution or integration.

Verdict: PASS_SCOPE_M06_M03_SUPERVISOR_CLAIM_API_CONSUMER_RECONCILIATION / SUPERSEDE_M03_PRODUCER_API_ABSENT_AT_SOURCE_LEVEL / FINDING_SUPERVISOR_M04_CALLSITE_COMPOSITION_NOT_PRESENT / KEEP_BLOCK_TRUSTED_GRANT_PROVENANCE_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION / PARK_NATIVE_BINDER_PACKAGE_AND_RUNTIME / NO_PROMOTION.

## Canon and exact objects

- JARVIS main base: dded3cf450c700e0cd08315342650d4ef66a2fb0.
- M03 candidate: m03/lease-backed-supervisor-bridge-dev-20261216 @ 9ca7af6c5d13c9d582fc8afbf5f77a0c028e1d44; based on m03/lease-backed-scope-producer-dev-20261216 @ 73450f14da91adb7702b5e2f5f8009498d220235.
- M03 receipt blob: 82738bf7e5fd02ac00a046abd3bf561bde1e9be4. Supervisor source blob: 1abc6f00e0433c47b7ce999c20a2a374989b14cb. Core source blob: 8d94f837c7c40f39e9478fda6715012883c5c6fe. Added test blob: 5ee95fe0075f900a2ac626f638e7cb4040e69608. Producer witness blob: c157e7bb15808b5a7db8451e9e832ffbbff5fe4c. Producer terminal blob: 24e1d97565d6875f592a19e3421c064c9a5d208c.
- M04 callback candidate: m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c; controller blob be9c32b853a01f267f4903a2d2ca3217d53083fa; M04 receipt blob 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d.
- Main source pins re-fetched: jarvis/supervisor.py blob d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea; jarvis/m04_controller.py blob 044a820bccb84ff87db9744c21e6953feddf1538; jarvis/memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56.

## Consumer reconciliation

1. The M03 DEV candidate now contains Supervisor.claim_document_scope(grant, ...). It type-checks an exact DocumentGrant, requires a matching usable GitMemory in the Supervisor catalog, calls Store.claim with allowed_projects=(grant.project,), then binds Store.scope_for_lease to the same expected project and returns the exact lease plus scope.is_running. This supersedes the earlier source-level finding that no Supervisor producer method existed.
2. The candidate's Supervisor.cycle() is unchanged: it calls admit_next() and then store.run_once(); it does not call claim_document_scope or pass a callback to M04. The M03 candidate branch has no M04 call site.
3. The M04 candidate helper guarded_native_document_controller accepts an is_running callback from its caller and passes it into guarded_document_controller/bind_document_tool. It does not obtain the lease from Supervisor. Current main jarvis/m04_controller.py does not contain this helper, and current main jarvis/supervisor.py does not contain claim_document_scope.
4. DocumentGrant is a frozen dataclass with structural validation of project, commit and source pairs. Its provenance is not authenticated by the M03 method; the M03 receipt explicitly requires a controller-owned grant. It is not a cryptographic capability. Request origin and objective_version remain unbound.
5. The M03 candidate is still unintegrated and divergent: the recorded compare against current main was 22 commits ahead / 34 behind, merge-base b9c46a2903f9486bf77e11f99ee4ca429df0eeb8. Existing core.py overlap with PR99 remains. No rebase, PR, merge or promotion.

## Test evidence and limits

M03 reports 18/18 PASS on a source-slice witness with reduced SQLite/schema/event collaborators and typed DocumentGrant/GitMemory fixtures. M06 consumed that result and did not rerun it. The three maintained tests in tests/test_supervisor.py and the full package suite were not executed. The M04 candidate's 4/4 source-derived witness is also not a native binder or full-package test. This M06 review executed no tests.

The producer API is a useful DEV component, not an integrated producer-to-consumer path. No binder/native registry, complete package, real thread/process behavior, remote-effect atomicity, credential isolation, OS STOP, runtime, real project, Oracle, Quant, permission, cost, activation or deployment is qualified. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK.

## Decision and next admissible step

Keep the M03/M04 handoff PARK. The source-level absence of a producer method is superseded only on the unmerged DEV branch; the integration blocker remains because no trusted call site composes Supervisor.claim_document_scope with guarded_native_document_controller. M03/M04 must compose that exact path on an admitted synthetic DEV checkout, supply a controller-owned grant, execute the maintained package regression and obtain a distinct review. Resolve request origin and objective_version separately, and reconcile the core.py overlap with PR99 before any integration. M06 should consume that changed evidence without rerunning the 18 existing witness cases.
