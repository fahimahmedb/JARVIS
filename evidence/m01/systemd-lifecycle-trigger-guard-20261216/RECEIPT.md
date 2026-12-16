# M01 â systemd lifecycle-trigger guard challenge

Date: 2026-12-16
Status: `FINDING_SYSTEMD_LIFECYCLE_TRIGGER_POLICY_GAP / PASS_SCOPE_M01_SYNTHETIC_LIFECYCLE_TRIGGER_CHALLENGE / PARK_PR101_TEST_UPDATE_AND_INTEGRATION`

## Exact subject and baseline

- Current `main` at evidence-branch creation: `19f34276c8fc2094cee44d2d35c2eb29bc9d0187`; re-compared to `main` immediately before branch creation: `identical`, 0 ahead / 0 behind.
- PR #101 remains OPEN/DRAFT. Candidate branch `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- Exact candidate service: `deploy/systemd/jarvis-oracle.service`, Git blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`; local `git hash-object` matched.
- Exact timer: `deploy/systemd/jarvis-oracle.timer`, Git blob `0e25a087894f8f706ddac059f0e830633ba0b5ed`; local `git hash-object` matched.
- Existing list-value test branch: `m01/systemd-requisite-list-token-20261216`; test script blob `34eb036fcb6353071a3349d6e5345b19b763e872`.
- Current `main` service is still baseline blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b` with `Requires=quant-local-model.service`. No main unit change is made by this receipt.

## Finding

The existing candidate policy matcher scans `Requires=`, `Wants=`, `BindsTo=`, and `Upholds=` (including list values, repeated directives, and backslash continuations after the prior test-only correction). It does not scan `OnFailure=` or `OnSuccess=`.

The official systemd 257 `systemd.unit(5)` documentation states:
- `OnFailure=` activates listed units when the configuring unit enters the `failed` state.
- `OnSuccess=` activates listed units when the configuring unit enters the `inactive` state.

Reference: https://www.freedesktop.org/software/systemd/man/257/systemd.unit.html

This is a policy-test coverage gap, not evidence that the current PR #101 candidate unit contains either directive. The exact candidate service has no `OnFailure=` or `OnSuccess=` reference.

## Test actually executed

Scratch-only on x86_64, UID 0, CPython 3.13.5, GNU Bash 5.2.37, mawk 1.3.4, systemd 257.9-1~deb13u1.

Command sequence:
- `bash -n test_lifecycle_trigger_guard.sh` â PASS.
- `test_lifecycle_trigger_guard.sh jarvis-oracle.service jarvis-oracle.timer` â exit 0.

Observed output:
- `CANDIDATE_NO_EXPLICIT_QUANT_ACTIVATION_REFERENCE=PASS`
- `TRIGGER_LIST_VALUE_COUNTEREXAMPLES=4/4_PRIOR_GUARD_GAP_AND_EXPANDED_GUARD_BLOCKED`
- `REPEATED_TRIGGER_NEGATIVES=2/2_BLOCKED`
- `CONTINUED_TRIGGER_NEGATIVES=2/2_BLOCKED`
- `UNRELATED_TRIGGER_CONTROLS=2/2_PASS`
- `SYSTEMD_ANALYZE_VERIFY_CANDIDATE_TIMER_AND_TRIGGER_FIXTURES=PASS`
- `NO_SYSTEMCTL_NO_SERVICE_ACTION_NO_RUNTIME=PASS`

The four direct counterexamples cover both token orders for both lifecycle directives. The repeated and continued cases verify the same parser behavior for both directives. The unrelated `telemetry.service` controls show the proposed extension is target-specific. `systemd-analyze verify` parsed the candidate, timer, and valid `[Unit]` trigger fixtures; it did not execute a service transition.

Evidence artifacts:
- Test script Git blob: `20d5eb5c037a6c6b51cddd3fec22ce2868ae5cb2`; SHA-256 `fecd1737e871de3090bcfe83cf36fda159b2ff51e9fb58fdb238838b847529f1`.
- Test log Git blob: `4ace125bb17d6913b0ba7995b61e4429f7409589`; SHA-256 `031a8beffdfc8f0b9cf7ce1538e21550e406a0844b546549b8f98d448f4dd8c6`.
- Candidate service SHA-256: `1b7921504bca875763835c557bba253e453f8b77113ffb6376a78c280d2fa626`.
- Timer SHA-256: `5b2954be7a276c18351fae02db3781f09c75f4555c79974031f49327feb81970`.

## Minimal correction candidate

Extend the existing target-reference matcher from:
`(Requires|Wants|BindsTo|Upholds)`

to:
`(Requires|Wants|BindsTo|Upholds|OnFailure|OnSuccess)`

Retain the existing token, repeated-directive, and continuation checks; add the synthetic negatives recorded above. The expanded matcher exists only in this evidence witness. The PR #101 test file and PR branch have not been modified.

## Limits and decision

- This is a static policy matcher and parser challenge. No systemd manager transaction or lifecycle state transition was executed.
- No `systemctl`, service/timer start/stop/enable/disable, Oracle host, Quant service, model, runtime, network, token, secret, permission, deployment, or activation was touched.
- No STOP was readjusted or cleared. No main unit, PR #101, service, timer, or permission was modified.
- Drop-ins, `.wants/` / `.requires/` symlink directories, external generators, and install-time `Also=` behavior are outside this file-level test; host state remains UNKNOWN.
- PR #101 remains OPEN/DRAFT and unintegrated. The main unit still contains `Requires=`; do not activate it. Keep runtime admission PARKED.

Decision: `FINDING_SYSTEMD_LIFECYCLE_TRIGGER_POLICY_GAP`; synthetic challenge PASS for the proposed matcher extension; `PARK_PR101_TEST_UPDATE_AND_INTEGRATION` pending a separate test-only change and the applicable review/admission. No product or runtime qualification is claimed.
