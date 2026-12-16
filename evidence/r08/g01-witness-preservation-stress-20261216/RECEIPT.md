# R08 G01 — bounded witness-preservation challenge

**Decision:** \`PASS_SCOPE_G01_BOUNDED_WITNESS_PRESERVATION_CANDIDATE\` / \`PARK_M03_SOURCE_FIX_AND_DISTINCT_REVIEW\` / \`NO_SOURCE_CHANGE\`.

## Provenance and frozen protocol

- Preregistration: \`support/r08-g01-witness-preservation-stress-20261216\` at \`82335c6c71b88cef372a54e8d9052c801bb8eb5d\`.
- Frozen Astra III snapshot: \`44661d5efa3892cd41492a4eeab87c9da9242ea4\`.
- Exact source blob pins are recorded in \`SOURCE_PINS.json\`.
- The witness is a source-derived isolated harness pinned to \`resources.assign\`, \`team.choose\`, \`strategy.frontier\`, \`strategy.impact\`, \`reasoning.fits\`, and their small helpers. Its baseline path reproduces the source \`alternatives.setdefault(score, option)\` behavior; its candidate path changes only the score-bucket retention policy. The exercised \`team.choose\` control flow is copied into the harness. The non-requested \`effort\` path is a fail-fast stub and was not invoked; no corroboration/reconciliation path is loaded or exercised. This is not a direct import of the complete Astra package.
- The candidate changes only a local copy of \`assign\`: it retains exact distinct options within each score vector, orders score vectors and options deterministically, returns \`UNKNOWN\` above 4096 witnesses or 256 score vectors, and never truncates. No Astra source or M03-owned artifact was modified.

## Execution

Executed in an isolated process: \`python3 -I -B -S witness.py\` on CPython 3.13.5. Result: **3/3 preregistered tests PASS plus 1/1 post-registration challenge PASS (4/4 total), 0 failures, 0 errors, process exit 0**. Full terminal is in \`terminal.log\`.

1. **Three dependent pairs:** independent enumeration found 64 feasible assignments and 27 top-score specialist witnesses. The exact current source retains one frontier option; with no held-out evidence, \`team.choose\` returns \`KEEP_SOLO / NO_HELD_OUT_SUPPORT\`. The local candidate retains all 27 top-score options and \`team.choose\` returns \`PREFERENCE_REQUIRED\` with 27 options. \`execution_authorized=False\`.
2. **Maximum witness bound:** six independent tasks × four bids produce 4096 assignments. The candidate retains 4096/4096 options without truncation. Reversing bid order produces byte-for-byte equal option ordering. \`execution_authorized=False\`.
3. **Outside contract:** seven tasks are rejected by the exact \`team.choose\` input guard and return \`UNKNOWN\`; no partial selection is returned. \`execution_authorized=False\`.
4. **Post-registration guard challenge (not part of the frozen acceptance suite):** six tasks with four distinct quality bids each produce 4096 unique score vectors. The candidate returns \`UNKNOWN\` at the 256-vector cap, and \`team.choose\` also returns \`UNKNOWN\`; no partial selection is returned. \`execution_authorized=False\`. This additional challenge does not change the three preregistered criteria.

## Limits and challenge

- This is a synthetic DEV candidate, not an independent review, a source patch, an integration, a production qualification, or an adoption decision.
- The 4096 witness bound is saturated at the maximum in-contract domain. A greater witness count cannot occur under six tasks and four bids per task; the seven-task case is outside the frozen contract and fails closed at \`team.choose\`.
- The 256-score-vector overflow branch was exercised in a separately labelled post-registration challenge: 4096 unique vectors return \`UNKNOWN\` from \`assign\` and \`team.choose\`. This is supplemental evidence, not a retroactive change to the three preregistered acceptance cases.
- The candidate stores up to 4096 option tuples in memory. This test establishes correctness and deterministic order for the frozen finite domain, not performance on an admitted workload.
- No held-out evidence was supplied; the candidate correctly asks for preference rather than selecting a team. No model inference, JARVIS runtime, Oracle, Quant, real project, hidden corpus, secret, additional permission, added cost, activation, STOP change, or C2 execution occurred.

## Ownership and next consumer

M03 remains the source owner for \`resources.assign\`; R08 does not patch the owner source or approve its own candidate. Next useful action: M03 may use this exact witness-preservation contract when preparing a bounded source fix; a distinct reviewer must inspect that fix, and M06 may then re-consume the resulting exact source and receipt. Until then, team adoption remains PARK.
