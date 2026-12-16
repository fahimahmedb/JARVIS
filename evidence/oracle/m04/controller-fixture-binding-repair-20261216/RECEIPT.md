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

## Addendum — bounded maintained caller inventory

Pinned subject 3aba8b9e25fdb3cfedb85c7fa37b76cffa4b9080. Read all 17 top-level jarvis Python modules and 26 tests/test_m04_*.py files; tree non-truncated. Static literal scan for guarded_document_controller / m04_controller. One all-at-once Code Mode batch hit the per-call tool limit and gave no completed inventory; smaller read-only batches completed all files at this same pinned subject. No rejected mutation or runtime operation replayed.

Five test files reference the controller, all explicitly accounted for: shared controller options with independent synthetic-p (6 call sites including negative variations); size recovery explicit synthetic-p (1 helper); mission budget explicit synthetic-p (1 call); head drift inherits corrected options (4 calls); projection controller inherits corrected options (1 call). Negative scope variants retained. No other literal caller in this bounded set. The only occurrence in the 17 product modules is the controller's definition; this is not proof of a runtime caller, dynamic dispatch absence, or cross-branch compatibility. No other test or product patch justified by this inventory: NO_CHANGE_REQUIRED_SCOPE_M04_MAINTAINED_CALLERS. Full-package and native tests remain NON_EXECUTED; integration PARK.

Exact tree manifest (path, blob SHA, literal reference):
- jarvis/__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51 NO_REF
- jarvis/__main__.py 2e24af83ac209bdfbdd5d7f806b087bcc80f272b NO_REF
- jarvis/core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 NO_REF
- jarvis/daemon.py e96c5e6f9fbbaab1dc9305a830b77d3122fa0169 NO_REF
- jarvis/dashboard.py f98d86959471532eaa6b1e2e0c7d3be8b6b719ce NO_REF
- jarvis/github_document.py 13b895e77c469aac565068a063cf4ee0d8c9cd27 NO_REF
- jarvis/hermes_document.py e77afaed5b0722eb708af82a577d1851cda19d8b NO_REF
- jarvis/m04_controller.py 77450c3f3bdbb204b610fe25c7c974a6814b2a56 REF
- jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56 NO_REF
- jarvis/model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4 NO_REF
- jarvis/model_transport.py 5f983cca66650e0220566db8828c92eacc3e0a54 NO_REF
- jarvis/oracle_wake.py 35da234b86bf998ad9cf39df48ac7fcfb01b1dd7 NO_REF
- jarvis/owner_document.py d799b845013d5b5e3c98d4a777f6da9523e5ee24 NO_REF
- jarvis/pilot.py 9f36c0d420620c9ff4ff3a883047d98063b44ff0 NO_REF
- jarvis/supervisor.py d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea NO_REF
- jarvis/tools.py a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7 NO_REF
- jarvis/worker.py faae855751db9840e679b4903907d3e3837439d1 NO_REF
- tests/test_m04_cache_size_recovery.py 21013b2d8c70711ef943dba0432f8eaf2670b358 NO_REF
- tests/test_m04_canonical_projection.py 1fbe1cf16a6ca64d41015095a631f39a77945e5f NO_REF
- tests/test_m04_common_page_cuts.py 1e1ce67272f5f4c80d08621a7796142bcee2204e NO_REF
- tests/test_m04_controller.py 357711f6773cada5f5a484919bb03e4f1174881f REF
- tests/test_m04_controller_size_recovery.py 0ab6f9ee4f658d631357bc888690640f3dcec368 REF
- tests/test_m04_cross_query.py d0ba2948bd1877676ec1603458a1e8e29b8aff84 NO_REF
- tests/test_m04_disjoint_coordinates.py 264ee8f0e79398ed0f7fce9f55dd3eb11ed1c6c2 NO_REF
- tests/test_m04_document_tool.py de963ed2a9525d4020b46e5a4b10545e8d083624 NO_REF
- tests/test_m04_find_intervals.py 2a3bef8ce6c2da93049decfc06003bc7dded8276 NO_REF
- tests/test_m04_find_semantics.py 3b9bf62bd8b67342c2de6b24ba72cfbe31dc6d13 NO_REF
- tests/test_m04_github_reader.py a9bc739cba5fba73f6582f46c9c63b0e000487d9 NO_REF
- tests/test_m04_head_drift_latch.py 98a717808ab0bd05e9416b3044074dfe0f35ab75 REF
- tests/test_m04_hermes_bridge.py 785bccd8ab07f1b32a02e734fdbcb377da75e7b5 NO_REF
- tests/test_m04_known_line_end.py c832a6d415426dfdd9b1b8a2df14a30d8a4afbc8 NO_REF
- tests/test_m04_literal_inclusion.py f9b020c6c0914debc9632f30a8ba8668ac88c7b6 NO_REF
- tests/test_m04_live_owner.py af91024a7d34d1575c4e4c9061585596451689e7 NO_REF
- tests/test_m04_mission_budget.py 90d448bf8879b50d7727faf2662496fbe598ca80 REF
- tests/test_m04_native_worker.py 322f2ad95006ffe884ec7ac3cac77f61269f422d NO_REF
- tests/test_m04_owner_document.py af06d721bf04eec34b2c72b150189f68d5e92118 NO_REF
- tests/test_m04_partial_visible_witness.py e283c96932224bc748d244c4c5974441a48b8bce NO_REF
- tests/test_m04_projection_controller.py c866f6f65bff21f01abed3d7513b81d9db1de047 REF
- tests/test_m04_projection_intervals.py d6301d65d0310e54c67234e71681c38c097324c6 NO_REF
- tests/test_m04_reader.py f2fbada5f9ddcddda149f4770b0a5101a1199188 NO_REF
- tests/test_m04_search_anchor.py 55da32e2f48924e899f906e80ad12bb11159938a NO_REF
- tests/test_m04_transport_boundaries.py 9403c5426c54dcf934203cf04a8487764fc3e7a4 NO_REF
- tests/test_m04_visible_witness.py 1001f84d9642bc53e16e964bd2cd9fdccf7eb1d7 NO_REF
