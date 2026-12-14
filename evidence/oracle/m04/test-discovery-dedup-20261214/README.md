# M04 — test discovery deduplication (DEV only)

Base: 203657d7c769219499f4aca219853af16b1b6bd2. Scope: test imports/fixture references only, no product changes. README documents unittest discover. Four modules import TestCase classes at module scope for fixture construction: GitHubReaderTests (7 methods, four imports = 28 repeated entries) and ControllerTests (4 methods, one alias = 4 repeated entries). Preserve EnabledReaderRegression (7 intentionally inherited tests with distinct IDs), function-local imports, skips, assertions and method bodies. 33 non-M04 test files scanned for impacted imports/references: zero matches. Four full pinned blobs transformed with exact single-match replacements; reverse transformation equals original content, 10 lines replaced.

## Executed structural witness

Local isolated Python 3.13.5, PID 528. Real stdlib unittest discovery over projected declarations from 14 pinned M04 test modules; bodies are pass, no product imports or functional tests. 140 entries/108 unique -> 108/108, same ID set, seven inherited cache IDs, fixture class identity 5/5 in each mode. Native opt-in skips remain in projection. 32 redundant discovery entries removed; no runtime saving measured. No actual full-module discovery or functional qualification claimed. Script printed PROCESS_EXIT=0; outer container wrapper returned status 1 (discrepancy UNKNOWN); separate read-only file/log hash recheck succeeded. Earlier subset witness not counted.

Source manifest independently reconstructed from remote full blobs and compared to local witness manifest: exact Git blob 922028675abbca449a2648c3e4ae8f17fec8a6fb, SHA256 7901d7ff6c7ec3b805906ee48e833b6ed05062dc9697b8561a7e5ac6945ec095.
Raw terminal.log blob 3300d5f180fb267fb7bc36eab2b752b3bcf6134a.
Archived exact executed discovery.py: archive blob ee41ba1465b6df48e0c5dfb6235120d18ccd04b8; decompressed script Git blob e58d45f7704ed72780d91ece9e1301cf08d6191f. Decode to private scratch with base64 -d then gzip -d; verify git hash-object; run python -I -B discovery.py with private HOME/TMPDIR. Do not equate projected discovery with real-module discovery. No native model, host, or project access.

## Candidate pins
- test_m04_controller.py d70797bbc0cbf5c762fbf391c5c28ff3f4c29da4 -> 43f6e9932978bd11615ab3aac63110edcd11d27c
- test_m04_projection_controller.py 44e6845686658ba8e4eed47bfa3ff448e106f386 -> c866f6f65bff21f01abed3d7513b81d9db1de047
- test_m04_mission_budget.py ffd2b8bbd524d41ecb3c7d56e77cfd974189c01d -> d121edabb9377af46eea9ad3a157428781b7ae31
- test_m04_cache_size_recovery.py fa3655e9b9fed435d1c5746189cd09b61b9dd347 -> 21013b2d8c70711ef943dba0432f8eaf2670b358

Next: independent review of exact candidate; actual full-module discovery and any appropriate focused functional checks in an admitted environment before promotion. T04 remains BLOCK_REAL_M04_ADMISSION, T03 NON_EXECUTED. No changes to permissions, costs or runtime.
