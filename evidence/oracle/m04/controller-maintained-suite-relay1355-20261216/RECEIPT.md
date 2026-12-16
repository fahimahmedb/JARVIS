# M04 — maintained controller suite — DEV_SYNTHETIC

Date: 16 December 2026, relay 13:55 CET. **PASS_SCOPE_M04_MAINTAINED_CONTROLLER_TESTS_4_OF_4 / NO_CHANGE_REQUIRED / PARK_NATIVE_AND_SHARED_INTEGRATION.**

## Exact subject and reused evidence

- Subject b711a1e058d23dd4bea56aad767bfe472f56ce06, product candidate aa9efd3e03d226e6ff78ee88270ecd0d8b41492b; predecessor evidence-only commit 04d3001eeb2f3a181df01feaeccf10ea10a7c32e. Main before publication ac0f098d81e931ec647296857dd318aac7a87965.
- Controller b0c5134c6f6ba021173e894953e874b3056a29ab, reader 2f217d42895268b0c5db85541fe0c1342349d387, binder c23e7d688a330862a7617a2e52765e6b1a83c19a. Two added test files pinned: tests/test_m04_controller.py 43f6e9932978bd11615ab3aac63110edcd11d27c and tests/test_m04_github_reader.py 2ef949d8ada1b226f8c357cbaad5feada4faac18. Reused the previous private scratch and nine prior pinned files; reverified all 11/11 using exact Git SHA-1 bytes, no tests replayed.
- Previous 49 distinct passing methods confirmed in the earlier receipts; recovery log lists 16 recovery/drift methods, not these four ControllerTests. This suite selects only ControllerTests, not GitHubReaderTests or imported tests. NativeDocumentTests explicitly opt-in and not executed.

## Actual execution

Mac authorized optional resource, Darwin 21.6.0 x86_64, CPython 3.13.7; env -i, scratch HOME/TMPDIR, no real token or application network. Python audit hook allows only local fixture Git operations under private tmp with protocol.allow=never and hooks disabled, plus the synthetic gh-synthetic executable inside tmp with literal synthetic-only token and fixture endpoint. Socket events and other parent process calls refused; this is a fixture guard, not an OS sandbox or proof about a live gh binary.
- Command: `env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=<scratch>/home TMPDIR=<scratch>/tmp LANG=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 python3 -I -S -B run_controller.py`.
- PID 6748, observed completed with exit code 0, wrapper 8.78 s; interpreter 4 tests in 8.181 s, 0 failures/errors/skips. Actual audited launches: 116 local Git, 14 synthetic gh, 0 blocked. The two nominal reads each use 7 synthetic children. No re-run of previous 49 methods.
- Markers: PASS_SHARED_LATCH_EXTERNAL_POLL; PASS_INVALID_UNKNOWN_GUARDS_ZERO_CHILDREN; PASS_SCOPE_NOMINAL_7_CHILDREN_AND_CLOSED_CALLBACKS; OBSERVED_UNLATCHED_COMPOSITION_REOPENS_AFTER_PRE_GET_REFUSAL; PASS_SHARED_LATCH_PRE_GET_ZERO_CHILDREN.
- Counterexample is the maintained synthetic comparison of the old unlatched path with candidate controller, not a live STOP bypass. Candidate correctly refuses further synthetic reads after observed revocation/close and no fallback. No product/test source edit.

## Primary artifacts

- [materialize_controller.py](materialize_controller.py) — blob `fd7317f32b256d7371a1f526407a67a1f9209425`, SHA-256 `f939d397d7dd7452c9e506e6c95ccd43b83a52017eaa2fa642e089e8b871d1d1`, 1031 bytes.
- [run_controller.py](run_controller.py) — blob `c1249314b1b8bd4a563446d447349f6b42357176`, SHA-256 `37c03878e736cb7d2874c2a9ac6134e491ab7d7f889bfaa45d4143c61e2247ff`, 2230 bytes.
- [controller-pin.log](controller-pin.log) — blob `0f4417410466e49c1ac9c850c31c17b765644018`, SHA-256 `9358bf6876027353aadf9edfa0efbab4135af288eb0da660fd632314ba00e9b4`, 857 bytes.
- [controller-terminal.log](controller-terminal.log) — blob `3439ba7042bf00fec3622128cc682401c2883af7`, SHA-256 `bf9f2f507c91a7524f73668c9f8f17b2df937601acd44eda2017547a4d7e1ec2`, 1241 bytes.

## Disposition

Cumulative 53 distinct passing methods across separately scoped executions (38 prior + 11 scope/claim + 4 controller). No combined 53-test run, complete checkout, independent review, actual M03 producer, native registry or real transport qualification claimed. No main/ETAT, PR, predecessor branch, product, permissions, service, STOP, cost, real access or activation changed. Old chat physical cessation UNKNOWN; no shared effects. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; BLOCK_M04_SOURCE_READER_COMPATIBILITY and BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE unchanged. Next: independent review of exact candidate and three fixture-only diffs; native registry test only on admitted pinned stock and scope, and M03 producer wiring by its owner. No promotion.
