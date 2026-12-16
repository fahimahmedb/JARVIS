# M03 — maintained core scope regression (isolated synthetic DEV)

- Subject: 5265c8c3e520ba7b9d5639aeebe05503b97afee4 (candidate, not main).
- Exact source blobs verified locally: jarvis/__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51; jarvis/core.py 8d94f837c7c40f39e9478fda6715012883c5c6fe; tests/test_core.py fccd5edd90bbccb9e13f99ae159a18be4faf4953.
- Execution: Python 3.13.5, SQLite 3.46.1, Linux x86_64; isolated scratch, clean environment, synthetic fixtures only. Selected all eight maintained test_scope_for_lease_* methods via unittest loader, asserted count eight, ran with timeout 30s and Python -I -S -B.
- Result: 8/8 PASS, exit 0, 0.211s, zero fixture temp entries remaining.
- Challenge cases actually tested: completion, expiry, live project drift, typed scope snapshot, malformed input, mutated project/wrong grant, persistent revocation after synthetic global and project stop/resume.
- Terminal: core-scope-terminal.log, git blob 1b15189c4a306a1d9f26bc7826dffae2c4cc2d41, SHA256 48827091bad74a4e2a142edc15fe0cf7c6f5d00635d3fb63aa9320da51f13626; remote blob verified.
- Verdict: PASS_M03_MAINTAINED_CORE_SCOPE_SYNTHETIC_8_OF_8. This is maintained-test evidence, not a replay of the previously accepted producer source-slice evidence.
- No shared product code, real STOP, service, authority, Oracle runtime, Quant or real project touched. No full package test, native runtime, integration, promotion or activation demonstrated.
- Prior relay evidence: 6a48f9350745309c17569a0b87ec6d68f897f991; main observed ac0f098d81e931ec647296857dd318aac7a87965. Old chat physical cessation UNKNOWN; no exclusive authorship claimed.
- Next: reconcile candidate with PR99 under established ownership, incorporate the one-line test fixture correction, verify full corrected suite and actual callsite before any integration. Existing STOP/PARK/BLOCK retained.
