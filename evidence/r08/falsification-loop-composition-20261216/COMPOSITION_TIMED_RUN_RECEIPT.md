# R08 — F01/C11 post-preregistration timed execution

**Disposition:** PASS_SCOPE_R08_POST_PREREGISTERED_V2_RUN / UNKNOWN_TRUSTED_TIMESTAMP_ATTESTATION / PARK_ADOPTION_PENDING_DISTINCT_REVIEW.

## Reason for this additional run

M06's consumer review on the V2 placebo-UNKNOWN addendum retained `UNKNOWN_V2_EXECUTION_CHRONOLOGY` because the earlier terminal had no execution timestamp. The preregistered contract itself was already committed; this lot repeats the exact V2 witness once, in a fresh process, after that commit, solely to create a timestamped execution record. No protocol, source, model, observation, design, budget, threshold, or expected verdict was changed.

## Primary identities and chronology

- Preregistration commit: `42d87854249a8908c02a890bceead57cab7c3bbe`, GitHub commit time `2026-12-16T01:27:44Z`.
- Evidence commit containing the exact V2 witness: `a4808dc1d4849775c4c2149ba4ce0238863c051a`, GitHub commit time `2026-12-16T01:29:41Z`.
- New branch: `support/r08-f01-c11-post-prereg-timed-run-20261216`, based on the V2 evidence commit above.
- New run start: `2026-12-16T02:59:22.514430Z`; finish: `2026-12-16T02:59:22.818332Z`, recorded by the execution environment's UTC clock.
- The observed run is after the GitHub preregistration commit time. The environment clock is not cryptographically signed or independently attested; trusted timestamp assurance remains UNKNOWN.

## Exact source pins

- Witness `composition_witness_v2.py`: Git blob `66dbe057e20a0475d5e45518812ba3667381dca9`, SHA-256 `3a2dba3b653677809043232c2d7bf17b0b6f3caee3ef0245bb517fbc7d6a8db5`.
- Source `science.py`: Git blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Helper `strategy.pyfrag`: SHA-256 `f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784`.
- Preregistration file: Git blob `3cd77cd71bd8e4ffb759effaf5df39a08e976d06`.
- The executed witness verifies the science Git blob and strategy SHA-256 before importing the source-slice modules.

## Execution actually performed

Command: `/opt/pyvenv/bin/python -I -B -S composition_witness_v2.py`  
Runtime: CPython 3.13.5  
Exit: 0  
Result: 10 tests, 0 failures, 0 errors.

The fixed placebo-UNKNOWN case returned exactly `UNKNOWN`, retained the placebo key in both hypotheses' unknown lists, and kept survivors empty, winner absent, primary confirmation false, execution authority false, and promotion false. The contradictory placebo case remained `VETO` with both models contradicted and no survivor. All other eight pre-existing V2 cases passed unchanged.

## Interpretation and limits

This run supports that the exact V2 witness was executed after the preregistration commit according to the execution environment's clock. It does not cryptographically attest that clock, establish independent replication, causal discovery, model-quality gain, utility, F29, N4/N5, native integration, or adoption. The witness and synthetic oracle remain same-author.

No Astra source, main, ETAT, PR, model, runtime, Oracle, Quant, real project, corpus/holdout, permission, service, credential, cost, activation, or STOP state was changed. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. Adoption remains PARK. M06 may consume this run without rerunning it.

## Artifact manifest

- Exact witness Git blob: `66dbe057e20a0475d5e45518812ba3667381dca9`.
- Executed terminal Git blob: `22a7ea5c085fe3b93a98a42b640f6106728d419d`, SHA-256 `b5f97c10416bac0df0b5301aa8181bf9c1b383c2b96803ece2a5f61096756d73`.
- `COMPOSITION_TIMED_RUN_SHA256SUMS` Git blob: `2025781cbdd9db0c220ab8d57eee67cb8cec72d5`, SHA-256 `fff3ed70cd2354f668bd07c8383755c03012d74275cbb93395cacda001f3db41`.

## Reconciliation with the latest M06 consumer receipt

The current M06 V2 consumer receipt is `m06/r08-placebo-unknown-v2-consumer-review-20261216`, receipt blob `b7c0a445011c02d58bfd0d875009ca42773ce2c4`. Its verdict is `PASS_SCOPE_M06_F01_C11_LINKED_COMPOSITION_AND_PLACEBO_UNKNOWN_V2` / `NO_CHANGE_REQUIRED_TO_R08_V2_WITNESS` / `UNKNOWN_ORIGINAL_PREREGISTRATION_CHRONOLOGY` / `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`. It already treats the V2 protocol commit as preceding the V2 evidence commit. The remaining chronology UNKNOWN is specifically the original V1 protocol/witness/terminal, which were published in the same changeset.

Accordingly, this timestamped V2 execution is supplementary evidence only. It does **not** close the original V1 chronology UNKNOWN, does not alter M06's V2 consumer verdict, and does not justify another V2 replay. No additional chronology work is opened.
