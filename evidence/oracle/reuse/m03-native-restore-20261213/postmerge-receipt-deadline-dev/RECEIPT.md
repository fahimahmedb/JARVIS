# M03 DEV — exact authority receipt at post-merge M04 transport deadline

2026-12-14. Main observed 3eba13a59c612eee0b14665161870ad2b6ba52d9, M04 transport now d1996d6c76e9366dd77b43d192ac7f2497d992ca vs previous actual composed witness 468d24a94b6ed141948de29dc3d2732db7948b17 (#7706356949 / M04 receipt 2ca00534e8b1b44adb405d4084a4a6bc73869ca7). Delta adds two deadline checks after child exit and final guard. REUSE exact V2 and strict owner-receipt callback; new test targets these new boundaries, not replay of inode replacement/in-flight kill.

Actual local process PID2380, Python3.13.5, SQLite3.46.1, psutil7.2.2, six exact inputs rehashed before run. Seven scenarios: both versions nominal return, old post-wait and post-parse accept a late reply even with a valid native synthetic receipt, current post-wait refuses GH_GET_TIMEOUT before parse and current post-parse refuses GH_GET_TIMEOUT after final guard. Current terminal receipt at post-parse refuses GH_CONTROLLER_REVOKED, restoring synthetic receipt does not reopen transport or spawn another child. Real local GET children (7) exit0 and stdout closed, 3 identity children per scenario reaped, scratch fixtures absent. Actual monotonic elapsed and actual delayed callback (2.1 s), 2 s GET timeout, claim 120 s. Valid receipt can outlive transport deadline; no authorization inferred. No network, real token, model, actual M04 controller/native runtime, independently admitted UID or real project. Parser/Popen wrappers mark phases, actual results preserved; delay/revocation intentionally injected in synthetic callback. STOP/reconciled fixture booleans. Board SQLite bytes unchanged, owner bytes unchanged except explicit fixture terminal/restore scenario; no WAL/SHM. One call charged in every case, no refund claimed.

Terminal marker 7/7 and PROCESS_EXIT=0 observed, tool execution envelope separately reported status1; subsequent read-only log and hashes rechecked. This discrepancy is retained; no rerun. NO_CHANGE_REQUIRED for current transport in tested scope.

Archive proof.json.gz.b64 blob bb5e2f4fa11df769adc71e3ec74f13f03b47528b (11817 bytes), gzip/base64 JSON mapping exact text files. Pins:
- gh_original.py 0b04a022b1c793771a32a2665a1fc887c488510c (exact class excerpt from 468d24a...)
- gh_current.py 0b9a60f3095de22329c463338c4fff41d3f774f6 (exact class excerpt from d1996d...)
- gh_helpers.py 19a13e4187991ee07bc33861507d851f41211cd0 (exact concatenated helper excerpts from current github_document.py, core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601, model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4)
- owner_receipt_read_dev.py 4cc354e13887c030813426251b69c5158afa4e80
- native_bound_read_guard_v2_dev.py 12f113cfd7aa3d6e563eb3f501aa8be093c040c9
- native_admissions.sql 24fc7ecb94ed238ce9f4f8662084f736e009555a
- test_receipt_deadline.py 12d16b80653d26b26b1df798561108a97b7b0b0e
- terminal.log 2e494e887abc83f2619ddcb26d7c9436d8b54e41

Reproduce in private disposable Linux scratch with psutil already available: decode archive via gzip.decompress(base64.b64decode(...)), parse JSON and write only the listed filenames; python -I -B test_receipt_deadline.py. All six source pins checked in script. No source modifications in M03 or M04 runtime. R4 remains frozen; independent admitted controller, protected owner DB/WAL and credential delivery remain unproved. No activation, cost or privilege changes.
