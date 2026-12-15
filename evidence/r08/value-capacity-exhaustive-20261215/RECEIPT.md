# R08 - Astra III value.best_value exhaustive verification

Date: 2026-12-15
Verdict: PASS_SCOPE_R08_VALUE_CAPACITY_EXHAUSTIVE_DEV_ONLY
Decision: NO_CHANGE_REQUIRED for the tested contract.

## Scope
Verify that the capacity fast path in astra3.value.best_value and its general fallback through astra2.strategy.portfolio both return the exact optimum for independent, additive tasks with strictly positive integer durations and values. No source change proposed.

## Pinned source identities
Astra III snapshot: 44661d5efa3892cd41492a4eeab87c9da9242ea4.
- value.py: 1b9c8b599835dfe563eba5810941e3ddf225664b
- test_value.py: 76c394114f83bece3a0dc19ac0012e013e881aca
- learning.py CONTRACT: 01d6f0934e1c2d515c58b54c8775603e1eee2336
- strategy.py: 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e
- feedback.py: 82e64aafaf7aa9032e69e126cecb8c3743c8e442
Executed fragments: feedback.seal blob 71f52464c6f3febc1f6d3543808a1b8f90c46b37; require/natural/label/portfolio blob 360dd3120cb9097bde8bcd882feac0d4b0a8a190.

## Independent oracle and executed test
The oracle enumerates every item subset, rejects subsets whose total duration exceeds budget, and maximizes total value. It calls neither best_value nor portfolio nor the capacity DP.

Each instance runs both production paths: capacity with cell_limit=limit+1 and general fallback with cell_limit=limit. Returned plans are checked for uniqueness, budget feasibility, and exact value.

CPython 3.13.5; command: python3 -I -B -S witness.py.
- Existing test_value.py: 4/4 PASS.
- Exhaustive n=1..3, each (duration,value) in {1,2,3,4}^2, budgets 0..8: 39,312 instances.
- Additional deterministic 1,000 instances, 4..8 items, durations 1..20, values 1..30, budgets 0..50.
- Total 40,312 instances, two paths each, 80,624 comparisons, zero mismatches.
- STOP, UNKNOWN, strict cell_limit type, dependent-task rejection and execution_authorized=False preserved.

## Decision and limits
NO_CHANGE_REQUIRED: no counterexample in the tested domain. This does not cover dependencies, joint bonuses, deadlines, reserves, already completed commitments or scheduling effects outside best_value's contract.

DEV-only. No model, network, host, Oracle, Quant, real project, product source, main, ETAT, permission, cost or activation changed. No intelligence or production gain claimed.


## Reconciliation with pre-existing R08 evidence (15 Dec 2026)

The branch `support/r08-learning-value-parity-20261215` already exercises the same `astra3.value.best_value` capacity and general-fallback paths against an independent brute-force oracle, with 95,940 exhaustive instances. This 40,312-instance run is therefore **supplemental evidence, not a new independent workstream**. It adds a second bounded check but does not change the decision, justify a source patch, or warrant further value-solver work. Keep both receipts for provenance; the earlier learning-value-parity receipt remains the broader qualification.
