# M04 — PR93 shebang guard transport-path regression addendum

Date: 2026-12-15. DEV_ONLY; no merge or admission.

- Candidate branch: `m04/gh-executable-integrity-20261215`
- Candidate HEAD before this addendum: `61bda074fea8d419d897b090d32f7e0ec1d86278`
- Branch HEAD after this addendum's evidence commits: `2535b37ae87360e8feaabba7c112205ff17b5071`
- Source blob: `d264b858568b4c0dbaf33493d14448618c43ab6b`
- Maintained test blob: `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`
- New transport regression log: `transport-regression.log`, blob `4ef67affe417312157853462da6b5918cad3b4e0`

A second targeted scratch run extended the earlier 4/4 guard regression with the full `GhReadOnlyGet.__call__` fragment. It used the exact current resolver, constructor, `_check_running` and `__call__` fragments, with only `Refusal`, `strict_json` and repository-validation stubs. The normal GET path patched `Popen` to return a synthetic `{}` response; it did not execute GH or contact GitHub.

Result: **5/5 PASS**, Python 3.13.5 / UID 0:
1. Foreign-owned shebang interpreter refused before spawn.
2. Normal GET path uses the pinned canonical native executable and passes only the synthetic token in the child environment.
3. Native executable accepted.
4. Safe native symlink canonicalized.
5. Existing nested foreign-owned symlink refusal preserved.

This verifies the candidate's fragment-level transport composition only. It is not a full checkout, not execution of the complete maintained test file, not a real GH CLI invocation, not network/credential qualification, and not independent review. PR93 remains OPEN/DRAFT. T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION. No real credential, network, project read, model, runtime, permission or STOP change.
