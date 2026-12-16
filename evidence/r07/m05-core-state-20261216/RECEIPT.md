# R07 — M05 core reader and disclosure-state integration

**Verdict:** `PASS_SCOPE_R07_M05_CORE_READER_STATE_SYNTHETIC`  
**Disposition:** `PASS_SCOPE` / `PARK_M05_REACT_VIEW_AND_NATIVE_APP_EXECUTION`

## Pinned sources and execution

- Evidence branch based on `main@b59c711dbf059df85b673f025b380fa666ed4f67`; `ETAT.md` blob `20385d9b8cbcbff47e78ac07e8a4c85b7b3e4c71`. The previous main observation `96195db35b1f5fdc9ee4fe76880913005af80ae5` differs only in `ETAT.md`.
- Exact M05 core reader source from PR94 HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`, blob `3199bb1029367c2a2d446aaf3c827e304f358c06`.
- Exact M05 parser source from the same PR94 HEAD, blob `52728b0d74aa43760636970346a125f04741cfd2`; a compressed byte-identical snapshot is included.
- M05 fixture: `fixture.json`, blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e` (1,141 bytes).
- PR94 remains OPEN/DRAFT, not merged. The separate nested-disclosure branch's React test file is pinned in the prior receipt but remains unexecuted here.

Node.js v22.16.0 ran both test files against the exact core and parser modules using `--experimental-strip-types`: **16/16 passed**, 0 failed. Node emitted its experimental type-stripping warning.

## Executed coverage

- `parseConsultation`: accepts the pinned synthetic DEV envelope; rejects scope mismatch and malformed task shape.
- `createConsultationReader`: fake `GET /api/status` uses same-origin credentials, `no-store`, `redirect:error`; the ready view's local SHA-256 fingerprint equals the digest of `JSON.stringify(document)`.
- Core-to-parser-to-view path: the resulting ready view is accepted by `summarizeProjection` and `canDiscloseProjection`, and the local proof disclosure opens.
- 401 → signed-out; non-200 → unavailable; malformed scope → unavailable. Failures are not retried.
- Suspend aborts an in-flight request and ignores its late success. Dispose aborts and prevents late publication.
- State transitions: stale event handlers cannot toggle a newer view; scope or document-hash changes close disclosure; same identity preserves it across refresh; loading hides it but preserves the key for the same returned snapshot; a null fingerprint is view-only and does not auto-reopen; unknown nested fields and unavailable transitions prevent or close disclosure.

## Limits — not promoted

This is a **synthetic Node test of source-derived DEV modules**, not a real endpoint or browser test. The fetcher is a local fake; no network, server, credentials, real project, or production service was accessed. The fingerprint is a local SHA-256 over serialized decoded content, not source authenticity or transport proof.

Not executed: React/Vitest `m05-consultation-view.test.tsx`, native M05 renderer/app, WebKit/Safari/iPhone route, full package suite, or strict TypeScript typecheck in this lot. The separate M05 strict-typecheck receipt is not replayed. No UI/DOM behavior is claimed.

No changes to main, PR94, M05 nested-disclosure branch, permissions, STOPs, admission, activation, services, real projects, or spend.

## Next action

R07's bounded M05 core/parser/state integration is complete. M05's owner must run the React/Vitest component test and the authorized renderer/mobile path before any UI or mobile qualification. R07 does not install dependencies, invoke a native build, or treat synthetic Node tests as an end-to-end app pass.
