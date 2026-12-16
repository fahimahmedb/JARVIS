# R08 - F01/C11 linked synthetic composition receipt

Verdict: PASS_SCOPE_F01_C11_LINKED_SYNTHETIC_COMPOSITION / CANDIDATE_DEV_ONLY / PARK_ADOPTION_PENDING_DISTINCT_REVIEW_AND_CONSUMER_INTEGRATION.

## Scope and exact base

- Evidence-only support branch based on current main 145d75fae0bf186dba8513878f3a77cf1e903da2.
- Prior M06 static review: d760ede76d88ecf8b76f130f77cc14b7bc997fe6; receipt blob e305648b2d0e4b053d3bf2cbc7d24c13f45d9c18.
- Astra II source snapshot: 44661d5efa3892cd41492a4eeab87c9da9242ea4.
- science.py is an exact copy of source blob 71a281f1179d338ce9fe873266b0b865b94824fa.
- strategy.pyfrag is an exact extraction of helper blob 5b8fd8454c705130a9d716ef2e475f1df8c935d5; SHA-256 f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784.
- PRE_REGISTERED.md is byte-identical to frozen blob dfab745da99159ed5b634f74dacd4026544cdfc3; SHA-256 96c684648811f3ea5f5e9f56de8aac752efe3f19e7625d7ccd650590e3705bd9.
- Witness blob: f24cbe8430c302f4a7745abcb348891ea0b27710.
- Terminal blob: ab36a675d60ea8d87ac0cf0163d491093d6b0744.

## Minimal linked proof

Command: python3 -I -S -B witness.py
Runtime: CPython 3.13.5.
Result: 8 tests, 0 failures, 0 errors, exit 0.

The witness demonstrates the linked dataflow:
1. discriminate selects the sole design queue_cut.
2. The selected design determines the intervention and readout.
3. predict derives each rival's predictions from that exact intervention.
4. A separate deterministic synthetic truth function supplies the observed readout.
5. The derived predictions and outcomes are passed to falsifiers.
6. The consumer-level protocol decision is explicit: failed placebo vetoes all candidates; missing required evidence returns UNKNOWN/no winner; a compatible but non-discriminating selection returns no winner.

Executed coverage:
- Mediator-truth and common-cause-truth linked paths.
- predict parity against the independent synthetic truth for baseline, primary intervention and placebo.
- Missing primary observation -> UNKNOWN/no winner.
- Failed placebo -> NO_WINNER_PLACEBO_VETO, even when the primary readout otherwise favours one rival.
- Incompatible baseline -> MODEL_MISS before falsifier composition.
- Zero budget -> no design and no execution authority.
- Counterexample injection of a placebo-only selected design -> predictions follow that returned design, both rivals remain, winner=None.

## Interpretation and boundaries

- The M06-identified composition gap is closed for this bounded synthetic witness only; the prior hard-coded prediction dictionary is no longer used.
- The placebo veto is implemented at the consumer/protocol layer in this witness; Astra's falsifiers primitive is unchanged and still returns per-hypothesis contradiction/unknown records.
- Preregistered criteria and thresholds are unchanged. No source correction, production integration, new architecture, new queue, new memory or second evaluator is introduced.
- execution_authorized=False remains enforced; no intervention is actually executed. Outcomes are synthetic only.
- The truth oracle and witness have the same author. This is not an independent review or formal approval.
- No real-world causality, model quality, novelty, F29 gain, expertise transfer, N4/N5, native integration or adoption is established.

No model, runtime, network, Oracle, Quant, real project, C2, hidden corpus or holdout was accessed or executed. No main/ETAT, source product, consumer branch, permission, STOP, cost, deployment or activation state was changed.

## Decision and next consumer

PASS_SCOPE_F01_C11_LINKED_SYNTHETIC_COMPOSITION / PARK_ADOPTION_PENDING_DISTINCT_REVIEW_AND_CONSUMER_INTEGRATION.

Next useful action: M06 may independently re-consume this exact support receipt; M03 remains the consumer owner for any later strategic integration. R08 does not self-approve or promote the candidate.
