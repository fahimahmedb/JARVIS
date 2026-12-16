# M06 — I7.c v1.4 source-availability gate

Date: 2026-12-16

**Disposition:** `BLOCK_I7C_V14_SOURCE_BYTES_NOT_PUBLISHED` / `PARK_I7C_RUN_UNTIL_EXACT_PINS_AVAILABLE` / `NO_REPLAY`.

## Scope and canon

Read-only M06 evidence review of the already-pre-registered synthetic I7.c v1.4 experiment. No experiment, oracle, model, runtime, network, real project, Oracle or Quant operation was executed.

- JARVIS main at branch creation: `488a80de47675f3c0417a439c7649a3936df4e3b`.
- ETAT blob at branch creation: `60a5cd4da04e7f121ec2d0b432bde04a0c236009`.
- Existing preregistration branch: `m06/i7c-synthetic-research-20261215`, HEAD `922c7ed2836568e8201a652e5d5fe3464e2b37e1`.
- Comparison against current main: 4 commits ahead / 154 behind; its only branch-specific paths are the three I7.c documents below. No rebase or merge.
- Preregistration v1.4 blob: `5a332afe9553ac96bd8fd4d515e2520e49cfe627`.
- Oracle correction note blob: `4b6f39eb0499a9c972676aa3473663ed0305bb90`.

## Frozen commitments and observed availability

The v1.4 preregistration commits to:
- `experiment.py` SHA-256 `c9b073a060f1f0e9cad793fcec0eabec7fbeed903a2f4ecc89cd288749938f8d`.
- Initial `oracle_check.py` SHA-256 `8ebd20f52daa56cfcd10b067c5509238e090646ab5321376a16b1e58e1eef86d`.

The correction note states that the initial oracle implementation timed out and that no result from it is retained. It records a minimal correction and a new pre-execution oracle commitment:
- Corrected `oracle_check.py` SHA-256 `3aaf41b39f159c55d157914f0af1ebbb3e0dddcda88daf466a49f628e349671d`.

A recursive Git tree read of the exact preregistration branch HEAD was complete (`truncated=false)). The only paths matching the I7.c/source identifiers were:
- `evidence/m06/i7c-synthetic-research-20261215/PREREGISTRATION.md`;
- `evidence/m06/i7c-synthetic-research-20261215/PREREGISTRATION_V1_4.md`;
- `evidence/m06/i7c-synthetic-research-20261215/ORACLE_CORRECTION_V1_4.md`.

Neither `experiment.py` nor `oracle_check.py`, nor a v1.4 terminal/witness, is present in that branch tree. The compare result independently shows that the branch-specific diff contains only those three documents.

## Decision and limits

- The frozen source bytes needed to execute or reproduce v1.4 are not published in the inspected canonical branch. The run is therefore **BLOCKED** on source availability.
- Do not reconstruct or replace either source after the fact: that would not satisfy the existing SHA-256 commitments and would silently create a different experiment.
- Local scratch files or an uncommitted producer workspace may exist; their existence and any local activity are `UNKNOWN`. This receipt does not claim that the producer never created the files.
- No test or experiment was executed by M06. No result, causal claim, calibration claim, expertise gain, F29 gain, adoption, or promotion is asserted.
- No threshold, preregistration, source, main, PR, permission, STOP/C2, model, runtime, Oracle, Quant, real project, cost, service, or activation was changed.

**Next admissible action:** the producer publishes the exact `experiment.py` and corrected `oracle_check.py` bytes matching the commitments above, together with the ordered terminal evidence. M06 may then consume those exact objects without replaying the experiment.
