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

`test_systemd_dependency_policy.py` defines a small static regression-test oracle. It checks all list members for `Requires=`, `Wants=`, `BindsTo=`, `Upholds=`, `OnFailure=`, and `OnSuccess=`, including space/tab separators, backslash continuations, repeated directives, and a conservative leading `-` marker. It ignores whole-line comments and confirms that the PR #101 candidate's `After=` + `Requisite=` dependency shape is not treated as a pull-in directive. An empty later assignment does not mask an earlier forbidden occurrence; this is intentionally conservative.

## Tests actually executed

Command: `python3 test_systemd_dependency_policy.py`  
Environment: CPython 3.13.5; systemd 257 (`257.9-1~deb13u1`).

- 16/16 tests PASS; 0 failures/errors; exit code 0.
- A parser-only `systemd-analyze verify` test used a temporary alternate root containing synthetic `jarvis-oracle.service`, `telemetry.service`, `quant-local-model.service`, and a placeholder executable. The continued list-valued `Requires=` syntax was accepted (exit 0).
- A second alternate-root parser check verified list-valued `Requires=`, `Wants=`, `BindsTo=`, `Upholds=`, `OnFailure=`, and `OnSuccess=` together; systemd 257 accepted the synthetic unit (exit 0).
- No systemd manager or `systemctl` command was invoked; no host unit was started, stopped, enabled, disabled, or queried.
- A targeted challenge against the initial four-directive scope found that systemd 257 also activates units listed in `OnFailure=` on failure and `OnSuccess=` on transition to inactive. Both directives were added to the guard and parser fixture. The exact current-main unit blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b` and PR #101 candidate unit blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187` contain neither directive at recheck; this is a regression-guard expansion, not an observed current activation. Official reference: https://www.freedesktop.org/software/systemd/man/257/systemd.unit.html

Artifacts:

- Test source SHA-256: `b56717ce6ed59d54fe7a81f3751ed15a970a4ec24074c2adfffbe0df86172f26`; Git blob: `12efbde64fcb32593793d9d7d1248431b1a0ebb9`.
- Test log SHA-256: `0faaff9081c39003f6b56f84b1561db73d4d8c362a6e13648db1a079a29adae3`; Git blob: `83e27017e489859a42f3cf1fbbd7959977ea9e79`.

## Additional tracked-tree evidence

- Inventory artifact: `tracked_tree_inventory.txt`, Git blob `4f70c00ab51349afc912e57414838946bcfa4000`, SHA-256 `f5cc47de1d13590ac3fcf79898a5961376454fbe5eaf12aaf80fa4d63477d136`.
- Main HEAD at final recheck: `145d75fae0bf186dba8513878f3a77cf1e903da2`. The evidence branch remains based on `e8239282b9079ddfd8e842b8fc21d8a1805751b3`; final branch HEAD `c1ecc66d2819cd9ced98606b9e650e486f3ed89c` is 4 commits ahead / 5 behind current main. No rebase or merge was performed.

## Challenge, limits and decision

The known PR #101 list-valued bypass was reused from its existing receipt, not rerun. The new fixture covers the missing list-member and line-continuation cases. This does not constitute a complete systemd parser, a product test, an independent review, or proof that no other activation path exists. The guard is scoped to the six unit-level activation directives above. A complete tracked-tree scan at main `145d75fae0bf186dba8513878f3a77cf1e903da2` (tree `60a31ca54448c959b82eb46f2a3efa9147de98dc`, 1029 entries, not truncated) found zero symlinks, zero `.wants/`/`.requires/` paths, and zero `.service.d/`/`.timer.d/` drop-in paths; the only tracked deployment units are the pinned service and timer above. Oracle's filesystem, generator output, untracked files, external configuration, and live host state remain outside the scan and `UNKNOWN`. Oracle host state remains `UNKNOWN`.

No PR branch, `main`, runtime, Oracle, Quant, service, process, permission, token, secret, quota, STOP, deployment, installation, activation, or cost was changed. No new access was used.

Decision: `PASS_SCOPE_M01_SYSTEMD_LIST_POLICY_FIXTURE` only. Keep PR #101 unchanged and DRAFT/PARKED. Do not install, activate, rebase, or merge it from this lot. The next code-level step is to transplant the regression guard into the PR-owned DEV branch under the applicable single-writer boundary, then obtain a distinct review; Oracle runtime admission remains separate and PARKED.
