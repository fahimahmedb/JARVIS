# R09 — coverage buffer reuse, paired local DEV experiment, 2026-12-15

**PASS_SCOPE_LOCAL_COVERAGE_ALLOCATION / CANDIDATE_CONSUMER_REVIEW_REQUIRED.** Exact proposed `jarvis/memory.py` blob 0f4fb2b94218ca2370032af8c37d0adb1894ea71 is saved as evidence, not product integration. Consumer M04/M06; independent review and complete admitted path measurement remain due. No change to grant, page schema, SHA1/SHA256/per-segment verification, two independent coverage calls, query semantics, STOP or policy. No runtime, project, model, cost or permission changes.

## Subject / collision

Base main 775832eda472762372c04ff0700d1add97de9d30, memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56 (full source Git SHA1 recomputed on connector), core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601: MAX_BYTES 1048576, digest exact hashlib.sha256(data).hexdigest(). M06 PR81 merged independently; verifier b378c99e4814f1982f9f681756fd27730f98653a and transfer e494599e204e6dbd5f1a30ae8210a467f2412a6a. Reused their requirement for both coverage checks; no timing replay. R09 #7719566316 markdown candidate, #7719579113 M05 scalar candidate and #7719698172 M04 cut candidate are different subjects; concurrent physical chat status UNKNOWN. M06 new review #7719701999 concerns markdown normalization only, not this change. Open PR24/28/20/27 file lists show no jarvis/memory.py change at precheck. No modification of consumer branch.

## Minimal change

Remove bytearray-to-bytes conversion and full concatenation of Git header+document in verify_document_pages only. Incrementally update SHA1 with the same header and already-owned raw bytearray; pass the same buffer to exact SHA256 digest. Do not retain data across calls. No skip of rehash or live checks. All original validation/exception conditions remain. Candidate excerpt 65fd5fbb38c2ff4e778965c8fe0e204cc54cdcca; original excerpt b08373b924a8c9df3344c4aa0a94efa91c2038de (8677 ASCII bytes, exact local Git SHA matches independently computed remote slice). Full candidate published separately under evidence, not replacing jarvis/memory.py. Exact test executes both excerpts (including grant, pin, page, verification and search); core Refusal/digest/SAFE_NAME/MAX_BYTES are explicit minimal facades of the exact definitions. No whole module import or independent reviewer claimed.

## Executed experiment

Python 3.13.5 Linux x86_64, private local scratch, PID492, python -I -B -u probe.py exit0. Two initial harness runs stopped at fixture size assertion before any timing observation: Unicode fixture repetitions 80659→80660, then append 4 ASCII bytes to long Unicode fixture. Both failure logs preserved, no threshold change, no failed attempt counted as success. 24 nominal fixture controls (empty, ASCII, NUL, CRLF, 1MiB, Unicode cuts, random, valid noncanonical geometry), 110 mutation/boundary variants (106 refused, 4 accepted by both incl equivalent mutation/tuple/legacy str subclass), all outputs/exception types/messages/causes matched baseline. Independent byte reconstruction and SHA1/SHA256 oracle on nominal controls, four search queries each. Includes tampered full document with recalculated segment hash, incorrect grant, wrong whole hash, bad offsets/count/UTF8, shape and scope. No claim of independent reviewer.

Five profiles x two modes x 24 AB/BA timing pairs = 240 pairs / 480 calls; separately 60 allocation pairs / 120 calls with GC and tracemalloc. Coverage = actual verify_document_pages. Composition = actual verify_document_pages + actual document_matches + second actual verify_document_pages with same pages; not complete native registry/receipt/guard/transport/model mission. Timing and allocation measured separately, input page preparation outside measured interval. Warm local wall clock, no RSS or cold/native claim.

| Profile | Mode | Median ms A→B | Median peak bytes A→B |
|---|---|---|---|
| 512B ASCII | coverage | 0.006455→0.006460 | 3039→2143 |
| 512B ASCII | composition | 0.0161695→0.015643 | 4312→3487 |
| 64KiB lines | coverage | 0.127572→0.1251485 | 214347→83356 |
| 64KiB lines | composition | 1.2140575→1.203847 | 361610→361562 |
| 1MiB ASCII | coverage | 2.2522495→2.093545 | 3171764→1090880 |
| 1MiB ASCII | composition | 6.1739555→6.0754225 | 3181097→2204122 |
| ~1MiB Unicode lines | coverage | 2.719272→2.640924 | 3155570→1119818 |
| ~1MiB Unicode lines | composition | 27.4973645→26.7806265 | 11045444→11045396 |
| 1MiB long Unicode | coverage | 2.5875335→2.4108985 | 3155570→1096272 |
| 1MiB long Unicode | composition | 5.9318015→5.897841 | 3162890→2804197 |

All four pre-observation local decision filters true: >=20% peak reduction across all three large coverage profiles, <=5% peak regression and <=10% latency regression on large composition/coverage (latency), <=0.2ms regression for smaller cases. Coverage peak falls 64.51–65.61%; composition peak reduction ranges effectively zero to 30.71%; dense Unicode lines dominate allocation in search, so coverage reduction cannot be equated to mission memory savings. Latency median gain 0.57–2.61% large composition, not a statistically established system gain. No thresholds changed after observation. This is a memory-allocation candidate rather than a claimed speedup. Production gain UNKNOWN.

## Reproduction / evidence

Archive reproducer.json.gz.b64 blob 1bacfec60877769bf84da19b3d39e04caaaaa1a3, gzip SHA256 efd4eef5080d38dd3e54fbecda23c58ec9d79c945036599f9b06fae95080bb3e. Decode base64, gunzip JSON mapping member names to UTF-8 text; stage in fresh mode0700 scratch. Read jarvis/memory.py from exact main base, slice starting HEX40= up to (excluding) the two LF immediately preceding @dataclass(frozen=True)\nclass SourceTask; retain the preceding LF in the excerpt (use str.index("\n\n@dataclass(frozen=True)\nclass SourceTask")). Verify Git blob b08373b924a8c9df3344c4aa0a94efa91c2038de; save as memory-excerpt.py. Execute python -I -B -u probe.py; it writes candidate-excerpt.py and raw.json. Preserve historic raw/log separately before replay; timing varies. No network or external package required. Archive members:
- probe.py 1656955f0990afb6d921f6c4675093ec07920267
- preflight-fail.log, preflight-fail-2.log both 99aa5cf0f1f49de243894f1bb960b85dfe115f8c
- run.log a06eccf6e28711466552c9dd09a360fb8528c193
- raw.json 8500cfbdb41560a2ddaf7aa5b19d28b48782004b

Decision: transmit exact candidate for M04/M06 review (actual guard/receipt/consumer composition and resource relevance); do not merge or replace existing memory pin until consumer decides. No need to retry the already tested variants; measure full path only if useful and admitted. No Oracle/Mac/Quant/project/model, no new dependencies, 0 EUR additional committed. 
