# M06 I7.c — preregistration v1.3

This preregistration and the SHA-256 commitments below are published before the v1.3 run. The exact source bytes are to be published in the terminal commit and must match these commitments. No observed v1.3 result is included here.

## Exact source commitments
- `experiment.py`: `270f2496382878dd9d7cf41491e68c66274ea5ce7d7ab32d0fcf8652028e34e5`
- `oracle_check.py`: `459eb0d028f02db0359dec27b1e8b845c2ac23fbb979a3ff8d7f9a1ee64568f8`

## Fixed synthetic data-generating process
- 64 deterministic seeds: 2026121700–2026121763.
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
- Require identical canonical JSON across two complete internal executions and a separate recomputation by oracle_check.py.

The 5SE bands are diagnostics under this known synthetic DGP, not p-values or product acceptance thresholds. No real market/project data, model, runtime, network, broker, service, or trading action is in scope.
