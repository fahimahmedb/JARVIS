# R08 — B/E first-body common plan × M02 initial-budget guard

## Final verdict after canonical reconciliation

PASS_SCOPE_R08_BE_INITIAL_BUDGET_COMMON_PLAN_DEV_ONLY / NO_NEW_FINDING_AFTER_PRIOR_M02_CONSUMPTION / NO_CHANGE_REQUIRED / PARK_REDUNDANT_R08_ADDENDUM.

## Identity and provenance

- Evidence-only branch: support/r08-be-initial-budget-common-plan-20261216.
- Exact base at branch creation: main f3f8aaa1a18ccf3ba9223aee825e87132dafcdc5.
- Pre-registration (PLAN_BODY.json, PRE_REGISTERED.md, SOURCE_PINS.json) was committed before the test run; pre-registration commit 9a83ecbbc473466935722f2195b5ca245f006123.
- M02 PR23 source head: eea7ccae5f40f27f987d1b78acdf63cc254db49f, open/draft/unmerged. The helper is an existing DEV candidate, not an active caller or authorization.
- Reused R08 first-body and first-verdict-origin receipts by exact branch/commit/blob pins in SOURCE_PINS.json; neither was replayed.

## Exact test executed

Command: python3 -I -B witness.py
Environment: CPython 3.13.5, Linux x86_64.
Result: exit 0; 11 tests run, 11 passed, 0 failed, 0.001 s. terminal.log is the complete output. The witness executes the exact source fragments identified by GitHub blob and line range in SOURCE_PINS.json: M02 MAX_REQUEST, _hash, _pin, check_initial_budget, and the M02 JSON duplicate/nonfinite parsers.

Both nominal B/E arms matched the independently pre-registered raw body SHA-256 77be326efca5a37b20a16d34023fa81774e66af961dbb515b4e0a812ca0754d4 and canonical JSON SHA-256 dabbab3e43d10de5d016fc99ef9dadb9fb61b4cbeef40f7fe8b8b01258c1fc82. The helper returned INITIAL_BUDGET_MATCH. Every helper result was asserted to have execution_authorized=False.

The negative cases behaved as pre-registered: raw serialization drift, semantic drift, unadmitted max_completion_tokens, forbidden n_cmpl, wrong and boolean budgets, duplicate JSON key, malformed alias declarations, and missing max_tokens all failed closed with the specified status.

## Counterexample and scope

When the body is changed by adding temperature=0.2, the original independently pre-registered pin yields INITIAL_REQUEST_PIN_DRIFT and the pair-level plan rejects it. If a caller incorrectly derives expected_body_sha256 from that same observed mutated body, the M02 helper returns INITIAL_BUDGET_MATCH. The independent pair plan still rejects the arm.

This is not a defect in the helper: its docstring explicitly requires the raw pin to come independently from the admitted plan and says it does not replace the first-body/profile/context-count/attempt/authority/STOP checks. No actual caller misuse was observed. The counterexample restates the documented independent-pin obligation; it is not a new product finding.

## Prior M02 reconciliation — decisive for disposition

- M02 issue comment [#7721668414](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7721668414) already executed the exact check_initial_budget source path in 32 controls (8 payloads × 4 paths), including numeric and non-finite refusal, and concluded NO_CHANGE_REQUIRED.
- M02 issue comment [#7722322262](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7722322262) already states that check_initial_budget validates the initial pin/size, that the future B/E caller must retain the independent plan pin before each actual send, and explicitly concludes no new test product or gate.
- Therefore the fact that the separate 14-method PR23 test file does not call check_initial_budget is not a remaining test gap that justifies another M02 suite. The 11/11 witness is retained as optional corroboration only; it does not change the prior M02 decision.

## Decision and limits

- NO_CHANGE_REQUIRED to M02 source, PR23, or test suite. No request for an additional gate or test product.
- PARK this redundant R08 addendum. No PR, merge, rebase, or ETAT update. The branch is retained as a trace of the executed witness; do not promote it.
- The actual B/E contrast remains NON_EXECUTED; native/real quality, critical errors, full cost, human time, transport, context count, atomic consumption, F29 gain, N4/N5 and production remain UNKNOWN/BLOCK as applicable. C2 remains STOP/NON_EXECUTED.
- No HTTPX send, network, model, runtime, Oracle, Quant, project, credential, service, permission, STOP, cost, source product, or shared state changed. No full M02 test suite was rerun.

## Reproduction

From this directory, run: python3 -I -B witness.py
Verify all committed files with: sha256sum -c SHA256SUMS
