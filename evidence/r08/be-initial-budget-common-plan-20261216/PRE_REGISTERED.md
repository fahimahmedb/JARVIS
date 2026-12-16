# R08 — B/E first-body plan × M02 initial-budget guard (DEV-only)

Status: frozen before execution. This is a narrow pre-send consistency experiment for the already planned B/E contrast, not a new model campaign.

## Objective and scope

Compose the existing R08 common-first-body contract with the existing M02 check_initial_budget helper. The pinned PR23 test module has 14 methods and no call to check_initial_budget. Test only that uncovered helper against one independently pre-registered B/E first-body plan.

Synthetic bytes and exact source fragments only. No model, provider, HTTPX send, network, token, runtime, Oracle, Quant, project, credential, service, permission, or shared state. Reuse the published R08 first-body and first-verdict receipts without replay. No changes to M02, Astra, M01, PR23, MANDAT, AGENTS, ETAT, criteria, STOP, or consumer branches.

## Frozen plan

The exact same no-tool request body is pre-registered for arms B and E. Raw bytes are stored in PLAN_BODY.json without a trailing newline.

{"model":"jarvis-qwen35-4b","stream":false,"tools":[],"tool_choice":"none","max_tokens":128,"n_predict":128,"messages":[{"role":"user","content":"fixture: X Y Z"}]}

- Raw SHA-256: 77be326efca5a37b20a16d34023fa81774e66af961dbb515b4e0a812ca0754d4
- Canonical JSON SHA-256 (sorted keys, compact separators, UTF-8): dabbab3e43d10de5d016fc99ef9dadb9fb61b4cbeef40f7fe8b8b01258c1fc82
- Output budget: exact integer 128.
- Allowed aliases: exact tuple ("n_predict",).
- Arm identity is external to the request body. Both arms must match the same independently frozen raw and canonical pins.

## Frozen acceptance criteria

1. Both nominal arms match the exact pre-registered raw bytes and canonical JSON; check_initial_budget returns INITIAL_BUDGET_MATCH and execution_authorized is False.
2. Key-order-only reserialization preserves canonical JSON but fails the exact raw-body pin for this same-serializer profile.
3. Any semantic first-body change fails the common plan pin. An expected pin derived from the observed mutated body is an invalid caller behavior; demonstrate that autopinning can make the helper pass while the independent common plan rejects the arm.
4. Unadmitted aliases, n_cmpl, wrong budgets, booleans masquerading as integers, duplicate JSON keys, malformed alias declarations, and invalid budget types fail with the frozen statuses below.
5. Every helper result has execution_authorized=False.

Frozen case matrix:
- B nominal and E nominal: INITIAL_BUDGET_MATCH.
- Key-order-only reserialization with original raw pin: INITIAL_REQUEST_PIN_DRIFT; common plan rejects.
- Added temperature with original raw pin: INITIAL_REQUEST_PIN_DRIFT; common plan rejects.
- Same changed body with caller-derived (autopinned) raw hash: helper INITIAL_BUDGET_MATCH, pair plan rejects.
- max_completion_tokens present but not admitted; or n_cmpl present: INITIAL_ALIAS_UNADMITTED.
- n_predict=4096, n_predict=true, or max_tokens=true with that body’s own raw pin: INITIAL_BUDGET_DRIFT.
- Duplicate max_tokens JSON key: INVALID_INITIAL_REQUEST.
- Alias list instead of tuple, duplicate alias tuple, or boolean output budget: UNBOUND_INITIAL_BUDGET.

## Sources and limits

M02 PR23 head eea7ccae5f40f27f987d1b78acdf63cc254db49f, open/draft/unmerged. Source m02_feedback_exchange.py blob e8ff5b605246fb20f3620d279cfc2e949459a6d1, lines 19, 24–29, 223–259. Parser helpers from m02_native_response.py blob 8564f7df04477ea42a623f1316e2ffe04da4de4f, lines 8, 11–28. Existing test_m02_feedback_exchange.py blob 7311131822860b0bf3b26586fde33c39ef1450be, 14 methods and no check_initial_budget call.

Reused R08 first-body receipt: branch support/r08-be-first-body-20261215, HEAD 20177f9c09f7db6edd3995271c06b63137a65850, receipt blob f626868cc3cf067da189a18f637e69e35b3ac2ab. Reused R08 first-verdict-origin receipt: branch support/r08-first-verdict-origin-20261215, HEAD 4ae0676deee9693d415f61603bc7fadd6981aaeb, receipt blob 249e2cec5fb4b405b09230272ea98aac3a0b2c5d. Neither receipt is replayed.

This test does not measure B/E quality, critical-error rate, end-to-end cost, human time, actual context count, transport, native authority, atomic consumption, or F29 gain. It does not replace the first-body/profile, context-count, attempt, authority, or STOP checks. Any pass is limited to this helper and this synthetic plan. A caller-derived pin is a contract violation, not a defect in the helper. Native/real B/E remains UNKNOWN; source integration/adoption and independent review remain PARK. C2 remains STOP/NON_EXECUTED.
