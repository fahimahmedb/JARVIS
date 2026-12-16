# M05 — R3 source-overlay / builder-pin alignment

**Verdict:** `PASS_SCOPE_M05_R3_SOURCE_PIN_ALIGNMENT_DEV` / candidate-only. This receipt does not authorize or qualify a native build.

## Exact subjects

- Branch: `dev/m05-r3-ingress-floor-guard-20261216`, descended from `dev/m05-r3-stage-acceptance-guard-20261216` @ `924dbb48a6aae47e8d8f03d07be07bc9310ba695`.
- Builder source pins retained unchanged: core `b98e569f635597d8f5cf5a63660de4f85ee58592`; summary `d450d8acffd4b3cc306b24f2d2bc6a281aeb682f`; view `62d7c3ea322e9371e814955e2ddcd2dfa2e29070`; view test `37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2`; fixture `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.
- Updated overlay patch and stage writer are committed on this branch; new test `test_m05_r3_source_pin_consistency.py` asserts exact equality between the stage helper's post-overlay PINS and the builder runner's PINS, patch path coverage, fixture Git blob pins, and scratch inventory/reserve.

## Finding

The original stage helper output pins differed from the builder on three files (core, view, view test) and omitted the builder's `m05-consultation-summary.ts`. The source overlay patch likewise omitted the summary file. The builder would therefore reject the staged tree at its source-pin check even if staging and admission otherwise succeeded.

## Minimal correction

- Preserve the builder's already-selected exact input pins; do not roll back its source selection.
- Update the stage helper's after-overlay pins and patch to add the exact summary/core/view/test/fixture blobs expected by the builder.
- Recompute the helper and overlay patch fixture hashes.
- Update the expected post-overlay inventory to 6,748 files / 81,572,796 bytes and the corresponding TMPFS reserve expression.
- No product source, renderer, PR94, main branch or runtime was changed by this correction.

## Verification scope

Exact source blobs were fetched from the versioned evidence branches and re-created with GitHub's blob API; each returned the expected SHA. The stage helper's PINS now match the builder's PINS by source-level inspection in the update script. The committed Python regression test is designed to re-parse the actual stage writer and builder files in a normal checkout; full-checkout execution remains UNKNOWN. The new patch was not applied to the pinned Hermes source tree here; `git apply --check`, the stage source slice, toolchain acquisition and native build remain NOT_EXECUTED.

No systemd, network, local stock, protected scratch, package install, renderer, React/Vitest, DOM, WebKit/Safari, simulator or iPhone was executed. No staging preparation was replayed. No permission, STOP, cost, service, auth, deployment or activation changed.

## Remaining M05 blockers

`BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF` and `BLOCK_MOBILE_ENVIRONMENT_ADMISSION` remain unchanged.

Next action remains: after real admission of the existing build path and availability of the already-pinned local stock, verify source pins and run the R3 phases once under the existing envelope. Do not bypass EACCES or replay the earlier preparation.
