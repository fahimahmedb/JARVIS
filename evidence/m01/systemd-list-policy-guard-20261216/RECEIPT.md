# M01 — systemd list-valued dependency guard fixture (DEV-only)

Date: 2026-12-16  
Status: `PASS_SCOPE_M01_SYSTEMD_LIST_POLICY_FIXTURE` / `PARK_PR101_SHARED_BRANCH_UPDATE_AND_ORACLE_RUNTIME_ADMISSION`

## Canonical pins at construction

- Base `main`: `e8239282b9079ddfd8e842b8fc21d8a1805751b3` (`docs(M04): reconcile candidate branch status and local test blocker`).
- Current-main `deploy/systemd/jarvis-oracle.service`: blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`.
- PR #101 remains OPEN/DRAFT, `mergeable=false`: head `bc6d8b8f2929a4e708b822c7e447108290ced89e`.
- PR #101 candidate unit blob: `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`.
- PR #101 existing test blob: `5724c552f43a2b84c587836482d40739348f7bbf`.
- Reused finding receipt commit: `b907b0d5ad48b0e6cb259459b629dbc8cd7baf6d`, blob `30159157c1d5fa13692243403844443216c287db`.

## Scope and implementation

This is an isolated evidence fixture on a new M01 branch. It does not modify `main`, PR #101, either systemd unit, the timer, or the shared PR branch.

`test_systemd_dependency_policy.py` defines a small static regression-test oracle. It checks all list members for `Requires=`, `Wants=`, `BindsTo=`, and `Upholds=`, including space/tab separators, backslash continuations, repeated directives, and a conservative leading `-` marker. It ignores whole-line comments and confirms that the PR #101 candidate's `After=` + `Requisite=` dependency shape is not treated as a pull-in directive. An empty later assignment does not mask an earlier forbidden occurrence; this is intentionally conservative.

## Tests actually executed

Command: `python3 test_systemd_dependency_policy.py`  
Environment: CPython 3.13.5; systemd 257 (`257.9-1~deb13u1`).

- 15/15 tests PASS; 0 failures/errors; exit code 0.
- A parser-only `systemd-analyze verify` test used a temporary alternate root containing synthetic `jarvis-oracle.service`, `telemetry.service`, `quant-local-model.service`, and a placeholder executable. The continued list-valued `Requires=` syntax was accepted (exit 0).
- A second alternate-root parser check verified list-valued `Requires=`, `Wants=`, `BindsTo=`, and `Upholds=` together; systemd 257 accepted the synthetic unit (exit 0).
- No systemd manager or `systemctl` command was invoked; no host unit was started, stopped, enabled, disabled, or queried.

Artifacts:

- Test source SHA-256: `b56717ce6ed59d54fe7a81f3751ed15a970a4ec24074c2adfffbe0df86172f26`; Git blob: `12efbde64fcb32593793d9d7d1248431b1a0ebb9`.
- Test log SHA-256: `0faaff9081c39003f6b56f84b1561db73d4d8c362a6e13648db1a079a29adae3`; Git blob: `83e27017e489859a42f3cf1fbbd7959977ea9e79`.

## Challenge, limits and decision

The known PR #101 list-valued bypass was reused from its existing receipt, not rerun. The new fixture covers the missing list-member and line-continuation cases. This does not constitute a complete systemd parser, a product test, an independent review, or proof that no other activation path exists. The guard is scoped to the four dependency directives above; `OnFailure=`, `OnSuccess=`, aliases, symlinks, `.requires/`/`.wants/` directories, drop-ins, external scripts, and live host state are outside this fixture. Oracle host state remains `UNKNOWN`.

No PR branch, `main`, runtime, Oracle, Quant, service, process, permission, token, secret, quota, STOP, deployment, installation, activation, or cost was changed. No new access was used.

Decision: `PASS_SCOPE_M01_SYSTEMD_LIST_POLICY_FIXTURE` only. Keep PR #101 unchanged and DRAFT/PARKED. Do not install, activate, rebase, or merge it from this lot. The next code-level step is to transplant the regression guard into the PR-owned DEV branch under the applicable single-writer boundary, then obtain a distinct review; Oracle runtime admission remains separate and PARKED.
