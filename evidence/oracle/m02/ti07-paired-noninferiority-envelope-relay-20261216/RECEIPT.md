# M02 — TI07 paired binary noninferiority envelope
16 December 2026. PASS_SCOPE_M02_FINITE_NI_ENVELOPE_ARITHMETIC / FINDING_SUPERIORITY_NONREJECTION_IS_NOT_NONINFERIORITY / PARK_PROSPECTIVE_TEST_SELECTION / UNKNOWN_REAL_MARGIN_AND_PAIRED_DESIGN.

## Identity and reuse
Main ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03, strategy c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0, pull/push reported. Prior M02 4f67bd54188c28d1b372e6fa1055412ca2aa0525 and R08 1261991e19791004cca2c96f2e3792fad53f8a26 are distinct superiority-power and precision diagnostics, reused without replay. Search noninferiority empty before unique evidence branch creation; former physical thread UNKNOWN; no shared effects.

## Primary executed evidence
PLAN.md 426bd1dbc09d15e042b6783f8c77efadef26e361, blob 07f73619fa2469f45cdb2dbf01b47250f670a165, published before source and calculation. witness.js 69ec592519e57300dab50ce750dc6160dab39458 blob 684ed8652f3679df26a5ce0de4da9909a468dcd1, exact source retrieved at commit, executed using new Function(source + "\nreturn witness();") in isolated V8 chat calculation, no OS process or product. RESULT.json 952ee8ee16ec9ac3218941ad89db915db078e73b, blob be71742fc2c6ac699f3f2ba3236f0fc7bce81021, exact readback. 16/16 assertion groups, 27/27 small ordered-path oracles (full distributions equal), 72 null-grid laws / 8712 exact tail inequalities, 8 invalid-domain cases rejected. Every convolution and distribution normalized with BigInt. No independent clock or reviewer; same-author different algorithm oracle.

## Mathematical result and limits
For IID X in {-1,0,+1}, H0 E[X]<=-d with d=1/4 (illustrative). At fixed q>=d, shifting losses to wins to reach E[X]=-d stochastically increases S. Boundary distribution is the convex mixture of A=(L,T,W)=(2,6,0)/8 and B=(5,0,3)/8. Condition on count K of B-component draws; for tail S>=s, exact numerator c_k/8^n via convolution. Weighted mean of conditional tails is <= maximum c_k/8^n for ANY mixture lambda, so max tail <=1/20 certifies rejection for this illustrative null, without selecting q. Grid checks confirm implementation; analytical argument covers continuous lambda under IID. This envelope can be conservative, is not exact supremum over q, not an optimal test or interval, and does not apply to non-IID, clustered, selected or incomplete pairs without separate justification.
|n|min S certified|upper tail floor6|predecessor upper tail floor6|all ties reject?|power if W=L=1/2|
|--:|--:|--:|--:|--|--:|
|16|4|.037439|.053845|no|.227249|
|32|3|.031795|.052022|no|.298307|
|64|-2|.048115|.057976|yes|.646009|
|128|-13|.048828|.061425|yes|.874780|
Largest rejection mass on specified null grid .048115 (n64, weights [40,0,24]/64). Not a global maximizer claim. All-loss outcome never rejected; all ties can pass an admitted positive margin with enough observations even though sign-superiority cannot reject with no discordants. Failure to show superiority is not proof of NI. NI would not establish improvement, equivalence, or a level across domains; critical veto remains independent. Exact fractions are in terminal; decimal values floored solely for display.

## Decision
Keep existing TI07 strategy and frozen plans. This is a candidate reference arithmetic for prospectively comparing test designs IF an actual admitted quality endpoint, positive NI margin, fixed n, IID matched parent law and valid oracle are established. Do not select test/margin based on observed result. No alpha/margin/threshold/sample size chosen for JARVIS; no adoption, no inference on C, no real results or calibration. Do not interpret 8712 nested checks as independent missions. No product helper or second engine. Otherwise PARK without further grid extension. C2 STOP/NON_EXECUTED; C1 BLOCK; N4/N5 BLOCK. No refused/masked work, model, corpus, Oracle, Quant, runtime, real project, permission, service, cost, main, ETAT, PR, merge or activation touched.
