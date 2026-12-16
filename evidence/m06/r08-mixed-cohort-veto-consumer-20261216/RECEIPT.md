# M06 — R08 mixed-cohort consumer boundary review (2026-12-16)

Verdict: PASS_SCOPE_M06_R08_THREE_CASES_AND_SOURCE_PINS / FINDING_TRANSFER_DOES_NOT_ENFORCE_HOLDOUT_FAMILY_UNIQUENESS / FINDING_LOSS_VETO_RETURNS_CONDITIONAL_P / BLOCK_FAMILY_LEVEL_INDEPENDENCE_CLAIM / PARK_ADOPTION_PENDING_CONSUMER_CONTRACT_AND_DISTINCT_REVIEW.

## Scope and anti-overlap

Read-only M06 consumer review of the R08 mixed-cohort DEV receipt. The producer's three-case witness was consumed, not replayed. No hidden or real holdout, model, source integration, product mutation, or shared effect. This is separate from the M06 R08 V4 historical-source review and the already published E03/D04 and F01/C11 v2 reviews.

## Canon and exact objects

- JARVIS main at review: 476ba5507cc4115140952d303978158e52d6ea5a; ETAT blob: 3e1564faaba11e470646f77e0705272fefda7d36.
- R08 support branch: support/r08-mixed-cohort-veto-20261216, HEAD 298a9658ccbe6b3f888354027f40c641e24c4ded; parent base main 750e573d2d42a0fa229253eb722f3e03333820ee.
- Compared with current main, this evidence-only branch is 1 commit ahead / 103 behind, merge-base 750e573d2d42a0fa229253eb722f3e03333820ee. Its six added files are all under evidence/r08/mixed-cohort-veto-20261216; no source, test, main, ETAT, PR, permission, or runtime path changed.
- Astra source snapshot: 44661d5efa3892cd41492a4eeab87c9da9242ea4.
- R08 receipt blob f936162493ffacc20fb0d4e39493b4c7941d308e; witness blob e77f159dc213a842977dbac1234c07951ec3a6d1; terminal blob 48dd236c070afde5a2df51ad1859df52d5a3041a.
- Pinned fragments: learning.pyfrag b309c414a7574c3353586c3f979a07d4dd4b4063; evidence.pyfrag 2017400e576fdba875828985c008c2f082e07ab8; strategy.pyfrag b87b73c18389157c0b8dd3d2f1ace903921c953e.
- Full source blobs: learning.py 01d6f0934e1c2d515c58b54c8775603e1eee2336; evidence.py 137383196ff4c4dc61f27bf937859edf06decdf5; strategy.py 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e.

## M06 checks actually performed

- Re-fetched the receipt, witness, terminal, three fragments, and three full source files. Recomputed Git blob SHA-1 for all nine objects; all matched the exact GitHub blob IDs above.
- Compared the selected function blocks against the full pinned source: learning digest/evidence_key/learn/tail/validate; evidence validate_episode/derive/transfer; strategy require/natural/label/impact/frontier. Every compared block matched. CONTRACT and VOCAB constants also matched.
- Reconciled the producer terminal's three cases:
  1. n=60, avoided=58, applied=2, no loss: conditional p 0.051046868683603405, NOT_ESTABLISHED. Using total n=60 instead gives 0.04606979898695208 and would be falsely favorable.
  2. n=60, avoided=59, applied=1, one loss: conditional p 0.048494525249423236, but status VETO.
  3. n=60, avoided=59, applied=1, one win and no loss: the same conditional p, status BELOW_5PCT_ON_ASSUMPTIONS; promotion remains false.
- The exact source confirms p is computed over len(avoided), while the output separately retains n and avoided. The loss case still carries a numeric conditional_p because eligibility excludes critical rows but not losses; the final status is nevertheless VETO when losses exist. Consumer contract: status/VETO must be presented and acted on before any p-value; a favorable p-value never overrides VETO or authorizes promotion.
- The three producer cases use unique family labels and unique origins. The producer terminal reports 3/3 tests, CPython 3.13.5, exit 0. M06 did not replay them.

## Challenge and limits

- Static source finding: transfer initializes used from discovery parents, checks each holdout origin against used and each holdout family against discovery families, then adds only the origin to used. It does not maintain a set of families already encountered in the holdout. Therefore duplicate family labels within holdout are not rejected by this function. The three-case witness uses a distinct family per row and does not exercise this path.
- Consequence: the function does not itself enforce unique holdout families or prove family-level independence. A consumer must either enforce/justify independent origins under the frozen protocol or aggregate/cluster at the relevant family unit before interpreting the conditional p-value. Do not infer this guarantee from the independent=True input flag.
- A manual M06 scratch attempt to execute a duplicate-family counterexample from copied fragments stopped at the fragment SHA-1 assertion before source execution; no test result is counted. The finding above is static and directly supported by the exact source block. No independent runtime counterexample is claimed.
- The critical-row VETO path is present in source and suppresses p through the eligibility check, but none of the three producer cases sets critical=True; execution coverage for that branch remains UNKNOWN.
- No full Astra package, native runtime, model, external evaluator, real/hidden holdout, project, Oracle, Quant, credential, permission, cost, service, STOP, activation, or adoption was touched. The independent/frozen booleans in the fixture are inputs, not evidence of actual custody or independence.

## Decision and next action

Accept the three synthetic cases only within their pinned scope. Keep BLOCK on any family-level independence claim until the source/consumer contract explicitly enforces or proves the unit of independence. Keep consumer integration and adoption PARK pending the responsible R08/M02 review, status-first VETO handling, and a distinct test for the critical VETO branch. No source change, threshold change, merge, or promotion is made. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. Do not rerun the three existing cases absent a material source or consumer change.
