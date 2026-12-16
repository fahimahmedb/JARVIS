# R07 — exact M04 → Hermes → M06 module composition (DEV only)

**Date:** 2026-12-16  
**Verdict:** `PASS_SCOPE_EXACT_M04_HERMES_M06_MODULES`  
**Disposition:** `PASS_SCOPE` / `BLOCK_M03_SCOPE_INTERFACE_NOT_EXPORTED` / `PARK_TRUSTED_BRIDGE_AND_LIVE_ROUTE` / `NO_CHANGE_REQUIRED_PRODUCT_CODE`

## Objective

Execute the exact relevant M04, Hermes and M06 modules together, using the corrected native binder callback contract. The exact M04 binder calls `result_reader(grant, args)`; this witness wires the M04 controller callback directly and does not use the earlier erroneous `partial(controller_read, grant)` adapter.

This is a bounded DEV-only module-composition witness. It is not a full JARVIS or Hermes package import, live route, production integration or E2E qualification.

## Canon and handoff reconciliation

- Evidence branch: `support/r07-exact-m04-hermes-m06-module-composition-20261216`.
- Branch base: `main@eff2cf4c40ff88b32f75545bfcef0627fe662935`; ETAT blob `c03319383498377e2972295cf7807fcaa291c6c6`.
- Current main rechecked at `fe6487e60e85ff9986e81048d48b505b9722acd1`; since branch base, seven commits changed only `ETAT.md` and the M06 consumer receipt `evidence/m06/r07-m03-scope-consumer-review-20261216/RECEIPT.md`. No tested product source changed; no rebase was performed.
- The primary successful run was recovered from the prior R07 chat's remote tool history: **02:59:01 CET (01:59:01 UTC)**, PID 87620, 554 ms. The exact command was `python3 -I -B -S integrated_exact_m04_m06.py`. The process tool reported `process_exit` but did not expose a numeric exit code. The primary output transcript is in `terminal.log`.
- The source script SHA-256 and Git blob were checked after the primary run. All 14 source files were re-hashed against their expected Git blob IDs and SHA-256 values; a later relay check confirmed the same values.
- The relay ran the unchanged script once more at 03:13:16 CET and observed the same output. That duplicate recheck is **not counted as a new test**.
- The previous chat's live activity remains `UNKNOWN`. At handoff, the Mac showed no active terminal sessions or test process; this does not prove that the chat itself had stopped.

## Ownership and exact source inputs

- M04 owns the controller and document binder. The test consumes candidate `m04/controller-m03-project-binding-20261216@5ae667f920f9b87b2d24045b61520e4eb854ec7d`, controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`. It remains unmerged; current main still has M04 controller blob `044a820bccb84ff87db9744c21e6953feddf1538`.
- M04 binder/reader/memory/core/model modules were loaded from the exact pinned JARVIS files.
- Hermes upstream `tools.registry` and `tools.arg_validation` were loaded exactly from `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- M06 exact modules: `tools.recovered_skill_guards`, `tools.m06_l10_receipt_dev`, `tools.m06_l10_transferred_receipt_dev`, and `tools.m06_l10_native_find_dev`.
- The manifest-pinned citation helper loaded successfully.
- Import-only shims were supplied for `hermes_constants` and `tools.context`. M04 `GhReadOnlyGet` was replaced with a synthetic GET/JSON double; the actual `GitHubDocumentReader` was executed.
- All source identities and hashes are recorded in `source-pins.json`.

## Executed composition

The primary run returned `PASS_SCOPE_EXACT_M04_HERMES_M06_MODULES`.

### Positive case

The exact M04 controller candidate, exact M04 binder, exact Hermes registry/argument validator and exact M06 verifier completed one nominal synthetic request. The direct two-argument binder callback was used. M06 returned an exact quote receipt with:

- `controller_coverage=COMPLETE_VERIFIED`
- `model_coverage=EXCERPTS_ONLY`
- `claim_status=UNKNOWN`
- `authority_granted=false`
- selected query bound to `alpha`, batch count 2.

### Negative and lifecycle controls

- Unknown argument: refused before transport.
- Duplicate `find_many`: refused before transport.
- Boolean document index: refused before transport.
- Bare worker thread without session context: refused.
- Worker thread with copied registry context: accepted.
- Escaped callback after controller close: `DOCUMENT_REVOKED`.
- Mismatch between the supplied synthetic M03 tuple project and the grant project: `DOCUMENT_CONTROLLER_PROJECT_SCOPE`.
- Revocation at controller entry: `DOCUMENT_REVOKED`.
- Revocation during read: refused, no projection published.
- M06 final revocation: `TRANSFER_AUTHORITY_NOT_CURRENT` after eight current-authority checks.

Observed counters: two synthetic transport constructions, 13 synthetic GET calls and three synthetic blob reads.

## Challenge — trusted M03 scope is still BLOCKED

A later independent M06 consumer review on current main provides the decisive qualification boundary:

- M06 review branch `m06/r07-m03-scope-consumer-review-20261216@c16da84f101af95cf2e21863e33185a01d9411c4`, receipt blob `2fa6e98fca16c8d1e8625b7c21a9549bddc69de9`.
- It re-read the R07 producer receipt `support/r07-m03-status-m04-scope-20261216@3b7875f37b0ba39e610d76a698ac1fed37d7358f`, receipt blob `f46efc319e181f20aa87ad7ae7cf1a1ac135c814`.
- Actual M03 `Store.status/_snapshot` and `Supervisor.admit_next` outputs do not expose `m03_scope`.
- The M04 candidate checks only that the caller-supplied tuple's project element matches `DocumentGrant.project`; it does not authenticate the tuple's origin. A matching synthetic tuple can therefore pass without trusted M03 provenance.
- The mismatch refusal in this witness proves only the candidate's equality check against the supplied tuple. It is **not** proof of trusted project authority or request-origin binding.

Therefore the positive composition result remains conditional on a synthetic adapter. Do not derive trusted scope from the grant, model output or mobile caller.

## Harness correction history

The prior R07 tool history records initial RED attempts caused by test-harness construction, not a product-code defect:

- Early runs returned `DOCUMENT_READ_REFUSED` while the binder callback was wired through an incorrect adapter.
- The direct two-argument interface was restored.
- Fixture inspection found literal escaped `\\n` bytes rather than LF bytes; the fixture was corrected.
- The final script was explicitly checked for direct interface, LF fixture bytes and expected transport-construction count before the 02:59:01 CET PASS.

Intermediate diagnostic-command errors are not product-test failures. The final script and primary terminal are preserved.

## Limits

- M03 status is a synthetic tuple in this witness; actual `read_status` and trusted request-origin provenance were not executed here.
- M04 controller is an unmerged owner candidate. Its actual `GhReadOnlyGet` was replaced by a synthetic GET/JSON double; no network or credential was used.
- Exact relevant Hermes modules were imported, but not the full Hermes package. `hermes_constants` and `tools.context` are shims.
- Exact M06 modules were imported; the controller-current callback remains synthetic.
- M05 parser, UI, HTTP route, DOM, WebKit/Safari, iPhone, model, Oracle, Quant, real project, installation, deployment and production runtime were not exercised.
- No independent reviewer is claimed. This is not a full-package, live-route, production, activation or E2E qualification.
- The separate Hermes `dynamic_schema_overrides` finding remains with M02 and is not resolved by this witness.

## Decision and next gate

`PASS_SCOPE_EXACT_M04_HERMES_M06_MODULES` only. No product correction was justified by this composition test.

Keep `BLOCK_M03_SCOPE_INTERFACE_NOT_EXPORTED`, `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED`, `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, C2 STOP and all existing permissions unchanged. M03 must publish a typed, freshness/STOP-bound trusted scope object or agree an explicit adapter contract with M04. M04 must reconcile its candidate against current main and run maintained full-package tests in an admitted synthetic DEV environment. M06 can then consume the new exact receipt without replaying this witness.

R07 does not modify owner code, rebase or merge the M04 candidate, promote a runtime, or update `ETAT.md`.
