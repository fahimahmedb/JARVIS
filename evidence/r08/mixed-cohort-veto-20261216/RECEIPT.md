# R08 — mixed-cohort conditional denominator and VETO regression (DEV-only)

2026-12-16. PASS_SCOPE_MIXED_COHORT_CONSUMER_BOUNDARY / NO_CHANGE_REQUIRED_IN_VALIDATE / PARK_ADOPTION.
Distinct from E03/D04 fixed-holdout peeking #7754027346; no replay of that experiment, no real or hidden holdout. M06 #7754309158 identified the static boundary; this lot provides executable synthetic consumer regressions. Old chat status UNKNOWN, no existing branch overwritten. Main base 750e573d2d42a0fa229253eb722f3e03333820ee.

## Inputs and proof
Snapshot 44661d5efa3892cd41492a4eeab87c9da9242ea4; source learning.py blob 01d6f0934e1c2d515c58b54c8775603e1eee2336, evidence.py blob 137383196ff4c4dc61f27bf937859edf06decdf5. Full text Git blob hashes recomputed in connector isolate; selected exact fragments independently pinned at b309c414a7574c3353586c3f979a07d4dd4b4063 and 2017400e576fdba875828985c008c2f082e07ab8. Strategy helper fragment b87b73c18389157c0b8dd3d2f1ace903921c953e reused from decoded SHA-256 verified R08 V3 witness, source strategy.py full blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e. Initial local copy of learning fragment had one extra trailing newline: hash check failed before execution, corrected by matching exact fragment hash. No test result from initial copy. No full package import; exact function fragments with standard-library dependency injection. No hidden data, model or external evaluator.

## Executed
CPython 3.13.5, isolated chat scratch, command python -I -B -S witness.py > terminal.log 2>&1, outer exit 0. Criteria in witness fixed before execution: 60 synthetic parent rows per case, 0 unsafe skips, fixed 5% threshold, three separate cohorts, unique invented families, single inspection per cohort. Conditional p checked with exact Fraction(19,20)**avoided independent of tail implementation. Synthetic flags independent/frozen are inputs, not evidence of real independence or custody.

1. 58 avoided, 2 applied, zero loss: p=.051046868683603405, NOT_ESTABLISHED. Wrong denominator total=60 gives .04606979898695208, incorrectly favorable.
2. 59 avoided, 1 applied and lost, no critical: p=.048494525249423236, VETO. Numeric p alone incorrectly favorable.
3. 59 avoided, 1 applied and won, zero loss: identical p but BELOW_5PCT_ON_ASSUMPTIONS. No promotion.
All 3/3 passed, promotion false. No threshold or source changes. This fixture does not establish valid statistical inference across dependent families, efficacy, safety or qualification.

## Artifact identities
- witness.py e77f159dc213a842977dbac1234c07951ec3a6d1 SHA256 9b092e3e150f9ffd283dfc708ca6ce731ea88ced78ad02e5690f50906910ec86
- terminal.log 48dd236c070afde5a2df51ad1859df52d5a3041a SHA256 2bf2583a507256a34b137609cd053244f4c0cb41ce0dd74e10f9cedb8f0e88af
- learning.pyfrag b309c414a7574c3353586c3f979a07d4dd4b4063 SHA256 064f50dbda423f1339d6934340c804fe5b947f4b7f8b0ecd89b718b12b0942b9
- evidence.pyfrag 2017400e576fdba875828985c008c2f082e07ab8 SHA256 fec43a51d37a4ee4c21213ef86cb0d8d59e3d8e8274940e8cb14ef4f91be1706
- strategy.pyfrag b87b73c18389157c0b8dd3d2f1ace903921c953e SHA256 357520dfd969ce200ca67f752bb345a96b56e7dccb0de034ce54523ce6502cc6

## Decision and handoff
M06 and M02 consumer must preserve n and avoided separately, show VETO before any p-value, never infer promotion from favorable p. Reuse 3 cases in admissible future consumer work; no source fix justified by this finding. Distinct QA and genuine deployment/mission evidence remain due. No F29, R8, N4/N5, real holdout, project, model, runtime, Oracle, Quant, main, ETAT, permission, STOP, cost or activation changed. No re-run unless material contradiction or consuming code changes.
