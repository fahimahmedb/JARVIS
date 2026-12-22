# Compact receipt and terminal semantics

Reuse the existing evidence surface. Distinguish:
- start (command/dispatch admitted), execution (real terminal), completion (criterion), integration (exact version accepted), usage (consumer evidence).
- goal_status: ACTIVE, PROVEN, STOP, LIMIT, NO_AUTHORIZED_NEXT.
- lot_status: ACTIVE, PASSED, FAILED, BLOCKED.
- proof and consumer_proof may be UNKNOWN only outside a PROVEN mandate. A completed local lot may leave the durable goal ACTIVE.
- a repeated_failure with unchanged evidence must choose a new hypothesis or pivot to a different authorized axis, not RETRY.
- STOP or LIMIT forbids automatic replay. Any uncertain external effect must first be reconciled.
- NO_AUTHORIZED_NEXT needs a specific unblocking fact and named verifier, not a vague blocker.

Minimal JSON for the optional checker: goal, criterion, owner, consumer, base_sha, version, proof, risk, next_act, goal_status, lot_status, outcome_scope, model, effort, closure_reason. For PROVEN also mandate_proof and consumer_proof. For NO_AUTHORIZED_NEXT also unblock_fact and verifier. For repeated_failure add failure_action and, when NEW_HYPOTHESIS, hypothesis and discriminating_test. For uncertain_effect add reconciliation.

The checker checks consistency, not technical truth, source authenticity, authorization or independence.
