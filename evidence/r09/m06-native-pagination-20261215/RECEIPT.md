# R09 — M06 native pagination fast path (DEV-only candidate)

**PASS_SCOPE_R09_NATIVE_PAGINATION_REUSE_LOCAL_ONLY; REJECT_SKIP_SECOND_VERIFICATION.** New subject distinct from R09 FIND_MANY producers, T03 batch planning, wire-budget and R07 native parity. Old R09 activity observed on support/r09-query-batch-cost-20261215 (17fb8dde8ae1d5fb2f720e497d8db81cc7dcb96b, #7717519602); no cessation asserted and no write to its branch. M06 owner remains M06; PR28 f3b9d3bcf4ba602dfb82f75c698316796c927d8e draft/nonmerged. Main base 9a2d96a4353186d96521db0a35dd71fbed760723. No Oracle/Mac/Quant/model/project access, installation, new rights, activation or cost.

## Exact change

Existing tools/m06_l10_native_find_dev.py blob 52d2332263ca4b0aac3a0cb09a127d54f164f6f2 verifies all transferred pages, joins/encodes and rehashes/resegments to canonical native boundaries, then independently verifies pages again via inspect_transferred_receipt. Do not remove the last check: mutation between checks is detected by original but an intentionally unsafe substitute returning the first verified document accepts. Instead skip only the intermediate resegmentation when existing verified segments already match native geometry: each non-final segment is full 16384 bytes or has gap 1..3 and next first Unicode code point cannot fit. Empty/one-segment documents preserve existing result. Exact built-in strings required for digest and every segment text; otherwise use original full reconstruction. No cache, no change to grant, search, projection, citation, authority, guards, second verification or nonnative-page fallback. Candidate blob b378c99e4814f1982f9f681756fd27730f98653a.

Counterexample to first fast path: synthetic Python str subclass supplied with forged digest, baseline refuses FIND_RESULT_MISMATCH, first candidate accepts on FIND and FIND_MANY. This is an in-process object fixture, not evidence of runtime exploitability. Final candidate requires exact built-in digest string and retains original reconstruction fallback; both refuse the forged digest, and a content subclass with inconsistent encoding also falls back and refuses. No claim to fix general Python object trust or independent production qualification.

## Sources and execution

Seven full remote blobs recomputed Git SHA1 in JS; eight exact staged source units (3 full modules and 5 excerpts) matched locally. Main memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56 prefix before SourceTask = 9ab100019d32f19aef97d78bdc0605429102614b. core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 constants/functions/refusal excerpt 4aa437b78c0e96714e17b1f65ae4fcfcf0298a39. Full transferred receipt e494599e204e6dbd5f1a30ae8210a467f2412a6a; full citation consumer c6dad37397d7aa2853b3b05822baff6bb5d619f8. recovered_skill_guards.py 33bf7ffaeac5e7147f5584022d64919c3bed4c21 excerpts 40a64a1d5f395a6aff65e43663e2acbe3fa9a57e / 1a5e41917a6a503ed4fc959f29d2e36ef6af327a. Upstream citations sources.py e824ef56bb7b4092e82c80af9cac0c957abd2caf normalization/quote helper excerpt f0c52f6ea01d8d765b775b6c26e8122333139d2a. Exact Python producer/search, coverage, both M06 modules, receipt and quote matching logic executed. Explicit facades: unused GitMemory/strict_json and upstream loader returning exact extracted citation function (not testing manifest load or actual acquisition); trusted controller guard is deterministic fixture; no real runtime or transport. Reference remains frozen at exact base.

Python 3.13.5 x86_64 private local container. First PID433 exit1 from invalid synthetic partition; corrected fixture only, PID453 exit0 preliminary (not counted final). PID483 challenge RED: original refuses forged digest, first candidate accepts both routes. PID518 corrected challenge GREEN. Final PID529 exit0, benchmark criteria declared in script before measurements: nominal identical canonical output and refusal/guard counts; >=5% median gain on >=2 large profiles and no >10% median regression, local candidate decision only, no product acceptance change. Final actual tests: 160 deterministic geometry-oracle comparisons (canonical native segmentation vs verified arbitrary valid partition, independent of proposed predicate); 29 geometry/nominal/refusal cases including 0..3 byte gaps and nonnative pages; 16 revocation boundaries, 3 extra hash/projection refusals, 2 forged-digest and 1 forged-text refusals; unsafe-skip counterexample; 12 profile parity checks. Counts are subcases/comparisons, not independent test methods, and earlier runs are not counted. Nominal instrumented calls [resegment, first coverage, second coverage] baseline [1,1,1] vs final [0,1,1]. No deliberate mutation of real input.

## Final paired measurements

144 AB/BA timing pairs over 12 profiles, 12 per profile. Prepared input and result projection outside timing; full M06 verification and canonical receipt inside, synthetic guard. Medians ms (baseline -> candidate, improvement percent).

| Profile | Bytes | Queries | Baseline | Candidate | Gain |
|---|---:|---:|---:|---:|---:|
| ASCII | 16221 | 1 | 0.4009 | 0.3690 | 7.944% |
| ASCII | 16221 | 4 | 0.5884 | 0.5655 | 3.887% |
| ASCII | 262012 | 1 | 5.3816 | 5.0015 | 7.062% |
| ASCII | 262012 | 4 | 7.5671 | 7.1255 | 5.835% |
| ASCII | 999840 | 1 | 22.4712 | 20.6711 | 8.010% |
| ASCII | 999840 | 4 | 29.8078 | 28.7305 | 3.614% |
| UTF8 | 16223 | 1 | 0.3969 | 0.3404 | 14.232% |
| UTF8 | 16223 | 4 | 0.5998 | 0.5226 | 12.869% |
| UTF8 | 261923 | 1 | 5.8138 | 5.2342 | 9.968% |
| UTF8 | 261923 | 4 | 7.6272 | 6.8216 | 10.562% |
| UTF8 | 999923 | 1 | 24.0275 | 20.2471 | 15.734% |
| UTF8 | 999923 | 4 | 30.9970 | 28.2919 | 8.727% |

7/8 large profiles meet local 5% criterion, no median regression. Small absolute benefit (~0.02 to 3.78 ms); not mission throughput. Separate un-timed Python tracemalloc peaks (one execution/arm/profile, not RSS/cgroup): ASCII 1/4 queries 8135347->6130979 / 8142170->6137802 B (24.64/24.62%); UTF8 13227278->10621557 / 13236018->10630297 B (19.70/19.69%). No claim of statistical confidence, native mission latency, actual workload mix, physical RAM, human time or intellectual gain. No combination with R09 producer optimization executed; preserve frozen independent reference.

## Reproduce / artifacts

sources.json blob 268afeac12e379952915d1649dafa5ab47fe7268, exact JSON bytes locally and remotely; contains 13 relative scratch source/facade members. probe.json.gz.b64 blob 8689ee614d7f218a80b400e39aa59a35927fab21; gzip SHA256 87fd80482a681af5c6ed69e91e6d53d0572d2d70ee1ae03b151c3c1cb6a48f87. JSON has 9 members: final bench.py 7205199bff1d25dab525477d7d43d9a61a7860c0, pre-fix script 502ce10cbdc47246f8e2b8a433e4541e1da591b2, challenge.py 9fab280058dd30e4d42aa2f584b054324d3b3746, first.log 489776add566a6ce2d2c3861c6a079a6e674e427, second.log 06d5ec586e4a556f1f03e82f774f45d8d8194cb7, challenge-red.log dc38f6088611b7da7fa894b1126896b6d54da550, challenge-green.log 4bc74eff8aa4582c54212884135c5e437c0a8ef4, final.log 30eddda5165c8abb11843d94894cdffbfad447ce, timings.json 0b1ec08df925a62be08526c906cce54569ce8985. Final candidate generated from original by bench.py matches published product path byte for byte. Decode only these known files in private scratch, preserving original logs before running.

Example scratch reconstruction (not a production install; run from directory containing both evidence files):
```python
import base64, gzip, json, pathlib
p = pathlib.Path(".")
src = json.loads((p/"sources.json").read_text())
probe = json.loads(gzip.decompress(base64.b64decode((p/"probe.json.gz.b64").read_text())))
target = p/"scratch"
target.mkdir(mode=0o700, exist_ok=False)
for name, content in {**src, **probe}.items():
    rel = pathlib.PurePosixPath(name)
    assert not rel.is_absolute() and ".." not in rel.parts
    dst = target/name
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(content.encode("utf-8"))
```
In scratch, preserve archived timings.json before running python -B bench.py. For RED, temporarily use bench-pre-sha-fix.py as bench.py and run python -B challenge.py; restore final bench.py and run python -B challenge.py --corrected. Reproduction timing will vary. No external access required for scratch.

**Consumer:** M06 reviews the exact minimal diff, runs its full regression suite using its current branch and maintains independent producer reference. Only if adopted by M06, R07 can qualify native seam on admitted fixture and M01 can measure an actual admitted mission with existing instrumentation. No new gate, no full suite claim, no merge/activation; T03 NON_EXECUTED/T04 BLOCK, real workload improvement UNKNOWN. Reject removing second verification. PARK additional benchmark variants absent a workload-based decision.
