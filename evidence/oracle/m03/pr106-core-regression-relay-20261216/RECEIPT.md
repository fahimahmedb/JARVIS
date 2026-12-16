# M03 — maintained PR106 Core regression, isolated relay DEV

2026-12-16. Subject exact: PR106 OPEN/DRAFT, head 146085b8dd14e7615c3d11513d5d74e46ef8b8a1. Evidence base: main ac0f098d81e931ec647296857dd318aac7a87965.

## Verdict
- PASS_SCOPE_M03_PR106_MAINTAINED_CORE_REGRESSION_24_OF_24
- PARK_T7_FULL_ADOPTION_PENDING_LEASE_EXPIRY_AND_PROTECTED_EFFECT_RECONCILIATION
- NO_PROMOTION.

## Executed proof
The original T7 receipt blob 706c2e21c5f646a6e209badc9ec083a22ca3e6bb requests maintained test_core.py and records NON_EXECUTED for that suite. The reduced witness 5/5 is REUSE, not rerun. This is a separate candidate from the bridge 32/32, not a combination or shared code edit.

Authorized GitHub read connector retrieved the two exact files at PR106 HEAD; a line comparison with the already byte-verified bridge files allowed reconstruction of the exact PR106 bytes in a separate mode-0700 local scratch. Git blob hashes recomputed before execution, all matched:
- jarvis/__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51
- jarvis/core.py 4d34003bc6218bf993a6ebe2a93743733f6a1cf5
- tests/test_core.py 57cc43a41a8cb89f79dcac57ae86bfb9c5503cbe

CPython 3.13.5, SQLite 3.46.1, Linux x86_64; environment cleared, private HOME/TMPDIR, no site packages, bounded 60-second timeout. Exact maintained test file; 24/24 PASS, 0.617s, exit 0. Both changed quarantine tests pass: global/project STOP revokes the old lease, RESUME does not re-admit the ambiguous task, and the independent project remains serviceable. No remaining TMPDIR entries. All STOP and RESUME operations concern disposable synthetic SQLite fixtures, not a live STOP or native admission.

Terminal Git blob d5baf9d3383a74052765cab7a1b905ec1447a045; SHA-256 30ac01bcacb115eddc3050107d30fe98ae98e341552c35afc3d2bb42396354ec. Uploaded log re-fetched; Git blob and bytes match. Source SHA-256s in terminal.log.

## Challenge and limits
The existing expiry retry tests still PASS on this subject; they are legacy pure-fixture tests, not evidence that ambiguous protected effects can be safely replayed. T7 full adoption remains PARK. PR106 has no LeaseScope class (separate candidate), and the bridge's maintained test expects a new lease for the same task after synthetic project STOP/RESUME, whereas PR106 intentionally requires no new claim of an ambiguous task. This semantic overlap must be reconciled before combined tests; no combined run claimed here. Full package, protected-effect boundary, native M03/M04 cycle and distinct review remain unproved. No code change, rebase, merge, Oracle, Quant, runtime, real project, service, permissions, actual STOP, cost, deployment or activation. C2 STOP/NON_EXECUTED and other gates unchanged. Previous chat physical activity UNKNOWN. Next: preserve both receipts, reconcile candidate expectations on exact authorized DEV checkout and run combined maintained package before considering adoption; do not lower quarantine.
