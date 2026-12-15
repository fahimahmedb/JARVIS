# M06 I7.c — preregistration v1.4

This preregistration and the SHA-256 commitments below are published before the v1.4 run. The exact source bytes are to be published in the terminal commit and must match these commitments. No observed v1.4 result is included here.

## Exact source commitments
- `experiment.py`: `c9b073a060f1f0e9cad793fcec0eabec7fbeed903a2f4ecc89cd288749938f8d`
- `oracle_check.py`: `8ebd20f52daa56cfcd10b067c5509238e090646ab5321376a16b1e58e1eef86d`

## Fixed synthetic data-generating process
- 64 deterministic seeds: 2026121800–2026121863.
- Gaussian innovations, sigma 0.01.
- AR(1) phi +0.35 for 1,200 observations, then phi -0.35 for 800 observations.
- Fixed five-observation lagged-momentum rule; no parameter fit on the final period.
- Turnover cost 0.0002 per unit position change.

## Null-selection experiment
- 64 independent IID series, 2,000 observations each, sigma 0.01.
- Candidate lookbacks 1–32. Select by development net mean on [32,1000), tie-break shorter lookback.
- Final holdout [1000,2000) is not used for selection.

## Negative controls and acceptance checks
- Permute each regime series in full, then recompute the same lagged signal as placebo.
- Compute a deliberately invalid same-period look-ahead result; it must be visibly elevated and explicitly marked invalid.
- Require positive net mean before the regime break and negative net mean after it.
- Require nonnegative fees and net mean no greater than gross mean.
- Require null-holdout gross mean within 5*sigma/sqrt(64*1000).
- Require placebo gross mean within 5*(sigma/sqrt(1-0.35^2))/sqrt(64*800).
- Require the selected development net mean to exceed the selected holdout net mean.
- Require identical canonical JSON across two complete internal executions and a separate recomputation by oracle_check.py; the oracle uses a separate implementation and stable summation (`math.fsum`) for deterministic selection ties.

The 5SE bands are diagnostics under this known synthetic DGP, not p-values or product acceptance thresholds. No real market/project data, model, runtime, network, broker, service, or trading action is in scope.
