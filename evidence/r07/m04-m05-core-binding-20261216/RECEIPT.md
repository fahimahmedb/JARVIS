# R07 — M04 controller → M05 core project-binding composition

**Verdict:** `PASS_SCOPE_R07_M04_M05_PROJECT_BINDING_COMPOSITION`  
**Finding:** `FINDING_M05_CORE_CANNOT_PROVE_DOCUMENT_GRANT_PROJECT`  
**Disposition:** `PASS_SCOPE` / `PARK_MAIN_INTEGRATION_AND_LIVE_ROUTE`

## Exact sources and current state

- Main HEAD used as this evidence branch base at creation: `4119bcd6fbb24c4dc4875b6df54a8be217ac3934` (commit `docs(M05): clarify main-only ETAT receipt change`). ETAT blob: `943620532b8b42762823e78c75fcd1a33a934365`.
- M04 main controller: `jarvis/m04_controller.py` blob `044a820bccb84ff87db9744c21e6953feddf1538`; its signature has no `m03_scope` parameter and it does not bind the trusted M03 project to `DocumentGrant.project`.
- M04 candidate: branch `m04/controller-m03-project-binding-20261216`, HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, source blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`. Its `guarded_document_controller` requires the caller-supplied trusted M03 scope and refuses when `m03_scope[1] != grant.project`.
- M04 candidate versus branch-base main: 16 ahead / 67 behind, merge base `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`; candidate remains unmerged and was not rebased.
- M05 PR94 remains OPEN/DRAFT, HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`, no reviews, not merged. Exact core blob `3199bb1029367c2a2d446aaf3c827e304f358c06`; exact projection parser blob `52728b0d74aa43760636970346a125f04741cfd2`.
- Synthetic document fixture blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Executed composition witness

Local isolated scratch only. Exact source snapshots were transferred and checked with `git hash-object` before execution:

- M04 candidate controller: `77450c3f3bdbb204b610fe25c7c974a6814b2a56`.
- M05 core: `3199bb1029367c2a2d446aaf3c827e304f358c06`.
- M05 fixture: `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

**CPython 3.13.5**, command `python3 -S -B witness.py`, exit 0:

- wrong project refused as `DOCUMENT_CONTROLLER_PROJECT_SCOPE` before transport construction;
- absent/malformed M03 scope refused before transport construction;
- matching synthetic project reached the M04 projection seam once;
- callback retained after controller close refused as `DOCUMENT_REVOKED`.

The M04 `GhReadOnlyGet`, `GitHubDocumentReader`, and `document_result` dependencies were explicit synthetic stubs. The M03 scope/status was a synthetic fixture, not a trusted request-origin proof.

**Node.js v22.16.0**, command `node --experimental-strip-types --test m05-compose.test.mjs`, exit 0: 4/4 PASS, 0 failures. The exact M05 core parser:

1. accepted the M04-bound synthetic payload while preserving `stop_barier`, `quiescence` and `verified_completion` as `UNKNOWN`;
2. also accepted the deliberately unguarded p2-grant payload paired with a p1 status scope;
3. rejected an outer/status scope mismatch;
4. rejected claims that STOP, quiescence or completion had become known.

## Challenge and interpretation

The unguarded p2/p1 counterexample is expected and material: the M05 core schema sees the M03 status scope and document projection, but the projection contains no `DocumentGrant.project`. M05 therefore cannot establish project authority on its own. The project-binding check must exist in the M04 controller before the document read/projection is produced. The candidate M04 guard refused the mismatched grant before transport construction in this bounded test.

This confirms the correct boundary; it does **not** show that the candidate has reached main or that the live route is safe. Main's current M04 controller blob remains `044a820…`, without the new binding parameter. The candidate branch is substantially diverged and must not be merged/rebased by R07.

## Limits — not promoted

No actual M03 `read_status`, trusted request provenance, M04 GitHub reader/transport or `document_result`, Hermes registry/runtime, M05 HTTP route, M06 verifier, React/Vitest, DOM, renderer, WebKit/Safari/iPhone, real project, network, Oracle or Quant was executed. This is a scoped DEV composition contract test, not native integration or end-to-end qualification. M05 parser and M06 verifier receipts from earlier R07 lots are reused as prior scoped evidence, not re-executed here.

No product code, main, ETAT, PR94, M04 owner branch, permission, STOP, service, project, cost or activation was changed. No STOP was lifted; no blocked or masked work was replayed.

## Next action

M04's owner must reconcile the candidate against current main, run the applicable full M04 controller tests on the exact candidate and obtain the required review before integration. R07 will not modify the M04 owner branch. Keep live-route adoption PARKED until the project-binding gate is integrated and the trusted M03 scope/admission is actually established.
