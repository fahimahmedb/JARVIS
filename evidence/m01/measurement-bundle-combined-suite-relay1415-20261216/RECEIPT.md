# M01 — combined maintained measurement suite (relay 14:15 CET, 2026-12-16)

Decision: `PASS_SCOPE_M01_MEASUREMENT_BUNDLE_COMBINED_SUITE_82_OF_82` / `NO_CHANGE_REQUIRED_IN_TESTED_SCOPE` / `PARK_DISTINCT_REVIEW_AND_MISSION_CONSUMPTION`.

## Exact subject and scope

Bundle `6afff11b7870c86a42c58d450e5527971849fa24`, tree `a35dc5095e6caf086e46de7bc5475fc02902e391`, original base main `ac0f098d81e931ec647296857dd318aac7a87965`. Original composition receipt blob `5578ad78ecc0d2816ae538e9c26251460653c93f`. Transverse parity reviews #7771784392 and #7771855254 already reported; not repeated. The selected combined suite is a distinct check of import resolution, discovery and maintained regression on all four candidates together, not a sum of historical test counts. No test of systemd, host scripts, exploit, production or other project.

Four sources (Git blob SHA-1, recalculated on bytes before write):
- tools/m01_context_accounting.py: 5c99007f563698e59205cdbd79e186a72dd911b0
- tools/m01_gguf_vocab_metadata.py: 8db9b2bc8caec50b134bd8c103072124d67049da
- tools/m01_mission_timing.py: 8c6cc54efe0aaed69736035fdfee5e7330042582
- tools/m01_resource_report.py: c11ad46e069f4a86eb1503bdb037d0ad9f0396b2

Eight maintained test modules (28 candidate + 54 historical methods, expected 82):
- tests/test_m01_gguf_vocab_metadata.py: 444b19d43212ce9307746e3bd8e2a93e135807d9 (6)
- tests/test_m01_short_projection.py: a0cbd621ce78246926eeb0f8c1f8fceccd8f1e48 (7)
- tests/test_m01_short_wire_timing.py: e76b47f8daef83aa045ffab053f9f323a2fcb76c (8)
- tests/test_m01_write_report.py: 515d3b243b7ec3bb880479e9fc387ef0f246e1f5 (7)
- tests/test_m01_accounting_cli.py: ca451ef66627219e5c4ae95f97a8e7156ef824c0 (5)
- tests/test_m01_context_accounting.py: 5b44783bb9f0979b87c897b41c87fa69b493d7c1 (8)
- tests/test_m01_mission_timing.py: c45628591064e47b35f2d343eb0da0c959a11f94 (13)
- tests/test_m01_resource_report.py: a25f1e9ad67d2a2d1c266e88cc1298041c7f9538 (28)

## Executed verification

MacBook-Air.lan, Python 3.13.7; scratch private created by tempfile.mkdtemp, four tools and eight test files fetched from pinned bundle using GitHub, no checkout of other project. Both preparation/runner processes finished; PID 10687 prepared eight exact files, PID 10723 added four exact files and ran tests in one isolated interpreter using -I -B. Each source and test hash computed as SHA1("blob "+len(bytes)+NUL+bytes) and compared with pinned SHA before writing. One intermediary API-side pin transcription typo (a1 vs a2 in resource-report test SHA) caused a fail-closed rejection before starting a runner. Correct pin re-read from same exact bundle; no attempted test counted as pass.

Execution: cwd private scratch, minimal child environment PATH=/usr/bin:/bin, HOME=scratch, TMPDIR=scratch/tmp, LC_ALL=C; Python -I -B; insert scratch at sys.path[0]; unittest.defaultTestLoader.discover(scratch/tests, pattern="test_m01*.py"). Pre-run expected discovery count 82 from eight maintained files; assert each of four imported tools resolves under scratch, then unittest.TextTestRunner(verbosity=2).run(suite). Child timeout 45s. No runtime/model/network calls by test tools; only local fixture CLI subprocesses. No claim of OS-level sandbox enforcement.

Challenge: a green result could come from stale modules or omitted tests. All 12 blob pins verified, four imports traced to scratch, all 82 discovered and run, no skip, count enforced by exit status. Terminal: 82 tests in 2.698s, 0 failures, 0 errors, 0 skipped, exit 0. CLEANUP True. Complete retained tool output (including 82 named methods) in [TERMINAL.log](TERMINAL.log), first published at `298df8ecc2e6d752ae00889a3b4dfad595a6780f`.

## Limits / next action

No product source, original bundle branch, original PR, main or ETAT changed by this lot. Evidence-only successor to the exact bundle. No model or tensors loaded, inference, benchmark, R09 run, Oracle command, Quant service, SSH, sudo, credential, permission, STOP, deployment, activation, merge or project access. No additional cost. No new historical measurement. No full repository suite, native context qualification, mission consumer, C2, T-CU03, useful 64k, performance, or independent approval asserted. Old physical chat cessation UNKNOWN; isolated scratch test has no shared integration effect. Oracle last listing OFFLINE; host state UNKNOWN.

Next: distinct review of this combined test receipt on exact subject and actual admissible mission consumer after native admission. Preserve all earlier PARK/BLOCK. No re-run of bootstrap, no rerun of historical standalone tests merely to count them, and no integration or promotion solely on this scoped result.
