# R09 — M04 FIND_MANY shared scan — DEV candidate and controller fixture addendum

**Decision:** `PASS_SCRATCH_EQUIVALENCE` / `PASS_LOCAL_BENCHMARK` / `PASS_SYNTHETIC_CONTROLLER_COMPOSITION` / `PARK_M04_ADOPTION_PENDING_OWNER_REVIEW` / `PARK_MISSION_END_TO_END`.

This addendum extends the R09 terminal #7738696192 on the same isolated support branch. It does not create a second candidate or change M04 product code.

## 1. Canon and collision check

- Support branch base main HEAD: `21bea668bde75ae85fdb42f1de5b0aac32fff471`.
- Current main rechecked after the branch work: `e54cdac764c8e4beafd311bc416219ef026c3173`. Commits `cf7e6bfb8c2afd9957a6f900fe615904be83cf4f` and `e54cdac764c8e4beafd311bc416219ef026c3173` are ETAT.md-only. No rebase was needed: the source blobs below remain identical and the support branch changes evidence paths only.
- `jarvis/memory.py` current main blob: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- `jarvis/hermes_document.py` current main blob: `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- `jarvis/core.py` current main blob: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`; `MAX_BYTES = 1 MiB`.
- Current `document_result` loops over `find_many` and invokes `document_matches` once per query. Each invocation rebuilds the joined document string, splits lines and encodes each line for offsets.
- PR86 remains OPEN/DRAFT at HEAD `699d9ac25e26c405d2b886d114fb4a4bef89d42e`; its patch is confined to `_checked_projection`, not `document_result` or `document_matches`.
- New PR93 is OPEN/DRAFT and modifies `jarvis/github_document.py` plus evidence for GH executable integrity; it does not touch the FIND_MANY path.
- The previous R09 `m04-cut-bounded-full` candidate targets `_checked_projection` cut validation, not repeated FIND_MANY line materialization. M04 R3c and PR93 are distinct work.
- Prior R09 chat activity remains UNKNOWN; no global quiescence or exclusive ownership is claimed. This work remains confined to the same support branch and evidence-only paths.

## 2. Candidate

Current baseline semantics are preserved:
- case-sensitive literal first occurrence per line;
- one result per matching line;
- last three matching lines in file order;
- same excerpt window, columns, UTF-8 byte offsets, page indices, query order and result schema.

The candidate materializes the joined document and line list once, computes each line's UTF-8 byte length once, and evaluates 2–4 queries during the shared pass. Recommended integration is limited to **3 or 4 queries**; preserve the current path for 1 or 2 queries because the measured benefit was less consistent for two and absent for one.

STOP behavior:
- retain the existing outer pre-read and post-search STOP checks;
- poll at the first line and at bounded byte thresholds across multi-line documents;
- for a single long line, poll between query scans;
- **challenge retained:** one Python `str.find` call is not preemptible and can scan a whole line (up to 1 MiB) before the next poll. There is no 64 KiB intra-line STOP-latency guarantee. The long-line test proves refusal between query scans, not preemption inside one `str.find`.

Candidate blob: `candidate.py` `d7d67e06eab60f190cc99079c710502da17292a3`.

## 3. Tests actually executed in scratch

Python 3.13.5, isolated Chat scratch, using the exact current-main `document_matches` body and source-copied `document_result`, page serialization and page-verification functions from the pinned files.

- 514 deterministic and seeded fixture documents.
- 3,598 candidate/baseline outputs compared exactly.
- 3,598 query outputs checked against an independent UTF-8 byte-line oracle.
- UTF-8 boundaries, empty input, LF/CRLF, combining marks, emoji, long lines, page-crossing excerpts and last-three selection included.
- Six malformed/duplicate query shapes refused with `DOCUMENT_SEARCH_INVALID`.
- Inner-search STOP adversaries: multi-line, 1 MiB-class and single-long-line fixtures.
- Full `document_result` scratch composition: 10 profile/cardinality outputs matched exactly (five profiles × 3/4 queries).
- Full-path STOP: baseline and candidate both refused with `DOCUMENT_REVOKED` on multi-line, 1 MiB-class and single-long-line adversaries.
- 1- and 2-query fallback outputs matched the existing per-query path.

**Execution limit:** these were isolated scratch runs of source-copied functions, not a run of the repository package or full pytest suite. The archived checkout scripts have not been executed against a complete repository checkout in this session. No Hermes native registry, real project, model, transport, Oracle host or production consumer was exercised.

Reproducers:
- `test_candidate.py` blob `55c92ba79fd0a4593ae0296dd39566733e8398ea` — inner search equivalence/oracle/STOP.
- `controller_repro.py` blob `27b7295c8901224d8c408ca2e56b647b49ecb4d2` — verifies exact source blobs, compares the actual imported baseline `bridge.document_result` against the candidate wrapper, runs STOP/fallback cases and benchmarks the synthetic controller path. This script is archived but not yet executed in a repository checkout.

## 4. Local performance comparisons

### Inner FIND_MANY projection

- 120 AB/BA pairs for each of five profiles and 3-/4-query cardinalities: 1,200 pairs total.
- Median per-call savings: **31.82%–55.28%**; candidate p95 lower in all ten groups.
- Python `tracemalloc` peak was 0.08%–2.54% lower, not RSS.
- Detailed values and valid fixture sizes are in `RESULTS.json` blob `6f7d079f5e6911475155fdd5beddcae005ef8ce1`.

### Full synthetic document_result composition

This second experiment includes the source-copied controller structure, reader stub, page serialization, `verify_document_pages` reconstruction/hashes, outer STOP checks and search projection. It is still a synthetic fixture, not a native reader or production run.

- 80 AB/BA pairs per profile/query-count: 800 pairs total.
- Ten exact-output compositions passed.
- Median per-call savings: **19.04%–48.41%** across the ten groups.
- Candidate p95 was lower in all ten groups.
- Detailed results are in the same `RESULTS.json`.

Reproduction scripts:
- `bench.py` blob `596166a60471f06c2696f9c996d5ff82ac643a36` — inner projection benchmark.
- `controller_repro.py` — full controller fixture reproducer.

Neither comparison measures model latency, real reader/network transport, actual query frequency, quality on live missions, or end-to-end mission cost. The scratch full-controller timings were run from copied source functions; the durable controller reproducer still needs to be executed on the exact checkout by M04.

## 5. Challenged alternative: stream segments instead of joining

A second scratch variant streams lines from the pinned 16 KiB segments rather than building one joined string and line list. It preserves the same output and passed 3,598 baseline comparisons plus 3,598 independent UTF-8 byte-oracle checks. Ten full synthetic controller compositions were identical; STOP adversaries passed for a small document, multi-line documents, a 1 MiB-class document and a single long line.

The tradeoff is unfavorable for the current target:
- inner search median was **3.98%–47.52% slower** than the shared join/split candidate in all ten groups;
- full synthetic controller median was **3.77%–22.31% slower** in all ten groups;
- inner Python tracemalloc peak fell **67.3%–98.28%**;
- full-controller tracemalloc peak did not improve for ASCII; it fell **57.47%–58.0%** for Unicode fixtures.

No memory-pressure incident or concurrency constraint was observed. The faster shared-scan candidate remains preferred. **PARK** the streaming variant unless real memory pressure makes its allocation reduction worth the CPU penalty. The same non-preemptible single-`str.find` limitation applies.

Parked code: `candidate_stream.py` blob `860db9184ee8d89693470ab1af02de9df4c6ca27`.
Tradeoff evidence: `STREAM_RESULTS.json` blob `e1abd20ad8a134cc44337cd84a0b6d52c9c52f94`.

## 6. Proposed minimal M04 integration (not applied)

Import `document_matches_many` from `jarvis.memory`. In `document_result`:
- keep the existing `find` branch unchanged;
- for `find_many` with 3–4 queries, call `document_matches_many(verified, args["find_many"], is_running, 3)`;
- for 1–2 queries, keep the current per-query loop unchanged;
- retain the existing final `is_running()` check after projection.

No change to the verifier, source grant, page semantics, registry, transport, scheduler, model or permissions is proposed. M04 owns any product integration and independent review.

## 7. Terminal disposition

**PASS** is limited to scratch equivalence and local synthetic performance. **PARK** M04 adoption pending M04 review and execution of `test_candidate.py` plus `controller_repro.py` on the exact checkout. **PARK** the streaming alternative pending real memory-pressure evidence. **PARK** mission end-to-end measurement until an admitted real consumer exists.

No product code, main, ETAT, PR, model, service, Oracle/Quant state, permission, resource, cost or STOP was changed. No activation or merge. Next consumer is M04: inspect, execute the checkout reproducers, then accept, adapt or reject independently. R09 should measure a real mission only after an admitted consumer is integrated and exercised.