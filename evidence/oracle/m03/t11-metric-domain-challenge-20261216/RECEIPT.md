# M03 T11 — metric-domain challenge (DEV evidence only)

Verdict: PASS_SCOPE_T11_METRIC_DOMAIN_CHALLENGE / FINDING_T11_NEGATIVE_COSTS_CAN_FABRICATE_DOMINANCE / PARK_T11_PRODUCT_ADOPTION_AND_REAL_MEASUREMENTS.

## Exact source pins

- Main base: 23c222c0f35469c5dc1853d95865d6403aeaaad7.
- ETAT.md at base: blob 2afbb5b463d91fa7fdb0546790891c7b36bc1294.
- M03 SFD blob: 99a8fec59204f49cb4bcb69516afae1b39f4db23.
- M03 strategy blob: e03be74f55af497bd16dfaa9f65863d69dd3bea7.
- Original T11 fixture branch: m03/t11-human-cost-comparability-dev-20261216 @ 461557c6e609a067480b01bae1720b6128f53a4b.
- Original T11 receipt blob: 0f946f9ba0884f560c40f5fd6a677adbfc2e5dee.
- Included original evidence.json.gz.b64 blob: c7c90dc8dec4714935b9e89415fb5898eabd59eb; text SHA-256 546fe7ceee83f6e07e8ca1fee87ad7921391e6f2f6e3492ed7934777776ea281; decoded gzip SHA-256 674dbb53ae35704a6d7caab57e9795dbf89476035c26a9b4a84dd2f72361a462.
- Archived original witness member Git blob: a24728c419e7070f6c0207279f939b0cf73715b6; SHA-256 1aed9dcda9eab36ab764dfd40713b78e8fd15d5f4c2eb65da6f73fca20e082ce.
- Exact frontier source excerpt blob: 41a1fb9d1ff1b0a319763213aed83fd7343ce853.

The original T11 receipt's 7/7 result is reused, not replayed. This lot challenges only metric-domain assumptions in its fixture comparator; it does not change the original witness or product.

## Test actually executed

Command: python -I -S -B witness.py
Environment: CPython 3.13.5, standard library only; local files only. No network, external service, database, model, runtime or human measurement.
Result: 6/6 PASS, 0 failures, 0 errors, exit 0.

- Nominal fixture: candidate guard preserves original A,D frontier and all nominal vectors.
- Negative CPU: with D/F/A otherwise equal, A.cpu_seconds = -1 makes the original comparator return A as sole frontier member. Guarded candidate marks A UNKNOWN_METRIC_DOMAIN and retains D/F.
- Negative avoidable interventions: A.avoidable_interventions = -1 likewise makes the original comparator return A alone; guarded candidate marks A UNKNOWN and retains D/F.
- Fractional CPU raises ValueError in the original comparator instead of structured UNKNOWN; candidate returns UNKNOWN_METRIC_DOMAIN.
- Boolean CPU, over-range intervention count and non-integer verified value are rejected as UNKNOWN_METRIC_DOMAIN by the candidate.
- A missed deadline is excluded as UNKNOWN_OR_INCOMPARABLE. No FAIL_DEADLINE policy was inferred because the current strategy/SFD does not define that classification.

Execution artifacts:
- evidence.json.gz.b64: blob c7c90dc8dec4714935b9e89415fb5898eabd59eb.
- witness.py: blob b3a3be4091e2ce26996c38e117076acaf606ab1d; SHA-256 1c6c5ffb345791fe17b94b7133d19c12b2ab94851738bdae0422f5ed272b6688.
- terminal.log: blob 1a8372d315c7bb2022dc6e7ce085e35d4c715822; SHA-256 0522d59d726e578c7034ae39ff26b0203ddf57a25774ff7a6ba1d03ba9cbda22.

## Minimal correction candidate

The scratch-only candidate reuses the existing natural() helper for cpu_seconds and avoidable_interventions, requires verified_value to be an exact integer, and excludes malformed metrics as UNKNOWN_METRIC_DOMAIN before frontier calculation. It preserves the nominal fixture. No source or product policy was changed.

## Challenge, limits and decision

The original fixture comparator assumes typed trusted inputs but does not itself enforce non-negative CPU seconds or non-negative intervention counts. If malformed inputs reach it, impossible negative costs can fabricate dominance. The tests establish this behavior in the fixture function only; they do not show that a real measurement source emits negative values or that an external actor can alter trusted measurements.

The deadline-miss test confirms conservative exclusion as UNKNOWN, not a product-level failure classification. Whether deadline misses must be FAIL_DEADLINE or remain UNKNOWN requires an explicit frozen BA/QA rule; no threshold or policy was invented.

PARK_T11_PRODUCT_ADOPTION_AND_REAL_MEASUREMENTS remains: no authenticated metric oracle, real human-time measurements, full product comparator, full package, native runtime, D/F/A mission, N4 qualification or independent final corpus was exercised. No product code, tests, ETAT, PR20, PR99, PR106, main, STOP, permission, quota, service, Oracle, Quant, real project, cost or activation was changed. No merge or promotion requested.

## Current-main reconciliation

After the test source was pinned, main advanced from 719ddb2bf67ad3b51c0e4b9d683ac005d3620f38 to 23c222c0f35469c5dc1853d95865d6403aeaaad7 through M05-only ETAT.md updates. At the new main, M03 SFD and strategy blobs remain exactly 99a8fec59204f49cb4bcb69516afae1b39f4db23 and e03be74f55af497bd16dfaa9f65863d69dd3bea7; the original T11 receipt blob remains 0f946f9ba0884f560c40f5fd6a677adbfc2e5dee. No M03 source or criterion drift was observed.