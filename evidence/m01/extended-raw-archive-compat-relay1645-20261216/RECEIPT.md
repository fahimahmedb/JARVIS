# M01 — extended raw archive compatibility, 16 December 2026

Decision: PASS_SCOPE_M01_EXTENDED_RAW_ARCHIVE_COMPATIBILITY / NO_CHANGE_REQUIRED_IN_TESTED_REPORT_SCOPE / PARK_ADMISSIBLE_MISSION_CONSUMPTION.

Exact subject: PR123 draft HEAD 6734ef9ec63df09d0cc42acb7802fc6a1aefe58f, parent of evidence-only branch; main reference ac0f098d81e931ec647296857dd318aac7a87965. The prior 82-method suite was not replayed. Prior PR85 tested a 25-row projected corpus; this lot instead consumes the raw 25-observation composition with all fields and schemas. The raw 19-observation result is separately recorded in #7776706519. Do not sum 19 and 25 as independent measurements.

## Executed

The prewritten [witness](verify_extended_archive.py), commit bff0b03f7b24c10fb7893954efa07775890307ff, blob c6a50cfb5078269060bee482aeb6d22a8103272f, was fetched at that exact commit, rehashed as Git bytes and executed on MacBook-Air.lan with Python -I -B in a fresh private tempfile scratch, PID 23459. The nine input file Git pins are in PINS and were recalculated before writing, then again by the witness. Six local CLI subprocesses, each bounded to 15 s, outer 45 s, minimal environment. No tool/runtime/network call by witness or product CLI. [Terminal transcription](TERMINAL.log) blob db26b3d6369e3445affb69ec409b2228bfae4ca6, published at 83601a57c74399c0d90f0999a8ffbf60b7dbe49d, verified byte-for-byte against the submitted transcription (not a signed remote log).

Composition: original JSONL plus six snapshots named in PINS, original record bytes, trailing whitespace removed only on separate snapshots, sorted by monotonic timestamp; 72352 bytes, computed Git blob db2ed3c591fee38b6ec5bed1ce2cb0cc2cbde77b exactly matches prior receipt 76a569c7a1df59a1feb3d035f33e34320153a0ce. Not committed as a duplicate corpus.

Results: six CLI exit0, no stderr; default JSON and Markdown equal byte for byte between baseline and candidate; extended JSON removing only write_bytes equals baseline structurally. All 9 groups match prior independent expected values in f37b4245af820cceae8f83b793f4dfeb3b65d855 and new direct arithmetic over raw adjacent device counters. Five measured windows, four singleton groups both intervals null and Markdown UNKNOWN, qualified=false. Compact new midpoint preserves total write 14454784 B but last interval write 4096 B; cold added earlier snapshot gives observed write 23425024 B over 15.334423463 s, not whole mission. WITNESS_EXIT 0; CLEANUP True.

## Reproduction and limits

In private scratch, place exact baseline and candidate report scripts from respective refs, archive.jsonl from evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl, six snapshots from evidence/oracle/reuse/m02-dedicated-model-20261213/, and exact witness. Run python3 -I -B verify_extended_archive.py. The independent expectations are frozen in the witness. No product mutation, no model, Oracle, Quant, runtime, permission or credential access, no STOP change, no new measurement or performance claim, no activation, no review independence claim. No new cost incurred. Native consumer, T-CU03, C2, shared effects and qualification still PARK/STOP as applicable. Next: consume these exact scoped receipts in independent review of PR123; no rerun of historical missions or merge implied.
