# M01 — restitution I/O positive multi-invocation (16/12/2026)

Decision: PASS_SCOPE_M01_POSITIVE_INTERLEAVING / NO_CHANGE_REQUIRED_CANDIDATE_IN_TESTED_SCOPE / PARK_FORMAL_REVIEW_AND_INTEGRATION.

## Subject and novelty

Main observed ac0f098d81e931ec647296857dd318aac7a87965. PR85 OPEN/DRAFT head 94a54c304fdd51b147c1aa514e17bd773e360edd; exact source tools/m01_resource_report.py blob c11ad46e069f4a86eb1503bdb037d0ad9f0396b2, local SHA-256 59b2e0de07d9755e802f79b8da9c5a20bc97f4a51c1431bae4738a58c0ad625a. Existing seven author tests and prior Transverse continuity review (#7720677673) reused, not counted or rerun. New positive integration witness exercises all C(6,3)=20 order-preserving interleavings of two three-sample invocations, same unit name, distinct invocation IDs/inodes, two I/O devices with changed listing order, mixed legacy/current row schemas, CPU/swap/events, full versus latest window and default/extended JSON + extended Markdown. Only valid synthetic rows; no exploitation, real host or service.

## Actual execution

Private local Linux scratch, CPython 3.13.5. Initial source reconstruction Git SHA mismatch rejected before any execution, corrected and rehashed to exact source pin. First over-expensive attempt (60 CLI subprocesses, 20 s tool limit) timed out with empty log and no remaining matching harness process; no pass counted. Revised harness ran all 20 permutations in-process and 3 real CLI invocations for alternating A/B rows. First completed result 20/20; then self-challenge found equal total write values in both groups and missing explicit distinct identity assertion. Strengthened only the harness, not product code: A total writes 19 MiB, B 23 MiB; assert both IDs occur in JSON and Markdown. Final execution with pipefail: 20/20 permutations, 3 CLI exits 0, qualified=false, no new host metrics. The initial completed witness remains in branch history and is not added to final count.

Independent arithmetic: A full window 5 s, CPU 3 s, read 15 MiB/write 19 MiB; latest window 3 s, CPU 2.5 s, read 8 MiB/write 11 MiB. B full window 3 s, CPU 1 s, read 8 MiB/write 23 MiB; latest window 2 s, CPU 0.5 s, read 6 MiB/write 21 MiB. Per-invocation peak 70/50 MiB, sampled swap max 3/7 MiB, memory events 2/0. These are fixtures, not performance or stability measurements.

## Reproduce and primary proof

Place exact PR85 source as report.py next to positive_interleaving.py in private scratch; verify Git blob pin. Run python -I -B -u positive_interleaving.py. Final reproducer blob a3f94e17a39da4a3faa81a429e01359ad80db95d, SHA-256 ea482cf2df77bae3ea9d2e7c4bb3c748831197390e4e7302c3bd34eb7adb1258. Final TEST.log blob 8aaed5883bad193fdf287ae7c369dfa93c7b1cb5, SHA-256 73e6e4cf7aad49730b431fb7ed8fcd73074dab5313d29879c02101a8ee28f665. V1 evidence preserved by commits 7c56c56b24713df511fdce0d1adb7205d3c898ba and 8a36aad13dac13c815eb7b09d4f52a5274da3052.

No product change, no PR85 branch edit, no merge, activation, self-approval, model, host, permission change, STOP lift or additional expenditure. Evidence-only branch. Physical prior chat cessation UNKNOWN; scratch independent. Scope only the positive composition tested, no general qualification or formal distinct review claimed. Next: preserve evidence for eventual PR85 review, do not promote.
