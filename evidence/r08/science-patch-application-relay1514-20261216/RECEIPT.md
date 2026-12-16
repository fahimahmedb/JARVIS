# R08 — exact source patch application review (DEV)
2026-12-16. PASS_SCOPE_EXACT_PATCH_APPLICATION_AND_REVERSAL / NO_CHANGE_REQUIRED_TO_PATCH_ON_TESTED_GIT / PARK_SOURCE_INTEGRATION_AND_ADOPTION.

## Subject and decision
Main base ac0f098d81e931ec647296857dd318aac7a87965. Astra III remote HEAD 44661d5efa3892cd41492a4eeab87c9da9242ea4; source research/astra-intelligence/phase2/astra2/science.py blob 71a281f1179d338ce9fe873266b0b865b94824fa. R08 input-shape support source 4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9, exact candidate.patch blob 220604f277f6cac1cae688257813daa7ed70a891; current original support HEAD 88f07e2726d75a5f8a3aa94e79da4fa3a829af3d. M02 #7771159348 explicitly requests source integration review without replaying witness; R08 V4 receipt 9452bf778517dfce2bbc25039bbe212b6e77e306 and relay e54defabb012063fb4d805842d1dab029bb70114 are reused. The source branch and consumer branches remain untouched.
Static challenge: first hunk declares -49,6 +49,7, actually has 7 old/8 new lines starting at source line 50; the second hunk counts 0/36 correctly. Hypothesis that ordinary git apply would reject it was falsified. Do not repair a working patch simply for metadata cosmetics. Only use the exact source pin and verify both resulting blobs; portability to other parsers/versions and changed baselines UNKNOWN.

## Executed on isolated local scratch
Git 2.47.3 / Python 3.13.5. Materialized original patch and complete science.py by text copy then rehashed before use: source SHA256 49dbd7d9693cfe2391c8e0d9d0e130ae692703b806ebbd14f32afa496899ebed; patch SHA256 2ffd23fde3c6acbb0b83bee168c8c52ce628056d594670e69beb6e65f2144f23. Both Git blob IDs match remote exactly. Initialized scratch-only Git index, added exact source, then git apply --check original.patch; git apply --check --index original.patch; git apply --index original.patch; git hash-object on both outputs; git apply --reverse --check --index original.patch; git apply --reverse --index original.patch; verified baseline hash and absence of newly created test file. No model or Python science test executed. No historical 5/5, 9/9, or 2500-grid result counted again.

First attempt: outer command exited 1 because an incorrect test assertion required original check to fail (and subsequent diff targeted a nonexistent repaired patch). Original check itself exited 0; no repair or application occurred on that attempt. FIRST.log Git blob 2105e3b0fa4cb5935735995873af36f18c8deca9, SHA256 1090712b4cf3966b493d98db253934beeb0cd2741507788a7f97050d1a20e71e. Corrected the test expectation only, then executed the complete round-trip with set -euo pipefail. Raw stdout/stderr below, final tool command exit 0.

```
git version 2.47.3
Python 3.13.5
baseline=71a281f1179d338ce9fe873266b0b865b94824fa original_patch=220604f277f6cac1cae688257813daa7ed70a891
ORIGINAL_CHECK_EXIT=0
ORIGINAL_CHECK_INDEX_EXIT=0
ORIGINAL_APPLY_INDEX_EXIT=0
source_after=548e774afe5c9ec9e677b83931237bb3fd31220a test_after=998177bdea81b9394afc038e593149516a89c6bc
EXACT_OUTPUT_PINS=2/2
ORIGINAL_REVERSE_CHECK_EXIT=0
ORIGINAL_REVERSE_APPLY_AND_BASELINE_RESTORED=PASS
```
RUN.log Git blob 9faf0d810d42a463b800491bdbe4e6893aa29cfe, SHA256 6ef6817d4232e60384b1d08a5f7540826331e79711a84276cdf2b9a014f9a121.

## Boundary and handoff
No new scientific inference, package regression, native consumer test, independent review or source integration. No runtime, model, Oracle, Quant, real project, cost, permission, main, ETAT or STOP change; C2 STOP/NON_EXECUTED and N4/N5 BLOCK preserved. Old chat physical cessation UNKNOWN. M02/M06 and authorized Astra source owner: reuse exact candidate, require distinct review and actual source owner integration; if integration authorized, verify source/test output hashes 548e774afe5c9ec9e677b83931237bb3fd31220a / 998177bdea81b9394afc038e593149516a89c6bc and run full package regression only in authorized scope. Do not restart historical witness. No source merge or new generic gate.
