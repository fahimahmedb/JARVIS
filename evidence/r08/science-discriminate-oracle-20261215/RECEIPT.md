# R08 — Science.discriminate oracle qualification

## Decision

`PASS_SCOPE_SCIENCE_DISCRIMINATE_ORACLE` — the pinned `predict` / `discriminate` source fragments agree with an independent finite-assignment oracle over the tested synthetic domain. `NO_CHANGE_REQUIRED_IN_DISCRIMINATE`. `PARK_ADOPTION_PENDING_M02_M06_REVIEW`.

No production source was changed. This is a support-branch experiment only; it is not evidence of real-world causal validity or a deployed capability.

## Exact pins

- Main base: `18377efba072ab86415e91659278559b4da1b136`.
- Astra III snapshot: `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `research/astra-intelligence/phase2/astra2/science.py`: blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- `research/astra-intelligence/phase2/astra2/strategy.py`: blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Existing `tests/test_science.py`: blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.

## Pre-registered question and oracle

Does the selector preserve the compatible hypothesis set, intervention partitions and Pareto frontier over (negative worst-case surviving hypotheses, negative cost), without scalarizing cost or silently breaking ties? The independent oracle enumerates all binary assignments for each finite structural model. It does not call `predict`, `discriminate` or `frontier`.

## Executed tests

- Python 3.13.5, isolated command `python3 -I -B witness.py`, process exit `0`.
- 2,500 deterministic scenarios (seed `20261215`), 2–5 binary variables, 1–8 candidate models and up to 8 interventions per scenario.
- 57,694 exact-source-fragment prediction comparisons against full assignment enumeration.
- 2,500 selector comparisons against the independent oracle.
- 2,500 model/experiment insertion-order invariance checks.
- 276 label-renaming invariance checks.
- Eight explicit counterexamples/boundaries: intervention propagation to descendants; equal-score Pareto alternatives retained; exact-budget inclusion and over-budget exclusion; non-discriminating experiment exclusion; model miss; cyclic graph; non-boolean intervention; unknown read variable.

All executed checks passed. The equal-score fixture explicitly preserves both option labels; the selector does not choose one by insertion order.

## Artefact identities

- `witness.py`: Git blob `a7fe9e271085b75c147ec75eec52d0219ac1734a`; SHA256 `3887705b7dcc616025528d6eee6c0929994001f55a86235d24ca11be18e31b0f`.
- `terminal.log`: Git blob `b388d459c808bf55d14d609a63858cd7c44ccae1`; SHA256 `0fd64ec86bcb90b144bfbd735c134fbb4176ec3d2cbf320304b4362674ff25b5`.
- Embedded source fragment SHA256: `dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a`.
- Embedded helper fragment SHA256: `4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc`.

## Limits

- The exact function fragments were copied from the pinned source blobs and executed; the full Astra package/import graph was not exercised.
- The domain is finite, synthetic and binary. This does not establish causal truth, identify real-world interventions, validate model hypotheses, or show that any proposed experiment is useful in production.
- No model, native runtime, Oracle, Quant service, project data, production consumer or real-world experiment was used.
- No independent reviewer has approved this result. M02/M06 consumer review is required before adoption or integration.
- `execution_authorized=false` throughout; no runtime or production authority is implied.

## Files

- `witness.py` — exact source fragments plus independent oracle and deterministic test matrix.
- `terminal.log` — captured command, environment and output.

## Next action

M02 or M06 reviewer: inspect the source pins, witness and limits; decide whether this narrow DEV qualification is useful to retain. No source patch or main/ETAT update is proposed.