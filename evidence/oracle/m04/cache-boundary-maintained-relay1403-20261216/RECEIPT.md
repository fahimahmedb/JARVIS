# M04 — maintained tree-cache boundaries on composed candidate (DEV_SYNTHETIC)

Date: 16 December 2026, relay 14:03 CET. PASS_SCOPE_M04_MAINTAINED_CACHE_BOUNDARIES_10_OF_10 / NO_CHANGE_REQUIRED / PARK_NATIVE_AND_SHARED_INTEGRATION.

## Reconciliation and non-duplication

Main observed ac0f098d81e931ec647296857dd318aac7a87965; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Exact predecessor 6660ed4630c2c41d192d300ce190b7d3904b62b7, candidate aa9efd3e03d226e6ff78ee88270ecd0d8b41492b. Compare candidate -> predecessor: 20 ahead / 0 behind, only three non-evidence paths (test_m04_projection_controller.py, test_m04_mission_budget.py, test_m04_controller_size_recovery.py). Transverse #7771310919 already reviewed these three changes and 38 distinct logged methods (same GitHub principal, no formal independent approval). Six exact final blobs re-read and matched the review: product reader 2f217d42895268b0c5db85541fe0c1342349d387, controller b0c5134c6f6ba021173e894953e874b3056a29ab, binder c23e7d688a330862a7617a2e52765e6b1a83c19a; test projection a98b2df4a4f84367f0e97fc4d358eeb48ceea913, budget 7c2f522dad29ba7aa74f07b54816f2c66f6ae93c, recovery 65605da29e03648c6dc5775c210325faf962ce31. Compare b711a1e058d23dd4bea56aad767bfe472f56ce06 -> 6660ed4: 2 ahead / 0 behind, exclusively evidence. Reuse 53 distinct methods from prior receipts without replay. Main binder vs candidate differs only in registration ownership/CAS logic, not the projection algorithm. M06 CAS receipt 2101663bb80de57fbfdabaffd86a992ddd7ced3f matches candidate binder, no native execution or exclusive-scope proof implied.

## Executed

Mac optional authorized resource, new private scratch, Darwin 21.6.0 x86_64, CPython 3.13.7. Seven exact blobs fetched in base64, strict decoding (whitespace removed), Git SHA-1 verified 7/7; see materialize.py and pin.log. Test test_m04_transport_boundaries.py blob 9403c5426c54dcf934203cf04a8487764fc3e7a4 was previously executed on historical PR34 reader d1996d6c76e9366dd77b43d192ac7f2497d992ca (#7708824779), not the changed reader 2f217d4. This lot tests only CacheTests on the latter, not inherited EnabledReaderRegression or GuardTests. Tree cache enabled, document cache default off: confirms retained independent tree-cache semantics, not qualification of native transport/document-cache path.

Command: env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=<scratch>/home TMPDIR=<scratch>/tmp LANG=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 /usr/local/bin/python3 -I -S -B run_cache_boundary.py. PID 7918; wrapper exit 0 observed, 7.57s; interpreter 10 methods in 7.184s, 0 failures/errors/skips. Python audit guard allowed 277 local fixture Git invocations restricted to tmp, hooks disabled, protocol.allow=never and allowed local verbs; zero blocked, no gh or socket event. Guard is scoped to this test, not an OS sandbox. Counterexamples tested: invalid cache configuration, forged tree not retained, mutable response cannot corrupt immutable cached tree, wrong grant with zero GET, pre/post HEAD drift, corrupted blob still rejected, FIFO/oversize bounds, 8 concurrent reads and exact projection. No changes to product/test source. No previous 53 methods replayed; 63 distinct passing methods across scoped executions, not a simultaneous 63-test run.

## Primary artifacts

- materialize.py: blob 3473ccb1161af55186e825e65c4769a89639892d, SHA-256 ff086b7899b309abc6314c524bd9adadf2a263bcf343c81f727d21616341a8b9.
- run_cache_boundary.py: blob d611565be448f8aba2adc1643d8abb280525a466, SHA-256 e782aba0cc5209422830e6ddf6b21c3b13bbc6a8d0af60a9a3d59d368e857ad6.
- pin.log: blob 7d87b2a9db838a8be5d36793eada8a93ae672e7c, SHA-256 0a53da3f1ef2818fdc72308499c23355dfc5a0e0e1441c1b4b354f7d7005dec4.
- terminal.log: blob aa60bd3f6fb1cbd28952247933fa6b34f076a8fa, SHA-256 882fb2ae05bae0716e16ac75857ca6e0a9dcf13f19685f8cc56b313f0df17dca.
All four remote blobs and UTF-8 bytes matched the local artifacts.

## Disposition

Physical cessation of predecessor UNKNOWN. No shared production effects, no main/ETAT, candidate source, PR, rebase/merge, true credentials, permissions, native runtime, Oracle/Quant, real project, service, cost, activation or STOP changed. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; BLOCK_M04_SOURCE_READER_COMPATIBILITY and BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE preserved. Native registry tests explicitly opt-in and not executed; M03 actual producer wiring remains its owner's responsibility. No promotion or formal independent review. Next independent DEV scope: remaining GuardTests only if exact candidate is not already covered, using synthetic process fixtures and no real credential/transport; otherwise reuse and PARK native until admitted.
