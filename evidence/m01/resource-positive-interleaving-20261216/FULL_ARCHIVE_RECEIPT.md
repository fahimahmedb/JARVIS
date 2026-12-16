# M01 — full raw archive parity and I/O report (16/12/2026)

Decision: PASS_SCOPE_M01_FULL_ARCHIVE_DEFAULT_PARITY_AND_WRITE_IO / NO_CHANGE_REQUIRED_CANDIDATE_IN_TESTED_SCOPE / PARK_FORMAL_REVIEW_AND_INTEGRATION.

## Exact subject

- Baseline tools/m01_resource_report.py at main ac0f098d81e931ec647296857dd318aac7a87965: blob 1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2.
- Candidate PR85 HEAD 94a54c304fdd51b147c1aa514e17bd773e360edd: source blob c11ad46e069f4a86eb1503bdb037d0ad9f0396b2.
- Full historical raw archive evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl at 8092b34c36bc6dba00af5a477fbb4ddc69e1c353: blob ce22ad50dd12de6dc63dbd58715d82857f94c5cd, 54807 bytes, SHA-256 168d0077c16faee7017f7af9e4d0986163420041c55672807cbc9e0c6fefd7d0, 19 samples / 5 invocations.

New scope versus PR85 author projection: original archive bytes including all retained metrics and both historical/current schemas, not a reconstruction limited to selected fields. Prior tests and projected archive results not counted again. This is a new software compatibility test, not a new Oracle measurement.

## Actual execution

Local scratch Linux, CPython 3.13.5. Candidate previously exact. Baseline reconstructed by reverse patch of the exact PR85 source diff with patch --reverse --fuzz=0, Git SHA recomputed and matches. Raw ASCII archive transferred using temporary lossless LZ encoding; first local transcription failed integrity checks, no report executed on it; three compressed segments corrected, full archive Git hash and length verified before execution. No new archive copy committed, only evidence.

Independently calculated expected I/O by reading the remote raw JSONL in JavaScript: group by unit/InvocationID, parse each device's rbytes/wbytes with BigInt, require same nonempty device set and monotone known counters in adjacent observations, sum adjacent deltas for full window and take final adjacent pair for latest. This yielded the five literal tuples in full_archive.py. Python CLI then run six times (baseline/default JSON and Markdown, candidate/default JSON and Markdown, candidate/extended JSON and Markdown). All exits 0, no stderr. Default outputs byte-identical across baseline and candidate: JSON 5154 bytes SHA256 e9b5db552fd3f8bfde7447d541167123419ef6548a9fe6a6497c046d8614ba98; Markdown 3170 bytes SHA256 7abda02bb3dfcd329177bedc73b8cb4735832560f21204087c3007af79b56105. Extended JSON exact oracle for 5/5 full and latest read/write windows, all other fields equal default when removing only write_bytes; extended Markdown 9 columns, correct per-ID values. qualified=false preserved.

## Proof and replay

Place pinned baseline, candidate and original archive as baseline.py, report.py, archive.jsonl beside full_archive.py in private scratch. Run python -I -B -u full_archive.py. Reproducer Git blob 8fec5c433f009f8c804790fdd8da4d2ee9b1e897, SHA-256 27aff0b4fed6c068ffe78ca43a950885204e4fe8066dc89e0bc4ca50d78d1498. FULL_ARCHIVE.log Git blob b7f8b0256510df9587eae5e59fc722a18ab72b65, SHA-256 dc6a4e9c4a35154b6209948305048bffa675bea21ebdada6f85aba7cb41e7c81. Explicit terminal and pipefail observed.

No product change or promotion, no new model, host, Quant, project, secret, right, STOP, cost or service effect. Historical archive evidence only; not a current stability/performance finding. No formal independent reviewer approval claimed. PR85 remains draft. Next: preserve exact receipts for later admissible integration; no further duplicate projection or archive replay without material change.
