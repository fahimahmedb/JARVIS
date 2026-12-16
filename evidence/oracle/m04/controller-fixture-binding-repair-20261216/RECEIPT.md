# M04 DEV — controller fixture binding repair, 2026-12-16

Verdict: FINDING_M04_REQUIRED_SCOPE_FIXTURE_REGRESSION / PASS_SCOPE_SIGNATURE_AND_LITERAL_WITNESS / PARK_FULL_PACKAGE_AND_INTEGRATION.

Pinned subject: candidate 5ae667f920f9b87b2d24045b61520e4eb854ec7d, main observed 750e573d2d42a0fa229253eb722f3e03333820ee. Candidate source jarvis/m04_controller.py blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56 lines 16–17 requires m03_scope as a keyword-only argument; lines 35–37 enforce project equality before transport. DocumentGrant.project is its first field (jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56, lines 23–26). The shared reader fixture tests/test_m04_github_reader.py a9bc739cba5fba73f6582f46c9c63b0e000487d9 line 35 constructs DocumentGrant("synthetic-p", ...).

Findings on exact candidate sources:
- test_m04_controller_size_recovery.py b66ce0aeb447189bcefd4687157b1fb298709522 L30–32 calls the new signature without m03_scope; 3 maintained methods call that helper.
- test_m04_mission_budget.py d121edabb9377af46eea9ad3a157428781b7ae31 L94–96/106 constructs options without m03_scope; the 25-row mission test would fail argument binding before its checks.
- test_m04_controller.py 4aca563e93969bab07b9b9713072bf7b6648f237 L32 uses independent literal ["fixture-root","fixture"], which mismatches the reader grant project "synthetic-p". This also affects the inherited options in head_drift_latch and projection_controller. Predicted failure from exact source, not a full-suite result.

Correction: isolated test-only branch based on the candidate, no mutation to main or original candidate. Use independent literal ["fixture-root","synthetic-p"] in the three affected fixtures; do not derive scope from grant, default the required parameter, change production guards, or alter negative test values. New blobs:
- tests/test_m04_controller.py 357711f6773cada5f5a484919bb03e4f1174881f
- tests/test_m04_controller_size_recovery.py 0ab6f9ee4f658d631357bc888690640f3dcec368
- tests/test_m04_mission_budget.py 90d448bf8879b50d7727faf2662496fbe598ca80

Executed: CPython 3.13.5, isolated scratch, python3 -I -B witness.py (stdout captured with tee; exit 0). The witness uses the exact signature declaration with a deliberately empty body and exact fixture literals/argument names from the pinned sources. Three RED findings and three GREEN binding/equality checks, 6/6. This is a reduced Python signature/literal witness, not a full controller import, full package, native registry, real transport, actual STOP or qualification. No previous guard witness was replayed.
- witness.py Git blob 1b721c998d3aa832be325d09679dbcf0e0dc222f; SHA-256 713543f622af436fbd8eaa3e9092aac60cc94d82a84f3a89a15c6475c700230f.
- terminal.log Git blob 2c04940df15ddcadc663655af489843aa4179d29; SHA-256 0d036ec3535128b185bd606e1ba8af259cc0dd82a8a48ca2bbdec912c67550f9.

Limits: exact package checkout is not materialized in this environment; full maintained test methods NON_EXECUTED. A static binding fix does not prove subsequent fixture behavior or runtime. No independent reviewer claimed. No effect on credentials, permissions, native runtime, Oracle, Quant, real projects, costs, admission, STOP, PR or activation. T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; BLOCK_M04_SOURCE_READER_COMPATIBILITY preserved. Old chat activity UNKNOWN. Next: run maintained M04 regression on exact corrected candidate in a separately authorized local environment, then reconcile with original candidate and main; no integration on this witness alone.
