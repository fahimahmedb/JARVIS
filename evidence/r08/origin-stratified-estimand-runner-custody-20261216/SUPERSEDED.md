# Superseded — do not consume

Disposition: `PARK_SUPERSEDED_NO_CONSUMPTION`.

This evidence-only branch was created by a parallel R08 session as a custody recheck of the exact final origin-stratified witness. Before any consumer action, GitHub revealed the already-published and more complete R08 rerun:

- Preferred branch: `support/r08-origin-stratified-estimand-timed-rerun-20261216`
- Preferred HEAD: `49328c2b25af5b48ff1c0bd5c4534b790e50b178`
- Published handoff: issue comment `#7758945081`
- Exact runner Git blob/SHA-256: `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50` / `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c`
- Exact generated result Git blob/SHA-256: `ee2ef87267ee6e29adc2586a601fc749929f0d7c` / `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`

The preferred branch records a pre-run plan commit, producer UTC start/end, monotonic duration, exact before/after hashes, and output equality. Its source and result hashes match this branch. This branch adds no distinct qualification and must not be sent for M06 consumption.

The preferred rerun still does **not** retroactively prove the original historical run; M06 must retain `UNKNOWN_ORIGINAL_RUNNER_CUSTODY` and `UNKNOWN_TRUSTED_HOST_CLOCK_ATTESTATION` unless stronger evidence appears.

No merge, rebase, main/ETAT change, permission change, STOP change, or project effect occurred.