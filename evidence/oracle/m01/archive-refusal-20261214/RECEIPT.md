# M01 — Archive refusal, DEV only

Base main 5b1db4442e9f2486b44f0ab748092fe17f40b017, source c198c22103adfdb67903a7bd4abc71cf41fb75c4, tests c83baffab87b00eae4728eaa320461a4cd89365f. Full local Git blob hashes checked. Contract docs/oracle/M01_PILOTE.md ec191520cdc9fe78ea1b914e678fa9a1ea0e63bf: exit 2 invalid/incomplete archive; exit 0 only calculable report; JSON and Markdown same results.

Actual counterexample, synthetic input: memory.peak numeric 10**400 -> Markdown exit 1 OverflowError, JSON exit 0 (1404 stdout bytes), whereas same digits as string -> both exit 2. cpu.stat numeric, io.stat object, memory.pressure list -> both exit 1 AttributeError. Invalid archive not consistently refused. No real archive corruption observed.

Minimal repair: preserve existing 20-digit decimal-string limit for integer representation (0 <= value < 10**20), not a new kernel/qualification threshold; reject non-string optional metric bodies explicitly; absent/null remains unknown. No change to calculation, event precedence or qualified=false.

Candidate source 060afb7a34132d1fc8ddb93ee057571846756f9e, test 66052cfd511e79adc2d871b12a34aacae2df122e. Python 3.13.5, isolated local scratch. RED: three new test methods, 9 subtest failures/6 errors, exit 1. GREEN: 27/27 methods, exit 0, including 10 actual malformed-input CLI subprocesses (5 cases x 2 formats), all exit 2, empty stdout, BLOCK_ARCHIVE stderr. Positive controls boundary 20 digits and missing/null optional metric. 24 previous methods retained. No native runtime test.

Composition with PR35 HEAD 2fa52b852d90cbe8614ca3084b58ff11ee37ef8b: local exact source composition 1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2, tests a25f1e9ad67d2a2d1c266e88cc1298041c7f9538. PR35 modifies only Markdown renderer and inserts its test ahead of test_legacy_and_current_same_invocation; this delta changes parser and adds three methods ahead of test_interval_deltas_not_totals. Both composed: 28/28 exit 0. Not a GitHub merge or independent review; count is overlapping regression executions, four new methods total across both PRs. Reconcile actual main after either merge. PR35 exact head preserved.

Terminal logs: terminal.json.gz.b64 blob 03d8fcc76afbec429e23dcdc96565fdee0e6dc8e, re-read exact. Decode base64 then gzip then JSON mapping names to base64 raw logs; git hash-object each decoded byte sequence. red.log ad91c1e15701103188ead3492219fe5aa20efb90; green.log bf85ff46e3006c31ecb0aeb7bb505e28910afff9; composition.log cf0880c4ab45c958b31170b2f0fdefdc3e27e5a1.

Commands (from isolated project root with exact files):
- RED baseline source + new tests: python -B -m unittest discover -s tests -p test_m01_resource_report.py -k test_unsigned_counter_representation_bound -k test_malformed_optional_metrics_refuse_archive -k test_cli_malformed_archive_refuses_both_formats -v
- GREEN candidate files and composition: python -B -m unittest discover -s tests -p test_m01_resource_report.py -v

PASS_SCOPE_M01_ARCHIVE_REFUSAL_DEV_ONLY; distinct review due. No change to main, ETAT, Oracle, real project, permissions, activation, costs, native admission, thresholds C2/R4. No duplicate acquisition of historic raw archive. No claim independent review.
