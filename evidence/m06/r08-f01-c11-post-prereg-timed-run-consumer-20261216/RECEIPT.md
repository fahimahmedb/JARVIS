# M06 — R08 F01/C11 post-preregistration timed-run consumer review

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_R08_V2_RECORDED_POST_PREREG_RUN_CONSUMED` / `SUPERSEDE_UNKNOWN_V2_EXECUTION_CHRONOLOGY_FOR_RECORDED_RUN` / `UNKNOWN_TRUSTED_TIMESTAMP_ATTESTATION` / `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`.

## Scope and anti-overlap

Static, evidence-only consumption of the new R08 timed-run addendum. The earlier M06 V2 consumer receipt remains historically correct for its snapshot; its `UNKNOWN_V2_EXECUTION_CHRONOLOGY` is superseded only for this newly recorded post-preregistration run. M06 did not rerun the witness, change the protocol, modify R08 source, or access any real project, hidden corpus/holdout, model, runtime, Oracle or Quant.

- JARVIS main at creation: `4966a6063b14c93a6f58a10eaeb4074182b47025`.
- Prior M06 consumer receipt: `m06/r08-f01-c11-v2-consumer-review-20261216`, blob `514a936db3c05d268ba1539c69a760de52b99b3b`.
- R08 timed-run branch: `support/r08-f01-c11-post-prereg-timed-run-20261216`, HEAD `e04f5d5084b6db8caf971b4cb83cd1eb693631cc`.

## Exact identities and chronology

- Placebo-UNKNOWN preregistration commit `42d87854249a8908c02a890bceead57cab7c3bbe`, GitHub committer time `2026-12-16T01:27:44Z`; preregistration file blob `3cd77cd71bd8e4ffb759effaf5df39a08e976d06`.
- Exact V2 witness evidence commit `a4808dc1d4849775c4c2149ba4ce0238863c051a`, GitHub committer time `2026-12-16T01:29:41Z`, parent exactly the preregistration commit.
- Witness `composition_witness_v2.py` blob `66dbe057e20a0475d5e45518812ba3667381dca9`; source `science.py` blob `71a281f1179d338ce9fe873266b0b865b94824fa`; `strategy.pyfrag` blob `5b8fd8454c705130a9d716ef2e475f1df8c935d5`, SHA-256 `f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784`. These match the prior M06 V2 consumer identities.
- Producer-recorded run: start `2026-12-16T02:59:22.514430Z`, finish `2026-12-16T02:59:22.818332Z`. The terminal was committed as `b135857426b7a4a5bc9aa5eab8578d5739206466` at `03:00:23Z`; the final timed-run manifest commit is `e04f5d5084b6db8caf971b4cb83cd1eb693631cc` at `03:00:40Z`.
- The recorded order is preregistration commit → exact witness commit → reported run start/finish → terminal commit → manifest commit. The environment UTC clock is not signed or independently attested; this is a producer-recorded chronology, not trusted timestamp proof.

## Artifact and change verification

- Timed terminal blob `22a7ea5c085fe3b93a98a42b640f6106728d419d`; SHA-256 independently recomputed from the exact fetched bytes: `b5f97c10416bac0df0b5301aa8181bf9c1b383c2b96803ece2a5f61096756d73`, matching the manifest.
- `COMPOSITION_TIMED_RUN_SHA256SUMS` blob `2025781cbdd9db0c220ab8d57eee67cb8cec72d5`; SHA-256 independently recomputed from exact fetched bytes: `fff3ed70cd2354f668bd07c8383755c03012d74275cbb93395cacda001f3db41), matching the R08 timed-run receipt.
- Compare from the V2 evidence commit `a4808dc1d4849775c4c2149ba4ce0238863c051a` to timed-run HEAD `e04f5d5084b6db8caf971b4cb83cd1eb693631cc`: 4 commits ahead, 0 behind; exactly three files added (timed-run receipt, terminal, checksum manifest). No source, witness, preregistration, protocol, model, design, budget, threshold or product path changed.

## What this supports — and what it does not

The producer terminal reports CPython 3.13.5, command `python -I -B -S composition_witness_v2.py`, exit 0, 10 tests, 0 failures and 0 errors. It records the exact witness/science/strategy pins. The new missing-placebo-outcome case returns `UNKNOWN`, retains the placebo key under both hypotheses' unknown lists, leaves survivors empty and winner absent, and keeps primary confirmation, execution authority and promotion false. The contradictory-placebo case remains `VETO`.

M06 consumed the terminal and recomputed its artifact hashes; M06 did **not** execute the 10 tests. This is not an independent replication: the witness and synthetic oracle remain same-author. It establishes no real causal discovery, model-quality gain, utility, F29 qualification, expertise transfer, N4/N5 qualification, native integration or adoption.

## Decision

- Supersede `UNKNOWN_V2_EXECUTION_CHRONOLOGY` only for this run's recorded environment-clock sequence.
- Keep `UNKNOWN_TRUSTED_TIMESTAMP_ATTESTATION`.
- Keep `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`; no adoption or promotion.
- The original v1 preregistration chronology remains UNKNOWN.
- C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`.

No R08 witness was rerun by M06. No source, main, ETAT, PR, permission, model, runtime, Oracle, Quant, real project, corpus/holdout, cost, STOP, activation or integration state was changed in this lot.
