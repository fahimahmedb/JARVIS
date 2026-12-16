# M01 - lifecycle trigger guard test addendum

Date: 2026-12-16
Status: PASS_SCOPE_M01_SYNTHETIC_LIFECYCLE_TRIGGER_CHALLENGE / PARK_PR101_TEST_ADMISSION_AND_INTEGRATION

## Exact base and scope

- Base is the exact PR #101 candidate HEAD bc6d8b8f2929a4e708b822c7e447108290ced89e.
- PR #101 was re-read before branch creation: OPEN/DRAFT, head branch m01/systemd-requisite-guard-20261216, unchanged head SHA above.
- This isolated branch adds an additional lifecycle-trigger test and its log only. It does not modify the PR #101 service unit, timer, original test script, main, permissions, or runtime.
- Exact candidate service blob b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187; exact timer blob 0e25a087894f8f706ddac059f0e830633ba0b5ed.
- Test script blob a2bd53658c529c163bb9076a9d151f9145151d87; test log blob 4ace125bb17d6913b0ba7995b61e4429f7409589. These are byte-identical to the independently published evidence witness.

## Test result reused, not replayed

The test was already executed in a scratch-only environment with systemd 257.9-1~deb13u1. The committed script and log are copied unchanged; this addendum does not claim a second execution.

- 4/4 list-value counterexamples: the prior matcher misses OnFailure=/OnSuccess=; the expanded matcher blocks both target token positions.
- 2/2 repeated lifecycle directives blocked.
- 2/2 continued lifecycle directives blocked.
- 2/2 unrelated telemetry.service controls pass.
- systemd-analyze verify parses the candidate, timer, and valid [Unit] trigger fixtures.
- No systemctl, service action, lifecycle transition, Oracle, Quant, model, runtime, network, token, or permission action.

## Decision and limits

The gap is in test-policy coverage. The exact candidate service currently has no OnFailure= or OnSuccess= reference. The added test is an isolated candidate artifact, not a change to the original PR #101 test script and not an integration approval.

Drop-ins, .wants/.requires symlink directories, external generators, install-time Also= behavior, and live host state remain outside this test and UNKNOWN. PR #101 remains OPEN/DRAFT; no rebase, merge, activation, or STOP change.

Decision: PASS_SCOPE_M01_SYNTHETIC_LIFECYCLE_TRIGGER_CHALLENGE / PARK_PR101_TEST_ADMISSION_AND_INTEGRATION.
