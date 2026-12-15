# M05 — R3 eight-case guard integration (DEV candidate only)

## Identity and scope

- Base M05 branch: `dev/m05-native-terminal-boundary-20261213` at `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Candidate branch: `dev/m05-r3-8case-guard-20261215`.
- Original R3 blob: `6828ebfb04aeaa357bd1e08354575e70d7af5675`.
- Updated R3 commit: `4f5c5abdfeae6c148620efd6134770c6a3de6fd2`.
- Updated R3 blob: `6d20b63e75e777bd022e15e0c85c5e78b065ce96`.
- Candidate DOM guard source: `41778bfca9af2c467028b92474080b5a47823b9b`.
- Current eight-test suite: `37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2`.
- Current M05 helper: `d450d8acffd4b3cc306b24f2d2bc6a281aeb682f`.

## Minimal correction

- R3 now pins the current M05 core `b98e569f635597d8f5cf5a63660de4f85ee58592`, helper `d450d8acffd4b3cc306b24f2d2bc6a281aeb682f`, view `62d7c3ea322e9371e814955e2ddcd2dfa2e29070`, and eight-case suite `37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2`.
- The embedded `DOM_TITLES` and `dom_report_ok` are now identical to the already-qualified candidate guard `41778bf...`.
- The success diagnostic is `8/8`.
- The `TEST_PASS` phase marker bytes are unchanged.
- No changes to the build wrapper, sandbox envelope, network policy, resource limits, phase sequence, or production source.

## Tests actually executed

A new integration test was run on the connected Oracle host as UID 1001 (`ubuntu`) in a unique private `/tmp` scratch directory. The test imported neither the R3 builder nor its side effects; it parsed and compiled the outer script and embedded runner without executing them.

- **15/15 integration tests passed**.
- Exact eight titles match the current suite.
- Candidate guard AST matches the embedded R3 guard.
- Current source pins and helper/test Git blob IDs match.
- Historical 3/3, partial 7/8, extra 9th, duplicate, wrong-file, multiple-file, wrong-count-type and failed-status reports are rejected.
- `PHASE_MARKER["test"]` bytes are unchanged.
- The scratch directory was removed by the test command's `finally` block.

Pre-commit host-reported UTC: `2026-12-15T15:43:42Z`. The host clock appeared approximately 27 minutes ahead of the conversation clock; this timestamp is not used to order project events.

Post-commit verification: the integration test was rerun against the exact files fetched from candidate branch HEAD `1de4d4e582e20e9bb10ccdd10abba1195493c5ff`. **15/15 tests passed again** (remote process PID `871100`, exit 0; host-reported UTC `2026-12-15T15:45:11Z`). The temporary directory was again removed by the command's `finally` block. Host clock remained ahead of the conversation clock; timestamps are not used to infer cross-system ordering.

## Not executed / blockers preserved

- R3 dependency phase, renderer build and native Vitest/React suite: **NOT EXECUTED**.
- Safari/WebKit, Simulator and physical iPhone: **NOT EXECUTED**.
- No source archive download, stock checkout access, stage, service launch, browser launch, install, deployment or activation.
- The current identity cannot use passwordless `sudo -n -u jarvis-qual`; protected `/var/lib/jarvis-qual` remains inaccessible. R3's root-only wrapper was not run.
- `BLOCK_M05_BUILD_AUTHORIZED_PATH` (#7698321540) and `BLOCK_LOCAL_BROWSER_POLICY` remain in force. No STOP is lifted.
- This branch is a DEV candidate only: no PR, independent review, merge, main update or `ETAT.md` update. It does not prove the protected stock tree currently contains the pins or that the native build succeeds.

## Next admissible step

After an actually authorized build path and access to the already-pinned local stock are available, stage the exact source inputs, verify all ten R3 pins, then execute R3 once and capture the native eight-test result. Keep reviewer separate from author.
