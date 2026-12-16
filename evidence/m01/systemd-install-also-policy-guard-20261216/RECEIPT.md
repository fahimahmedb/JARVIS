# M01 — systemd [Install] Also policy coverage

Date: 2026-12-16

**Status:** `PASS_SCOPE_M01_INSTALL_ALSO_POLICY_TEST` / `PASS_SCOPE_SYSTEMCTL_ROOT_LIST_REPEATED_CONTINUED` / `PARK_PR101_TEST_CONSUMPTION_AND_INTEGRATION`

## Exact subject and pins

- Parent candidate: PR #101 branch `m01/systemd-requisite-guard-20261216`, exact HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- Candidate service: `deploy/systemd/jarvis-oracle.service`, blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`.
- Timer unchanged: `deploy/systemd/jarvis-oracle.timer`, blob `0e25a087894f8f706ddac059f0e830633ba0b5ed` (not needed by this test).
- Follow-up branch: `m01/systemd-install-also-policy-guard-20261216`, created from the exact PR #101 HEAD.
- Test: `evidence/oracle/m01/systemd-requisite-guard-20261216/test_systemd_install_also_guard.sh`, blob `a375185d49503ac93eb1f9cdc51ae1f515b98375`, SHA-256 `c116fb5f84989c5f0a3891a0a6544d6369b1fd4072ee9c58e8f32c17d680b869`.
- Log: `evidence/m01/systemd-install-also-policy-guard-20261216/TEST.log`, blob `7f06c21bd8311801d7580a035f4dfab071425a7e`, SHA-256 `27121e6766d7ab90392de2c9e4a5148056cfdf9b511eef798cc310e4703dc95f`.

## Test actually executed

Environment: GNU Bash 5.2.37; systemd 257 (257.9-1~deb13u1). `bash -n` passed on the exact final script.

The test-only matcher is deliberately scoped to `[Install]` and exact `Also=` tokens. It joins backslash-continued logical lines, checks repeated assignments and whitespace-delimited values, ignores comment lines, and does not match similar unit names or references outside `[Install]`.

Results on the exact PR #101 candidate service:

- Candidate contains no `[Install] Also=quant-local-model.service` reference: PASS.
- Direct and both list orders: 3/3 synthetic target references detected and blocked by the matcher.
- Repeated assignments and backslash continuation: 2/2 detected and blocked.
- Unrelated unit, similar names, comments, and wrong-section control: 4/4 accepted (no false positive).

Additional semantic test, using `systemctl --root` only against three independent temporary filesystem roots:

- Multi-valued `Also=`: exact JARVIS, Quant, and telemetry enablement links observed.
- Repeated `Also=` assignments: exact three links observed.
- Backslash-continued `Also=`: exact three links observed.
- Result: `SYSTEMCTL_ROOT_LIST_REPEATED_CONTINUED_ENABLEMENT=3/3_PASS`.

No live systemd manager was contacted. No service was started. All enablement links were created and inspected only under temporary roots.

## Challenge and correction history

The first scratch attempt used synthetic Quant/telemetry unit fixtures without their own `[Install] WantedBy=` sections; systemd therefore created only the JARVIS link and the assertion failed. The fixture was corrected to include those install sections, then the three list/repeated/continued cases passed. This was a fixture defect, not a product failure.

The first publication of the updated test script also escaped the shell positional parameter in the file. The read-back caught it before relying on that version; the final script blob above was corrected, re-read from GitHub, and matches the locally executed bytes. No result from the superseded script is used.

## Interpretation and limits

The matcher and its tests are a DEV policy-test candidate only; they are not production enforcement and do not alter the JARVIS service unit. The test proves the parser coverage for the target token and demonstrates systemd's enablement behavior for list, repeated, and continued `Also=` values. It does not install or activate any JARVIS/Quant unit.

The earlier separate synthetic receipt for a single `Also=` value is not replayed here. This lot extends the test to list order, repeated directives, and continuation forms.

Main still contains `Requires=quant-local-model.service`; do not activate it. PR #101 remains OPEN/DRAFT and its candidate remains unintegrated. `Also=` is an enablement-link behavior, not an immediate service start.

No main unit, PR #101 branch, timer, Oracle host, Quant service, model, runtime, process, network, token, secret, permission, quota, STOP, deployment, or activation was changed. No additional cost.

Decision: preserve the test-only follow-up on its isolated branch. A separate review/consumption step is still required before it is incorporated into PR #101. No production qualification or activation admission is claimed.
