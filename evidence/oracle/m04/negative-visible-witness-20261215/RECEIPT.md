# M04 — PASS_SCOPE_M04_NEGATIVE_VISIBLE_LF_WITNESS_DEV_ONLY

15 December 2026, claim #7720445199; follows terminal #7720397322. Main at start and pre-publication d8e3a3b80f979d3db49741bd7862a57bf6addaab, tree df0db7b1ffa833ecec28571168b794c8f85cc290. New distinct isolated defect, not PR76 replay. Physical state of other chats UNKNOWN, no same-subject M04 claim observed after ours. No host/model/real project/credential, deployment, authority, cost or shared runtime effects.

## Defect and minimal repair

A FIND_MANY projection can claim more omitted matching LF lines than exist before its first displayed match when other complete visible lines prove absence. Example raw fixture ALT, Q, Q, Q: original producer returns three Q hits, omitted=0. Inflating only matching_lines/omitted to 4/1 retains all true excerpts and identity, but the omitted hit could only be on line 1, whose full ALT witness excludes Q. Original checker accepts this contradiction. This is projection consistency, not source authentication. Reuse existing cross-checked contiguous runs and known LF-line ends. Deduplicate complete visible lines, subtract only proven nonmatching lines before earliest displayed hit from the omission capacity. No change to PAGE branch, producer, grants, literal semantics or old guards. Incomplete lines, unknown gaps and suffixes remain unknown; a shape-accepted forged count is not evidence of authenticity.

Original full bridge e77afaed5b0722eb708af82a577d1851cda19d8b, memory 74fe8113f3512d58450d3342d33ed8cdaebd8d56. JS Git SHA1 verified abc/empty blob and both full source blobs. Local extracted byte ranges independently Git-rehashed: bridge from def _request through before two newlines + @contextmanager, 15444 bytes, 366a58a6dd2d074da4f32b67d587ecc528786eee; memory from HEX40= through before two newlines + @dataclass(frozen=True) then class SourceTask, 8677 bytes, b08373b924a8c9df3344c4aa0a94efa91c2038de. Local exact candidate fragment db06a8885c1979fbb3a8546956822259f77296f3; full candidate 6ce90bdf140139ae520e67be1b0a73e5fc0a256c, +11 lines only, reconstructed from exact main full source with two unique anchors and fragment pin checked. New repository test 95e1d83d781a18cdde2d98a42b84206ab11939fa.

## Executed

Linux x86_64 local chat container, Python 3.13.5, private 0700 scratch. Real extracted producer and checker functions, exact memory page/coverage/search code; core Refusal/digest/constants copied, package facades in unittest wrapper. Not full-module imports, native registry, AIAgent, runtime, real admission or independent reviewer.
- PID425 red exit1 as designed, 28/28 false acceptances from eight fixture forms and query permutations, with true producer rows and independent raw LF/byte oracle. PID461 green exit0: same 28 contradictory projections refused, paired nominal accepted, 26 unknown/dedup controls, 240 seeded nominal profiles (146 multipage, 23 empty hit sets), six single FIND/INDEX controls; postpins exact.
- Repository regression file exercised against exact extracted arms, PID490 exit1 (3 methods, 28 expected subtest failures, no errors), PID500 exit0 (3/3, no errors, 0.155s). Overlapping campaign with probe, do not add counts or claim full repo suite. All four PIDs absent on post-run ps.

Challenge: union of touching/overlapping excerpts may prove complete lines even without a single untruncated excerpt; unknown gaps/prefixes/suffixes, exact-240 ambiguous end, duplicated witnesses, and negative lines outside omission prefix must not shrink capacity incorrectly. Nominal true producer rows exercised with independent LF-line oracle, Unicode CR/U+2028, trailing LF and multipage. This is necessary consistency only; no universal guarantee of authenticity or exhaustive mutation coverage.

## Reproduction and raw evidence

repro.json.gz.b64 blob f62b04962e425b4357cda2d07c7505e466feb8ed, 8321 bytes including LF, gzip SHA256 6f00a274d114414f490dd1c3584884e2573ea269bd0406a96efa6d21c2008882. Seven members decompressed and compared locally; no source duplication in archive. Decode base64, gzip and JSON into private scratch, only listed names. Reconstruct bridge.part and memory.part from exact main source ranges above, candidate.part from same bridge range in candidate. Verify Git pins before execution. probe.py red/green and run_regression.py red/green reproduce scoped extraction test; tests/test_m04_negative_witness.py is the actual repository test for later full-module review. Historical raw red/green logs preserved, not re-execution instructions for an already completed lot.

Member Git SHA1:
- probe.py 2c03c9c620090697918576ec63736dc25dde848b
- test_m04_negative_witness.py 95e1d83d781a18cdde2d98a42b84206ab11939fa
- run_regression.py ef9cdabf0a0d9212c8771917d499cac8cb28ef53
- red.log 1720fa43be25e0d79f36b6285b3dd9a900618574
- green.log 22cd218d3eb55cd8522ca2c855f2aa84ee8fbcf0
- regression-red.log 6f84ec079b1a441ef9850b0472f64c31db5f3af5
- regression-green.log 333d431bd692b677f2e6887de98c9488726966ac

Decision: REPAIR candidate DEV; draft only, review distinct required before integration. T04 BLOCK_REAL_M04_ADMISSION/T03 NON_EXECUTED unchanged. No promotion or activation.
