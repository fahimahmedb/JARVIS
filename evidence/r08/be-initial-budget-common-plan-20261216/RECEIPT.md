# R08 — B/E first-body common plan × M02 initial-budget guard

## Verdict

PASS_SCOPE_R08_BE_INITIAL_BUDGET_COMMON_PLAN_DEV_ONLY / FINDING_CALLER_PIN_MUST_BE_INDEPENDENT / NO_CHANGE_REQUIRED_M02_SOURCE / PARK_ADOPTION_AND_INTEGRATION.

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

## Material counterexample and interpretation

When the body is changed by adding temperature=0.2, the original independently pre-registered pin yields INITIAL_REQUEST_PIN_DRIFT and the pair-level plan rejects it. If a caller incorrectly derives expected_body_sha256 from that same observed mutated body, the M02 helper returns INITIAL_BUDGET_MATCH. The independent pair plan still rejects the arm.

This is not a defect in the helper: its docstring explicitly requires the raw pin to come independently from the admitted plan and says it does not replace the first-body/profile/context-count/attempt/authority/STOP checks. It is a concrete caller-contract warning. The common B/E plan must be pinned before observation; never autopin each arm from its observed request.

## Decision and limits

- NO_CHANGE_REQUIRED to M02 source: no helper patch is justified by this result.
- R08 evidence-only coverage closes one narrow test gap in the current 14-method PR23 test file: check_initial_budget was not called there.
- M02 should decide whether to add this exact source-slice regression to its own suite and ensure the actual first-send caller supplies the independent pre-registered pin. M06 may review the evidence independently.
- PARK source integration, adoption, and any B/E execution until the relevant M02 admission and independent review. C2 remains STOP/NON_EXECUTED. Native/real B/E quality, critical errors, full cost, human time, transport, context count, atomic consumption, F29 gain, N4/N5 and production remain UNKNOWN/BLOCK as applicable.
- No HTTPX send, network, model, runtime, Oracle, Quant, project, credential, service, permission, STOP, cost, source product, PR, merge, or ETAT change. No full M02 test suite was rerun.

## Reproduction

From this directory, run: python3 -I -B witness.py
Verify all committed files with: sha256sum -c SHA256SUMS
