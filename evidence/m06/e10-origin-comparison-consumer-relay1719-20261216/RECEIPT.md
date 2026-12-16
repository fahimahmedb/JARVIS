# M06 — E10 reliability comparison, consumer interpretation

PASS_SCOPE_M06_FIXED_COHORT_RELIABILITY_RANK_REVERSAL_6_OF_6 / NO_CHANGE_REQUIRED_TO_CURRENT_BRIER_HELPER / PARK_METRIC_ADOPTION_AND_F29_PROMOTION.

Base main c40178fcf47db9aa1344ee78046975927d12654a, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Mandate 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc. Repo private pull/push reported true, not runtime authority. Previous M06 cross-row verdict receipt 7595cd35a1443d6a6aebf136170b793d024079e9 / c55efb8e8572b2685005d73ce169a0de1da15134 reused, not rerun. R08 reliability branch searched before own branch creation; physical old chat state UNKNOWN. Own evidence-only branch, no shared runtime.

Inputs directly read: M02 E10 commit 154c87e19cb0a008ca3c0c6f7a2ba71345f06d0a / receipt b738c73eba9cec164295ad25d75350e38d63ed58 and R08 152e522850d67d7f955cfeb43270d1d8a862a72a / receipt 5f54f7bf3d5e1c160e5f31b2ceb94db6952672f4. Producer tests not replayed or independently attested. Plan frozen and read back at efe21ad0d778d8f06b40cf4726ea6f1d15da0bb9 / f22089820790a7b6d42f83bed5ced1938a96be8c before computation.

Executed synchronous local ECMAScript V8 scratch calculation, no OS, network or model in computation. Direct integer arithmetic on 4 stipulated rows, common denominator 64. Actual output:
```json
{
  "fixture": [
    [
      "A",
      0,
      2,
      1
    ],
    [
      "A",
      0,
      2,
      1
    ],
    [
      "B",
      1,
      2,
      3
    ],
    [
      "B",
      1,
      2,
      3
    ]
  ],
  "score_units": "quarters",
  "x": {
    "den": 64,
    "brier": 16,
    "marginal": 0,
    "stratified": 16
  },
  "y": {
    "den": 64,
    "brier": 4,
    "marginal": 4,
    "stratified": 4
  },
  "checks": {
    "x_exact": true,
    "y_exact": true,
    "rank_reversal": true,
    "origin_rename": true,
    "row_reverse": true,
    "equal_configuration_tie": true
  },
  "pass": 6,
  "total": 6
}
```
Normal return, 6/6 assertions true. Code was authored inline in chat and not pinned as an executed Git witness; no external clock, independent reviewer or custody claimed. Result is a deterministic check, not a population sample, and not a replication of the producers.

Distinct conclusion for comparisons: X marginal empirical REL=0, conditional-on-origin REL=1/4; Y both=1/16. On identical origins/labels/rows, minimizing marginal REL favors X, minimizing stratified REL favors Y. Lower Brier favors Y (1/16 vs 1/4). Both REL estimands answer different questions; do not silently substitute one for the other or claim either is universally preferable. Grouping and target must follow the actual predeclared question. In particular do not promote a learned method using a pooled reliability ranking as evidence of improvement within origins. This changes neither existing Brier helper nor frozen gates. No real calibration, causal or expertise gain proved. M02/OWNER retains metric adoption. I7/F29 promotion remains PARK/UNKNOWN.

E11: read M02 4fc8e1b424ff037e3ce1d1c82f893494d2e71a7b / b1a481a8825a14c0fce1c2b7b14b61f4505b4795 and R08 163dae690edf8656895a6b99b07be434537f6f17 / 1dcb13770a395e63cb29a18e584eb22ad6129fa0. Partial-stage descriptive bounds may aid diagnosis; no reason to adopt them as F29 transfer evidence. Keep retrieval, actual presentation, correctness, exact justification, loaded skill version and transfer outcome separate. Missing observations not equivalent to failure, and a known prefix discrepancy is not causation or full strict completion. No further experiment on this parked mechanism without admitted consumer need. No E11 tests replayed.

Next: consume actual M03/M04 admitted callsite and authenticated objective/request binding for F29; only then test native transfer under existing criteria if permitted. No repeat F24 synthetic terminal or new metric audit absent material change. C2 STOP/NON_EXECUTED; N4/N5 BLOCK; F24 production/restore PARK; R8 NON_EXECUTED. No main/ETAT, source, permission, Oracle, Quant, runtime, project, secret, service, PR, merge, model, cost or activation changed.