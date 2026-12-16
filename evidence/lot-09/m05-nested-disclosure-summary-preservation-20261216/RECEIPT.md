# M05 — nested disclosure summary-content preservation assertion

Date: 2026-12-16  
Verdict: `PASS_SCOPE_TEST_ASSERTION_ARTIFACT_ONLY` / `NOT_EXECUTED` / `PARK_NATIVE_VITEST_EXECUTION`.

## Identity

- Follow-up branch: `m05/nested-disclosure-summary-preservation-20261216`.
- Base: M05 nested-disclosure test candidate `dbe365fcf97bb5cfdb3e628881709d1f4432d82f`.
- Test-only commit: `6df76a92f50ef24973d97d11a6e99e474df567f0`.
- Test path: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-view.test.tsx`.
- Previous test blob: `b18e9cbed061e8b9dd2af21a575239427af1b141`.
- Updated test blob: `dae43360289d5ebab642630917c4c4b333b694e4`.
- Transverse challenge consumed: `evidence/transverse/m05-nested-disclosure-review-20261216/RECEIPT.md`, blob `768ef5ab764d2148827170c1afebf5be6f63e3de`.

## Correction

The prior `visible()` helper asserted only that the accessible summary container existed. It did not assert that the summary content remained unchanged after a refresh containing an unrecognized nested field.

The test-only correction:
- adds `summaryText()` to read the accessible summary's text content;
- captures a non-empty summary snapshot before opening the raw detail and refreshing;
- compares the post-refresh summary text to the original snapshot.

The assertion is added to all three relevant cases: unknown root-level field, unknown search-level field, and unknown match-level field. Existing raw-detail-hidden and sentinel-not-visible assertions remain.

## Verification

Static readback after commit:
- exactly one test file modified from the stated base, +10/-0;
- one summary-text helper;
- three non-empty snapshots;
- three exact summary-preservation assertions;
- root/search/match hostile sentinels remain present;
- no parser, core, fixture, view, product, workflow, PR94, or main file changed.

This is source-artifact verification only. No React/Vitest test, TypeScript build, renderer build, DOM, WebKit/Safari, simulator, or iPhone execution was performed. The original fixture import/name mismatch and approved renderer/fixture handoff remain unresolved; do not execute the evidence directory directly or rename the fixture to force a pass.

## Reconciliation against current main

- Current main observed at final reconciliation: `28be3a12a3b50525685f4b9e97d2ff91a1796476`; the latest main commit is `docs(M01): record SSH ignore and systemd install findings` and changes only `ETAT.md`.
- The original test file path is absent on current `main` (GitHub contents lookup returned 404). This patch therefore updates only the stale M05 evidence copy; it is not a patch to a current main product/test file.
- Comparison of current main to this follow-up branch: diverged, 156 commits ahead / 460 behind, merge-base `f58ab30710f217b11912e5251eb3dccac63ac885`. The branch inherits the older M05 evidence history. Do not rebase, merge, or promote it as a current main change.
- Comparison against its exact M05 source base `dbe365fcf97bb5cfdb3e628881709d1f4432d82f`: 3 commits ahead / 0 behind, limited to the 10-line test assertion correction and this receipt (including its reconciliation update).

## Limits and next action

- This follow-up branch is isolated and does not modify the original M05 branch or `main`.
- The original M05 chat's activity remains UNKNOWN; no exclusive takeover is claimed.
- The correction strengthens the assertion but does not prove runtime behavior or native disclosure safety.
- After the approved renderer/fixture handoff and applicable mobile-environment admission, run the exact native Vitest suite on the pinned sources. Keep Safari/WebKit, simulator, and physical-iPhone qualification separate.
