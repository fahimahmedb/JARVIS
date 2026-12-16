# R07 — M03 Supervisor lease → M04 project-binding controller composition

Date: 16 décembre 2026  
Type: evidence-only DEV source-slice. No product source changed.

## Verdict

PASS_SCOPE_R07_SUPERVISOR_TO_M04_PROJECT_BINDING_COMPOSITION /
BLOCK_SUPERVISOR_CYCLE_CALLSITE_AND_FULL_PACKAGE_REGRESSION /
KEEP_UNKNOWN_GRANT_PROVENANCE_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION /
PARK_NATIVE_RUNTIME_AND_PROMOTION.

## Why this lot was distinct

The prior R07 receipt support/r07-supervisor-live-gh-cas-composition-20261216 (HEAD 624f5766637fd3d3934b7abb3ecb116d0bc46628, issue #21 comment 7758070235) already composed the new Supervisor API with the older M04 controller, GhReadOnlyGet candidate, GitHubDocumentReader, Hermes registry and M06 verifier. The subsequent source-slice receipt support/r07-supervisor-m04-source-slice-composition-20261216 (HEAD 9470b00fe6d8717d674b31036806b296b2aab013, issue #21 comment 7758184067) exposed the trusted-caller cross-project misbinding on that older controller. Neither receipt was replayed. This lot tests the distinct M04 project-binding candidate that was produced in response to that finding.

M04 subsequently published a distinct project-binding controller candidate. This lot tests only that new controller contract against the already-published M03 Supervisor.claim_document_scope method.

## Exact subjects

- Main at evidence-branch creation: a3fa4dc756695652ee994d4f04acfcd550f8cde6; ETAT blob e18e86aa264869b494f7cd289f9f7909bd223116.
- R07 role: roles/r07-integration-fonctionnelle.md, blob 0cf06cb40f7456ce5ca2d4ba09b0d61eb9e7addd.
- M03 candidate: m03/lease-backed-supervisor-bridge-dev-20261216 @ 9ca7af6c5d13c9d582fc8afbf5f77a0c028e1d44; jarvis/supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb. The exact Supervisor.claim_document_scope source slice (lines 56–74) was executed.
- M04 candidate: m04/controller-m03-project-binding-20261216 @ 5ae667f920f9b87b2d24045b61520e4eb854ec7d; jarvis/m04_controller.py blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56. The full controller source was embedded and its Git blob SHA was checked by the witness; SHA-256 27effdd6298bcac41bd3b8f6982b3d250e2a5e44d6b6e5c0318777884ef91ed9.
- Both candidate branches are divergent from current main: M03 23 ahead / 55 behind (merge-base b9c46a2903f9486bf77e11f99ee4ca429df0eeb8); M04 16 ahead / 190 behind (merge-base 8066db88b244ffcc6cfc25a9bd2bf96dd130f06a). No rebase or merge was attempted.

## Test actually executed

- Command: python3 -I -S -B witness.py
- Environment: CPython 3.13.5 / Linux.
- Exit code: 0; six composition assertions passed.
- The exact M03 method is executed with a minimal Store/GitMemory/DocumentGrant fixture. The exact full M04 controller file is executed. GhReadOnlyGet, GitHubDocumentReader and document_result are stubs; no real gh executable, network, token or credential is used.

### Results

1. Supervisor.claim_document_scope passes allowed_projects=(grant.project,) to the Store fixture. A higher-priority task in p2 is present, but a grant for p1 returns the p1 lease.
2. The caller adapter constructs m03_scope=(lease['id'], lease['project']) from that same returned lease and passes the returned callback to M04. The project-bound M04 controller accepts the matching p1 grant and performs one synthetic read.
3. When the callback reports revoked, M04 latches refusal; making the raw callback return true again does not restore the context. No second read occurs.
4. A p2 grant paired with the p1 scope is refused as DOCUMENT_CONTROLLER_PROJECT_SCOPE before transport construction.
5. Missing, malformed and wrong-project scopes are refused before transport construction.
6. A pre-stopped lease callback is refused as DOCUMENT_REVOKED before transport construction.

Counters on the intended path: one transport stub construction, one reader stub construction, one synthetic document read. Negative cases did not increment them.

## Harness correction (RED preserved)

The first scratch attempt failed before scenario assertions because the harness wrapper omitted Supervisor.__init__ (TypeError: Supervisor() takes no arguments). This was a harness-only defect. The wrapper was corrected to initialize the Store and memory catalogue; no product source, test criterion or expected result changed. The initial failure is retained in red-harness.log; the final successful run is terminal.log.

## Limits and decision

- This is not a full package test: the M03 Store.claim/scope_for_lease implementation is a fixture here. M03's separate 18/18 SQLite source-slice receipt is reused, not rerun or recounted.
- The M04 GitHub transport, reader and document_result are stubs. The native Hermes registry and M06 verifier are not executed in this lot; their prior R07 composition receipt is not replayed.
- M03's Supervisor.cycle() is not called and still has its separate admit_next() / store.run_once() path. No production callsite from cycle to claim_document_scope or M04 is demonstrated.
- M03 returns (lease_dict, is_running_callback) while the M04 candidate expects m03_scope as a list/tuple. This witness uses the narrow caller adapter (lease_dict['id'], lease_dict['project']) from the same lease. It proves source-slice compatibility under that trusted adapter, not that a native status/callsite already supplies it.
- The M04 guard checks project equality only. It does not authenticate the provenance/freshness of the M03 status, bind the callback cryptographically to the tuple, prove request origin or objective_version, establish credential isolation, or make remote effects atomic with STOP.
- The M03/M04 branches remain candidates; no package regression, runtime, iPhone, real project, Oracle or Quant path is qualified. C2 and all STOPs remain unchanged.

No product source, consumer branch, main, ETAT, permission, STOP/C2, service, network, credential, Oracle, Quant state, real project, cost, installation, deployment, activation, merge or rebase changed.

## Next consumer

M04 should consume this exact project-binding composition and run its maintained controller regression on an exact checkout. M03/M04 still need a trusted callsite that carries the same lease, project scope and callback into the controller, plus package regression. M06 may review the exact evidence independently. R07 does not promote or approve the candidate.
