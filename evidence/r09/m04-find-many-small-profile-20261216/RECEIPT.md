# R09 — M04 FIND_MANY small-document performance addendum

Date: 16 December 2026

Disposition: `PASS_SCOPE_SCRATCH_SOURCE_COPY` / `NO_CHANGE_REQUIRED_SIZE_THRESHOLD` / `PARK_M04_ADOPTION_PENDING_FULL_CHECKOUT_AND_MISSION_PROFILE`.

## Canon and source pins

- Support branch base (main at branch creation and measurement): `528c6ca1be91f5f0eca3da1a8bba093647d27aad`.
- Main HEAD at final recheck: `715342880a4d19e0a11e8ceb84bdecfac326f963`.
- `ETAT.md` blob at final recheck: `9cf0c854bf3ed5b302f014fe1b0be21786788aa3` (unchanged from the preceding recheck).
- R09 role blob: `bb8e81d935304495ef76dc14297d2fe34375e3c7` (unchanged).
- `jarvis/memory.py` blob: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- `jarvis/hermes_document.py` blob: `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Existing R09/M04 support branch HEAD: `8dd882646d2ea453896fe5883e80b47d7a77e8d6`.
- Existing candidate blob: `d7d67e06eab60f190cc99079c710502da17292a3`.
- Existing full-controller reproducer blob: `27b7295c8901224d8c408ca2e56b647b49ecb4d2`.
- M04 consumer reproduction: [issue #21 comment 7739441999](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7739441999).

The latest main commit at final recheck, `715342880a4d19e0a11e8ceb84bdecfac326f963`, is documentation-only; the `ETAT.md` blob is unchanged, the R09 and M04 FIND_MANY status entries are unchanged, and the two M04 source blobs above remain unchanged. PR86 remains OPEN/DRAFT and unmerged. The M04 receipt still requires full-checkout/package regression and an actual mission profile. The evidence branch is intentionally based on the verified main HEAD at measurement time and is not rebased onto later documentation-only changes.

## Work performed

A new, independent R09 scratch measurement extended the existing 3–4-query shared-scan candidate to small documents and different line shapes. No existing R09 branch, M04 branch, product source, PR, `main`, or `ETAT.md` was modified.

The benchmark used source-copied functions from the pinned `jarvis/memory.py` and `jarvis/hermes_document.py` blobs, plus the exact R09 candidate function and the existing controller composition. It included page serialization, complete-page verification, hash reconstruction, controller STOP checks, and the FIND_MANY projection. The reader was an in-memory synthetic fixture.

- Size campaign: 7 sizes × 2 query counts = 14 groups; 120 AB/BA pairs per group; 15 warmups.
- Shape challenge: 2 sizes × 4 shapes × 2 query counts = 16 groups; 120 AB/BA pairs per group; 12 warmups.
- Total: 30 groups and 3,600 AB/BA pairs.
- Baseline/candidate output equality: PASS in all groups, before and during timing.
- Runtime: Python 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.

The structured measurements are in `RESULTS.csv`.

## Findings and challenge

- At 72–267 bytes, full-controller median differences range from `-1.86%` to `+2.75%`; absolute differences are below approximately 1.2 microseconds. These are not material mission savings.
- At 1,034 bytes, median gains are `+3.64%` / `+8.89%`, but candidate p95 is higher in both size-campaign groups.
- At 4 KiB, the line-shape challenge produces median gains from `+4.18%` to `+19.58%`; a few-long-line fixture gains less than a many-short-line or no-hit fixture.
- At 16 KiB, the shape challenge produces median gains from `+9.89%` to `+25.82%`; p95 is not uniformly lower.
- At 32–64 KiB in the short-line campaign, median gains remain positive (`+18.22%` to `+36.30%`).

The counterexample is material: byte size alone does not predict the benefit; query count and line shape change the result, and p95 is noisy. A fixed size threshold is therefore not supported by these synthetic data. Tiny-document regressions are sub-microsecond and do not justify adding a threshold branch or another scan.

Decision: **NO_CHANGE_REQUIRED_SIZE_THRESHOLD**. Retain the existing candidate boundary (3–4 distinct queries; 1–2 query fallback remains baseline). Do not widen its adoption or claim mission-level acceleration.

## Limits and next consumer

This is source-copy scratch evidence, not a full checkout/package run, not an actual M04 consumer, and not an admitted mission. It does not establish real document distributions, end-to-end time saved, production memory/RSS, or live STOP latency.

Next consumer action remains M04-owned: run the existing reproducer and package regression on a full checkout, review the candidate, then decide whether to integrate. R09 should measure the composed mission only after an admitted consumer actually uses the candidate. No M04 code was changed by this lot.
