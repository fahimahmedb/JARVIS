# R07 — M03 Supervisor claim → M04 strict LeaseScope adapter

Date: 16 décembre 2026  
Type: evidence-only DEV source-slice. No product source changed.

## Verdict

PASS_M03_SUPERVISOR_TO_M04_STRICT_CLAIM_ADAPTER /  
BLOCK_NATIVE_REGISTRY_CAS_AND_SUPERVISOR_CYCLE_WIRING /  
PARK_FULL_PACKAGE_AND_RUNTIME.

## Why this lot was distinct

Earlier R07 work already tested (without replay here):
- the project-only callback guard (11/11; issue #7758451576);
- the previous M04 wrapper with the M06 CAS binder (7/7; prior R07 receipt);
- M03's reduced SQLite source-slice (18/18; receipt blob `60d0b318d707a6a00cf9e16cd8d1df8299a46eba`).

M04 then published a new strict adapter which checks the exact M03 LeaseScope behind the bound callback, including Store identity, project, task ID, owner, generation and exact bound method. This lot tests only the new M03→M04 contract against the exact new source blobs. It does not rerun those earlier tests or M04's 25 assertions.

## Exact subjects

- Main at branch creation: `23c222c0f35469c5dc1853d95865d6403aeaaad7`; ETAT blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`.
- M03 LeaseScope producer: `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`; `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`. Exact LeaseScope and Store.scope_for_lease fragments were executed.
- M03 Supervisor bridge: `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`; `jarvis/supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`. Exact Supervisor.claim_document_scope method was executed; it returns `(lease, scope.is_running)`.
- M04 strict adapter: `m04/controller-owned-registry-cas-composition-20261216` @ `04d7a8be4997b21ea7089a701b9daa876bc66405`; `jarvis/m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`. The exact full source file was embedded and its Git blob SHA verified; SHA-256 `74a09a470133a10fb94ecddeb5d989b6ebe97153dc90bffeead3f678e9a71d42`.
- Candidate branches remain divergent from current main at test start: M03 23 ahead / 70 behind (merge-base `b9c46a2903f9486bf77e11f99ee4ca429df0eeb8`); M04 30 ahead / 33 behind (merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`). No rebase or merge was attempted.

## Test actually executed

- Command: `python3 -I -S -B witness.py`
- Environment: CPython 3.13.5 / Linux.
- Exit code: `0`; 11/11 strict-claim assertions passed.
- Exact source executed: M03 LeaseScope class, M03 Store.scope_for_lease method, M03 Supervisor.claim_document_scope method, and the full M04 controller source.
- Fixtures: Store.claim and Store._active row are synthetic; DocumentGrant and GitMemory are typed fixtures. The M04 native wrapper is stubbed after loading the exact M04 module; the M06 CAS binder is not executed.

### Results

1. The exact M03 Supervisor method returns a lease and the bound LeaseScope.is_running method; the bound method's `__self__` is the exact LeaseScope instance.
2. The exact M04 adapter accepts the matching claim only when Store identity, project, task ID, owner, generation and bound method all match; it forwards the exact callback unchanged to the wrapper stub.
3. A p1 lease/callback paired with a p2 grant is refused before the wrapper.
4. A callback from a different lease in the same project is refused before the wrapper.
5. A callback from a different Store is refused before the wrapper.
6. A stale/mutated lease generation is refused before the wrapper.
7. A caller-owned lambda is refused before the wrapper.
8. An unadmitted project is refused by M03 before Store.claim.
9. An empty claim is refused by M04 before the wrapper.
10. The exact LeaseScope poll returns false after the Store fixture marks the lease stopped.
11. No negative case invokes the M04 native wrapper stub.

## Harness correction (RED preserved)

The first scratch attempt passed the expected M03 refusal expression as an argument to the refusal helper. Python evaluated that expression before entering the helper, so the expected `DOCUMENT_PROJECT_NOT_ADMITTED` escaped the capture block after the first eight assertions passed. The harness was corrected to capture the M03 refusal directly and to test M04's empty-claim refusal separately. No source pin, product code or acceptance criterion changed. The initial failure is retained in `red-harness.log`; the final successful run is `terminal.log`.

## Limits and decision

- Store.claim and Store._active remain fixtures. The exact LeaseScope, scope_for_lease and Supervisor method fragments execute, but the SQLite Store is not executed here. M03's existing 18/18 reduced SQLite receipt is reused, not rerun or recounted.
- The M04 adapter is exact source, but its downstream guarded_native_document_controller is stubbed. The native Hermes registry, M06 CAS binder and actual tool registration are not executed in this lot. Prior R07 M04/M06 evidence is not replayed.
- M03 Supervisor.cycle is not called. The current candidate adds claim_document_scope, but no main-cycle callsite is demonstrated by this test.
- M04's own receipt reports 25/25, but M06 has recorded a witness-custody mismatch between the locally executed and committed witness. This R07 test is independent and does not rely on that 25/25 result; the maintained package test and full checkout regression remain unexecuted.
- Grant provenance, request origin and objective_version are still trusted-controller responsibilities; the adapter binds the claim to the exact LeaseScope but does not authenticate who created the DocumentGrant.
- No real project, network, credential, Oracle, Quant, iPhone, runtime, activation, cost or deployment is qualified. C2 and all STOPs remain unchanged.

No product source, consumer branch, main, ETAT, permission, STOP/C2, service, network, credential, Oracle, Quant state, real project, cost, installation, deployment, activation, merge or rebase changed.

## Next consumer

M03/M04 should wire this exact claim adapter into the admitted Supervisor/controller callsite without exposing the lease or callback to model/tool arguments. M04 must execute its maintained strict-scope test on an exact checkout with witness custody reconciled. M06 should then independently review the native registry/CAS path and full package regression. R07 will test only new callsite/source blobs; it will not replay the 11 assertions or earlier receipts.
