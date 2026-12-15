# R09 — M04 FIND_MANY shared scan — candidate DEV

**Decision:** `PASS_SCRATCH_EQUIVALENCE` / `PASS_LOCAL_BENCHMARK` / `PARK_M04_ADOPTION_PENDING_OWNER_REVIEW`.

This is a new, isolated R09 support lot. It does not modify M04 product code, main, ETAT, PR86, the M04 R3c branch, or the earlier R09 bounded UTF-8 projection candidate.

## 1. Canon and collision check

- Base main HEAD: `21bea668bde75ae85fdb42f1de5b0aac32fff471` (M04 R3c fixture-receipt documentation commit).
- `jarvis/memory.py` exact main blob: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- `jarvis/hermes_document.py` exact main blob: `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- `jarvis/core.py` exact main blob: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`; `MAX_BYTES = 1024 * 1024`.
- Current `document_result` performs one `document_matches` call per `find_many` query, each rebuilding the joined document string, splitting lines and encoding each line for offsets. The request contract allows up to four distinct queries.
- PR86 is OPEN/DRAFT at HEAD `699d9ac25e26c405d2b886d114fb4a4bef89d42e`; its 11-line change is inside `_checked_projection` (around lines 271–294), not `document_result` or `document_matches`. No textual hunk overlap with this proposal.
- Existing R09 `m04-cut-bounded-full` work targets `_checked_projection` cut validation, not repeated FIND_MANY line materialization. M04 R3c is a separate synthetic registry-binding fixture. No same-subject support branch or open PR was found.
- Previous R09 chat activity remains UNKNOWN; no global quiescence or exclusive ownership is claimed. This work is confined to a new support branch and evidence-only paths.

## 2. Candidate

Current baseline semantics are preserved:
- case-sensitive literal first occurrence per line;
- one result per matching line;
- last three matching lines in file order;
- same excerpt window, columns, UTF-8 byte offsets, page indices and output ordering;
- exact same query order and result schema.

The candidate materializes the joined document and line list once, computes each line's UTF-8 byte length once, and evaluates 2–4 queries during that shared pass. It keeps only the last `limit` hits per query.

STOP handling is explicit: poll at the first line, then at most every `min(64 KiB, max(1, doc.size // 4))` scanned bytes; for a single line at least that long, poll between query scans. The caller must retain the existing outer pre-read and post-search STOP checks. The integration recommendation uses the candidate only for **3 or 4 queries**; preserve the existing path for 1 or 2 queries because the measured benefit was less consistent for two and absent for one.

Evidence-only candidate: `candidate.py` blob `003473e7209b38754754afce57c9ffc99155a7bf`.

## 3. Tests actually executed

Python 3.13.5, isolated Chat scratch, using the exact current-main `document_matches` function body read from the pinned memory source and the candidate logic archived above.

- 514 deterministic and seeded fixture documents.
- 3,598 candidate/baseline outputs compared exactly.
- 3,598 query outputs checked against an independent UTF-8 byte-line oracle.
- UTF-8 boundary cases, empty input, LF/CRLF, combining marks, emoji, long lines, page-crossing excerpts and last-three selection included.
- STOP adversaries: large multi-line document, 1 MiB-class document, and a single long line; all refused with `DOCUMENT_REVOKED`.
- Six malformed/duplicate query shapes refused with `DOCUMENT_SEARCH_INVALID`.

**Limit:** this is a scratch execution of extracted, source-pinned functions. The archived `test_candidate.py` is a durable checkout reproducer, but it has not been run as part of the full repository test suite in this session. No Hermes native registry, real project, model, transport, Oracle host or production consumer was exercised.

Reproducer: `test_candidate.py` blob `55c92ba79fd0a4593ae0296dd39566733e8398ea`.

## 4. Local performance comparison

- 120 AB/BA paired wall-clock comparisons for each of five profiles and each of 3-/4-query cardinalities (10 comparisons groups; 1,200 paired observations).
- Same four literal queries, same document and verified pinned-document representation for both arms.
- Baseline retains the existing per-query STOP callback; candidate uses bounded polling.
- Inputs are within the 1 MiB `MAX_BYTES` limit. The largest ASCII and Unicode fixtures are 1,047,557 B and 1,047,604 B.
- Median per-call savings: **31.82% to 55.28%** across the ten groups. Candidate p95 was lower in all ten groups. Exact medians, p95s, paired wins and fixture sizes are in `RESULTS.json` blob `1e46c68f5d9b22a76084ac9cbbfa8f486c5bf74d`.
- Separate `tracemalloc` peaks were 0.08%–2.54% lower; this is Python allocation peak, **not RSS**.

Reproduction runner: `bench.py` blob `596166a60471f06c2696f9c996d5ff82ac643a36`. It verifies the exact source blobs before timing. Timings are local synthetic function costs, not mission savings.

## 5. Proposed minimal M04 integration (not applied)

Import `document_matches_many` from `jarvis.memory`. In `document_result`:
- keep the existing `find` branch unchanged;
- for `find_many` with 3–4 queries, call `document_matches_many(verified, args["find_many"], is_running, 3)`;
- for 1–2 queries, keep the current per-query loop unchanged;
- retain the existing final `is_running()` check after projection.

No change to the verifier, source grant, page semantics, registry, transport, scheduler, model or permissions is proposed. M04 owns any product integration and independent review.

## 6. Limits and terminal decision

The measured gain applies only to the local Python FIND_MANY projection. Actual frequency of 3–4-query requests and their share of complete mission cost are UNKNOWN. Model latency, transport, controller overhead, quality, mission-level latency and user value were not measured. The small tracemalloc reduction is not an RSS claim.

**Terminal:** `PASS_SCRATCH_EQUIVALENCE` / `PASS_LOCAL_BENCHMARK` / `PARK_M04_ADOPTION_PENDING_OWNER_REVIEW`.

No product code, main, ETAT, PR, model, service, Oracle/Quant state, permission, resource, cost or STOP was changed. No activation or merge. Next consumer is M04: inspect the candidate and run the archived test/benchmark on the exact checkout; accept, adapt or reject independently. R09 should only measure the real controller path after M04 has integrated and exercised it.