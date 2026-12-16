# M01 — addendum: keep stage callsite regression opt-in

PASS_SCOPE_STAGE_CALLSITE_OPT_IN_DISCOVERY / PARK_FULL_STAGE_AND_RUNTIME_ADMISSION.

Supersedes only the test path and invocation in RECEIPT.md, whose first execution remains valid historical evidence (commit 090c4d47fac9cf4e34948291ee1ca9f743b63d13). The separate refreshed repair candidate 0d489177807d0cc3b506c90a0b571313465620bb, exact script blob 65f17d19403439826d592f718d1c622aad336bb7, still pins an exact historical unittest count of 87. Avoid introducing extra default-discovered tests from this branch into any future historical composition; no threshold or historical gate altered. This is a packaging precaution, not proof the old count remains valid on current main.

Minimal correction: move byte-identical test from tests/test_oracle_stage_callsite_contract.py to tests/check_oracle_stage_callsite_contract.py (blob afd0f93f147eaecac6fab6490d0294d8caa3127d). Invoke explicitly: python3 tests/check_oracle_stage_callsite_contract.py -v.

Actual CPython 3.13.5 scratch: TestLoader default discovery counted 3 before rename, 0 after (scratch contains only this test, not the repository suite); explicit execution 3/3 PASS, exit0. Terminal opt-in.log blob 513af4e030069469cbc7dcebff65b06e1adec1a0, SHA256 d7dc546d89ddfc5348e7b40fdb1d3d831e5f6cfe7a9ee48e27192ec9c1829dd9; local and remote Git identities match. No runtime, shell source execution, exploit, claim, model, Oracle, Quant, project, permissions, service, STOP, cost or activation. No main/ETAT, repair candidate or other branch touched. No full discovery or full pipeline claim. Distinct review still due; old chat physical cessation UNKNOWN.
