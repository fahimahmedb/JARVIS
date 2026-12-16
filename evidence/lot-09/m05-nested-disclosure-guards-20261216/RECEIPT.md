# M05 — nested disclosure allowlist test coverage (DEV only), 2026-12-16

Decision: `PREPARED_SCOPE_M05_NESTED_DISCLOSURE_GUARDS / NOT_EXECUTED / PARK_NATIVE_DOM_EXECUTION`.

## Identity and scope

- Evidence-only branch: `dev/m05-nested-disclosure-guards-20261216`.
- Base: M05 DOM-fixture candidate `eec33891c45940cd40788aa853702975f872c0a2`.
- Test-only commit: `1ca08049a21ea390c7c03eb5b795e641fc028c6b`.
- Test path: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-view.test.tsx`.
- Previous test blob: `695dd7bd7ddb41c9d0736a730ef0abca48adbdd0`; new test blob: `b18e9cbed061e8b9dd2af21a575239427af1b141`.
- Exact branch comparison from the base: one modified file, +30/-0; no parser, core, fixture, view, product or workflow file changed.

## New coverage candidates

The exact parser already applies `exactFields` to the projection root, each search object and each match object. The permanent DOM-copy test previously injected an unknown evaluator-only field only at the projection root. Two additional cases now cover:
1. an unknown `capture` field on `document.searches[0]`;
2. an unknown `capture` field on `document.searches[0].matches[0]`.

Each candidate test expects the reported summary to remain visible, the raw-detail button and raw projection to remain unavailable, and the injected sentinel not to appear in the host text. The existing root-level test is preserved.

Pinned inputs, unchanged:
- parser: `52728b0d74aa43760636970346a125f04741cfd2`;
- view: `79d24a044cc6791640375236f1c10d30be5fd625`;
- core: `3199bb1029367c2a2d446aaf3c827e304f358c06`;
- fixture: `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Verification and limits

- Static artifact readback: 6/6 assertions PASS (branch HEAD equals the test commit; exactly two new cases; both nested sentinels present; raw-detail button assertions present; original root-level case retained).
- This 6/6 result verifies the committed source artifact only. It is **not** an execution of either new test and is not a functional PASS.
- The `.tsx` file remains an evidence copy, not a native Vitest checkout. It imports `m05-consultation-projection.fixture.json`, while the archived fixture is named `fixture.json`. Do not execute the evidence directory directly or rename the fixture to force success. An approved handoff must materialize the same fixture blob under the imported name.
- React/Vitest, renderer build, DOM runtime, WebKit/Safari, simulator and physical iPhone remain `NON_EXECUTED`.

No parser/core/product change, no PR94 mutation or merge, no ETAT/main change, no service/auth/runtime action, no permission or STOP change, no installation, cost, deployment or activation.

Next action: after the applicable distinct review and approved renderer/fixture handoff plus mobile-environment admission, run the native suite against the exact pinned sources and both new cases. Keep renderer integration, WebKit/Safari, simulator and physical-iPhone qualification separate.
