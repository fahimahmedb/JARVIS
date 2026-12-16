# M05 DEV — align consultation projection bounds with M04 (15 December 2026)

## Decision

'PASS_SCOPE_M05_PROJECTION_CONTRACT_BOUNDS_DEV_ONLY' / 'NO_PRODUCT_INTEGRATION'.

A bounded correction was made to the isolated M05 consultation candidate. Its summary parser accepted some projection dimensions larger or less constrained than the M04 producer contract. The correction now rejects out-of-contract dimensions before summary or raw-detail disclosure. M04, transport, authentication, runtime, renderer and product authority are unchanged.

## Exact source identities

- Base candidate branch: 'dev/m05-native-terminal-boundary-20261213', HEAD 'cd93b92726967176acaf8b21e164db1eb5bcfa2e'.
- Original M05 summary parser: blob '409373b6d4938ac0d14f2ffa12786fe729c10807'.
- Final patched M05 summary parser: blob '96361616416822b22a3bea99a569a8cc93c63bf5'.
- Existing M05 core types/reader, unchanged: blob '3199bb1029367c2a2d446aaf3c827e304f358c06'.
- Existing summary suite, minimally corrected to use producer-valid omitted-hit shape: blob 'afd019df308c260e494e07300e5ffa0a37400080'.
- Existing exact synthetic M04 fixture, unchanged: blob '979100eaf07db4b9183ea510e83e01c0e26cbf1e'.
- Search-count/hit-count tests: blob 'e0f38cef6163f52fba709ffb5fa17ad0ae3dd828'.
- Producer-boundary tests: blob 'f5aad8f6189ce5c1078f6b4db3bfe6b53e4354df'.
- M04 bridge on current main: 'jarvis/hermes_document.py', blob 'e77afaed5b0722eb708af82a577d1851cda19d8b'.
- M04 memory producer on current main: 'jarvis/memory.py', blob '74fe8113f3512d58450d3342d33ed8cdaebd8d56'.
- M04 byte limit on current main: 'jarvis/core.py', blob 'c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601'.

## Producer contract enforced by the consumer

The exact current M04 sources establish:

- Source bytes are capped at 1 MiB ('MAX_BYTES'); 'DOCUMENT_SEGMENT_BYTES' is 16,384 and 'MAX_DOCUMENT_SEGMENTS' is derived as 65.
- 'find_many' accepts 1–4 distinct literals; each literal is 1–128 Unicode code points and excludes control characters and surrogate code points.
- Each search returns the last 'min(3, matching_lines)' matches; omitted is exactly 'matching_lines - shown'.
- Each excerpt is 1–240 Unicode code points; a match excerpt contains the requested literal at the reported column.
- Each excerpt spans one or two contiguous page indices.
- Empty source and zero segments correspond; non-empty source has a positive segment count not exceeding the byte count.

Relevant source locations: 'hermes_document.py' schema lines 335–345 and 'document_matches(verified, q, 3)' around lines 79–82; 'memory.py' 'valid_document_query' lines 156–160, 'document_matches' lines 162–190, and segment constants/validation around lines 59–65 and 112–141; 'hermes_document.py' projection validation around lines 130–255.

## Minimal candidate correction

The M05 consumer now fails closed on:

- source bytes over 1 MiB, segment count over 65, or inconsistent empty/non-empty dimensions;
- more than four searches, queries outside 1–128 code points, control characters or unpaired surrogates;
- more than three hits, a shown count different from 'min(3, matching_lines)', or impossible omitted counts;
- excerpts outside 1–240 code points, embedded LF, or a literal not present at the reported column;
- page spans outside one or two contiguous page indices.

The raw-detail path calls the same summary validator, so invalid projections cannot be opened there either. The change remains presentation validation, not a server authorization gate or proof of authenticity.

The existing omission test was corrected from an impossible M04 projection (3 total matches but only 1 shown) to a producer-valid case (5 total, last 3 shown, 2 omitted). Its intent—preserving omitted counts without inventing a verdict—remains unchanged.

## Executed tests

Environment: Node.js 'v22.16.0', TypeScript '5.8.3', local isolated scratch, Node built-in test runner only. No package installation, download, network request, service, real project or privileged host access.

1. Initial RED against original M05 parser: 5 tests, 3 pass / 2 fail. Five searches and four hits were incorrectly accepted. Full stdout SHA-256 '1ece8bafdfb00e19f9e5e0b2a5c8bf2aff7f0f58eddbb8d6b3999663de8fc7f6'; summary in 'bounds-red-summary.txt'.
2. Expanded RED against the first 4-search/3-hit patch: 10 tests, 3 pass / 7 fail. This exposed missing query length/control validation, excerpt length, page-span, source-size/segment, producer count and query/excerpt consistency bounds. Full stdout SHA-256 '58b5a8791a17de9dbb2fa002cadef12ed37ec3e24529cc26dd6d22b3b2864a74'; summary in 'producer-contract-red-summary.txt'.
3. Final GREEN: 'node --experimental-strip-types --test summary.test.mjs bounds.test.mjs producer-contract.test.mjs' — 23/23 passed, exit 0. Full stdout SHA-256 '82b94311f00eac76b5fbb72fc1a4d4ee48732a3282a49d82f56d280acd2950a7'; summary in 'bounds-green-summary.txt'.
4. TypeScript: 'tsc --noEmit --target ES2022 --module ESNext --moduleResolution Bundler --lib ES2022,DOM --strict --skipLibCheck m05-consultation-core.ts m05-consultation-summary.ts' — exit 0, no diagnostics; summary in 'tsc-summary.txt'.

## Limits and status

- Candidate-only support branch and draft PR; no merge or main/product integration.
- The full React/Vitest/Testing-Library DOM suite remains 'NON_EXECUTED'; no browser, Safari, simulator or physical iPhone test was run.
- No HTTP endpoint, auth/session, runtime, renderer, M03 STOP, M04 producer, M06 restore, Oracle, Quant-Trade, permissions, workflow, deployment or cost was touched.
- 'C01/C10' remain 'PARTIAL'; live mobile environment admission and renderer/fixture handoff remain BLOCK; F21/F22 remain PARK.
- Independent review is required before integration. No self-review or promotion is claimed.

Next useful action: independent review of the final M05 consumer limits against the pinned M04 producer contract; then decide whether to carry this candidate into the next admitted native UI integration. Safari qualification remains a separate blocked lot.

## Independent review counterexample and minimal correction (15 December 2026)

The transverse review on PR #94 identified that an empty `searches` array was accepted as `kind='reported'`; `canDiscloseProjection` consequently allowed raw-detail disclosure. The finding was independently reproduced in local scratch before editing: 2/2 regression assertions failed on the exact pre-correction parser. The non-empty fixture directly demonstrated both incorrect outcomes; the empty-source case is covered by the final regression.

The current M04 producer was re-read on main:
- `jarvis/hermes_document.py`, blob `e77afaed5b0722eb708af82a577d1851cda19d8b`: `find_many` schema has `minItems:1`, `maxItems:4`, `uniqueItems:true`; returned `searches` length is checked against the supplied query count. `index` and singular `find` use different response shapes.
- `jarvis/memory.py`, blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`: `valid_document_query` requires 1–128 characters and rejects control/surrogate code points.

Minimal correction on this support branch:
- add `M04_MIN_SEARCHES = 1` and reject `searches.length < 1` as well as values above the existing maximum of four;
- replace the invalid empty-source/zero-query test with a valid empty-source response containing one valid query and zero matches;
- add regression coverage proving that zero searches are rejected for both empty and non-empty sources by both summary and raw-detail disclosure.

Verification:
- RED reproduction: 2 tests, 0 pass / 2 fail before correction; stdout SHA-256 `af0f71890f5fc71351dafa3f01048fccb86cdfe3aff876790d12e90a06b7513c`.
- GREEN: 24/24 tests passed, exit 0; stdout SHA-256 `8606da4a730d5383fba72e4ac82646e00e92fcf3187eabd1f6d4fd6208fd5e5a`.
- Strict TypeScript check on the core and summary parser: exit 0, no diagnostics.
- Summaries: `zero-searches-red-summary.txt` and `correction-green-summary.txt`.

Scope remains DEV candidate-only. No M04 producer, M03 authority, transport, authentication, runtime, renderer, browser, Safari, simulator, physical iPhone, Oracle, Quant-Trade, service, workflow, permission, deployment, merge or activation was changed. PR #94 remains draft; independent re-review of this correction is still required before integration.

## Byte-exact verification follow-up (15 December 2026)

A post-commit file reconciliation found that the first local scratch copy of `fixture.json` had one trailing LF. Its parsed JSON was equivalent, but its bytes did not match the pinned fixture blob; that first GREEN stdout hash is therefore superseded as exact-source evidence. The trailing LF was removed and the suite rerun against byte-exact files.

All six source/test/fixture Git blob identities now match the fetched branch blobs exactly:
- parser `b573c1cc569bee5861a7efadec955a1d95e93c02`
- producer-contract tests `4911639025021267c18cfd557072bd9c8975e0e8`
- summary tests `afd019df308c260e494e07300e5ffa0a37400080`
- bounds tests `e0f38cef6163f52fba709ffb5fa17ad0ae3dd828`
- fixture `979100eaf07db4b9183ea510e83e01c0e26cbf1e`
- core `3199bb1029367c2a2d446aaf3c827e304f358c06`

Final byte-exact rerun: 24/24 tests passed, exit 0; full stdout SHA-256 `577c6b84736c9d5b6f2482aa6260870ffc258c95bb7da3a77b8dbb17857dcfda`. Strict TypeScript check again exited 0 with no diagnostics. The earlier GREEN hash `8606da4a730d5383fba72e4ac82646e00e92fcf3187eabd1f6d4fd6208fd5e5a` is retained only as historical, non-byte-exact scratch output and is not the final proof.

## Independent segment-geometry counterexample and correction (15 December 2026)

A second consumer-boundary challenge found that M05 checked only `segment_count <= 65`, `segment_count <= source_bytes`, and empty/non-empty consistency. It did not enforce the necessary source-byte geometry already checked by the current M04 producer.

Exact producer sources on current main:
- `jarvis/memory.py`, blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`: `DOCUMENT_SEGMENT_BYTES=16384`; `MAX_DOCUMENT_SEGMENTS=(MAX_BYTES + DOCUMENT_SEGMENT_BYTES - 4)//(DOCUMENT_SEGMENT_BYTES - 3)=65`.
- `jarvis/hermes_document.py`, blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, `_checked_projection` lines 127–130: for non-empty count `n`, `(n-1)*16381+1 <= source_bytes <= n*16384`; for `n>1`, also `source_bytes >= (n-2)*16381+16385`.

RED reproduction against the exact prior M05 parser blob `b573c1cc569bee5861a7efadec955a1d95e93c02`: a 16,442-byte source with 3 segments (impossible under the producer's minimum segment geometry) returned `summary.kind='reported'` and `canDiscloseProjection=true`. Four targeted tests yielded 2 pass / 2 fail; stdout SHA-256 `dbdf72ebda2853a2c46b375354f5679aeec6326eb70208f7a78f135af36a5336`.

Minimal correction: add `validSegmentGeometry` to the M05 summary guard, mirroring the producer's necessary interval constraints. It does not claim to reconstruct or authenticate segment contents. Empty source remains 0 bytes / 0 segments; a valid empty source with one query and zero hits remains accepted.

GREEN after correction:
- Exact existing M05 suites plus new segment-geometry suite: 28/28 PASS, Node 22.16.0, exit 0; stdout SHA-256 `020ae18265a6fcfd5a621244852c79c3c82b9a6017f95c4c8f08eb284dec0109`.
- Strict TypeScript 5.8.3 check against the unchanged exact core: exit 0, no diagnostics.
- The prior R07 synthetic M04 projection (52,412 bytes / 4 segments, blob `23ceecb840435bb2d10b76d58b74192d1b6ac917`) remains reportable and detail-disclosable.
- New boundary tests accept feasible sizes/counts and reject impossible low/high pairs in both summary and raw-detail paths.

Final changed parser blob: `3ea583c7b8359c851c5e843c3b935ed8a1dac6da`. Existing core and previous test blobs remain unchanged. No producer, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains DRAFT; independent review and any rebase/integration remain separate.

## Independent UTF-8 byte-span and page-interval counterexample (15 December 2026)

A third consumer-boundary challenge found two omissions relative to the current M04 producer:
1. M05 accepted an excerpt whose `end_byte-start_byte` did not equal its UTF-8 byte length.
2. M05 accepted a page index that did not contain the reported start/end byte interval.

Exact producer source: `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, lines 173–198. The producer requires `hi-lo == len(txt.encode("utf-8"))` (line 181), and checks the first/last byte against the first/last canonical page bounds (lines 197–198).

RED on the exact prior M05 parser blob `3ea583c7b8359c851c5e843c3b935ed8a1dac6da`: 2 tests, 0 pass / 2 fail. Both invalid projections returned `summary.kind='reported'` and `canDiscloseProjection=true`. Stdout SHA-256 `da45ae3af639766d8f52fd5e2331ab236ef15a1a42592ddbc4885b231aad1b89`.

Minimal correction: add a UTF-8 byte-length check (rejecting unpaired surrogates) and a page-interval bounds check using the producer's necessary segment bounds. No source bytes are reconstructed and no authenticity claim is added.

GREEN:
- Node 22.16.0: 29/29 tests PASS, exit 0; stdout SHA-256 `883dff832cc7e6d99bc4ff5a0c36e0308c62df24700b83611f09290cefff7305`.
- TypeScript 5.8.3 strict check: exit 0, no diagnostics.
- The 240-code-point multibyte excerpt positive control remains accepted with its correct 300-byte interval across pages 0 and 1.
- The previous empty-search and segment-geometry regressions remain in the same suite; the exact R07 projection remains accepted.

Final parser blob: `c529f210a6f2e81a8816dcaa30ce305a4aea7eb2`. Updated test blobs: summary `de618301e577cae837b9857fb9e57ea4a79ea9ad`, producer-contract `6815e9bc4d076b4642914da38b3ef1b7bfadc4ba`; bounds and segment-geometry suites unchanged. Red summary blob `fc9882d7a5b962eceb6764cd85d43c67cb88be30`, green summary blob `c7aa66fe703bbb510ce2da2fc8db3befb3993191`. No producer, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains DRAFT; independent review and any rebase/integration remain separate.

## Independent excerpt-window, line-geometry and cross-query challenge (15 December 2026)

A further source-to-consumer comparison found that the M05 summary parser did not enforce several necessary M04 producer constraints:
- excerpt start column must be exactly `max(1, column - 60)`;
- if the excerpt starts after column 1 it must be marked truncated; if it starts at column 1, a short excerpt cannot be marked truncated;
- `matching_lines * utf8_byte_length(query) + matching_lines - 1 <= source_bytes`;
- reported byte intervals must allow at least the intervening line breaks and omitted excerpt prefix; first-line offsets and consecutive complete-line offsets also have producer bounds;
- same-line results from different queries must agree wherever their excerpt windows overlap, including byte coordinates; a complete excerpt must contain the other query at its reported column.

RED on a local reduced behavioral harness mirroring the exact existing validator branches (not a byte-identical build of the full TypeScript module): 12 tests, 4 pass / 8 fail. Eight impossible projections were reported and raw-detail disclosable. Pre-fix parser blob `c529f210a6f2e81a8816dcaa30ce305a4aea7eb2`. RED stdout SHA-256 `1b3ee60bc95f61b06b5799cde8e4c6016feba9d3c8c827579284670a0643024f`; harness source SHA-256 `c6cc21d03d010ebf1d60a33fb1206a731701d46ad1f0770e3087ff587d5cb47a`.

Minimal DEV correction: add the producer window/truncation rules, UTF-8 query line-count feasibility, line-to-byte lower/upper bounds, and same-line cross-query full-line/overlap consistency. The existing per-query literal search, source/core, and earlier three fixes are unchanged.

GREEN on the patched reduced behavioral harness: 12/12 PASS, exit 0. Four positive controls cover the exact M04 fixture, exact UTF-8 feasibility boundary, exact consecutive-line byte boundary, and consistent same-line two-query overlap. GREEN stdout SHA-256 `f6064b574c243d7868b612764f87fe4f89b23878faeb6583a48b551515e1544a`; harness source SHA-256 `1a8b5b5482d62e637c77b48d9a3e56b96685b724099084b2e0c7fb7e076873f9`.

Final candidate parser blob: `22a60a3307e3c45807c76eadfa2d4075f5d575af`. New permanent regression suite blob: `f2fd1650722a203fa527795cd551fe2d282c8271`. RED summary blob `9db7f9a7e03c00d9f6076950bae5ecc2aeae12ee`; GREEN summary blob `83c13b48ca2083ff7df18326ae38152797ad1e26`. The permanent suite imports the actual TypeScript parser and exact fixture; it is committed for execution in the repository's normal test environment. It was not executed against the full TypeScript module in this local batch, and no new full-suite or strict TypeScript pass is claimed.

No M04 producer, M05 core, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains OPEN/DRAFT on its historical base; independent review and any rebase/integration remain separate.

## Independent cross-query byte-gap and line-spacing challenge (15 December 2026)

The prior candidate compared same-line overlapping excerpts but did not check disjoint same-line excerpt windows or byte distances across different searches. M04 requires:
- for disjoint excerpts on the same line, the byte gap to be between one and four bytes per hidden character;
- across different lines, the byte gap to cover at least the intervening line breaks and omitted prefix;
- when the preceding line end is known and the next line is adjacent, an upper bound of one newline plus at most four bytes per omitted prefix character.

RED on the local reduced behavioral harness (not byte-identical TypeScript): 20 tests, 16 pass / 4 fail. Invalid examples: same-line disjoint windows with byte gaps too short/too long; cross-query line gap too short; cross-query adjacent complete line too far. The exact R07 projection remains a positive control. RED stdout SHA-256 `6e716e10a51ccdf81637e23dda436a19d02d204533807fcba70938be2f5ae876`; pre-fix harness SHA-256 `1a8b5b5482d62e637c77b48d9a3e56b96685b724099084b2e0c7fb7e076873f9`.

Minimal DEV correction: compare non-overlapping same-line character/byte gaps and apply cross-search line lower/upper byte bounds. The exact R07 synthetic M04 projection (52,412 bytes / 4 segments) passes the updated behavioral harness.

GREEN: 20/20 PASS, exit 0; stdout SHA-256 `86e114b9eeb49a21b72d4935386eae5551a194a6fb750669651ed706a606da96`; patched harness SHA-256 `9d497ba84790eadf7ed0f0dc9e506529d504589d656e0841b12769057dcca8c8`. Test harness SHA-256 `c2e5aa27c929350573ffe1ec7379e2038a50a2ae27b1ec481909d3b5d3726ee4`.

Updated candidate parser blob: `8dcddcb5b15142b7e2acb03a1620a898e5090504`. Updated permanent regression suite blob: `ea52e2a23531f33d19b720c6b6bc2f7ba8338ac7`. RED summary blob `d413dc778ed90a6e67e30c8137b06cf0c14ad3b3`; GREEN summary blob `23f634842a71d7d7a98090e36495a224fd572ad7`. The permanent suite imports the actual TypeScript parser and exact R07 projection, but it was not executed against the full TypeScript module in this local batch; no new full-suite or strict TypeScript pass is claimed.

No M04 producer, M05 core, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains OPEN/DRAFT on its historical base; independent review and any rebase/integration remain separate.

## Independent complete same-line excerpt containment challenge (15 December 2026)

A final same-line check found that the candidate accepted two excerpts both marked complete, with the same byte start and matching overlapping characters, but different total lengths (100 versus 120). A complete excerpt represents the entire line; M04 requires the other excerpt's full character/byte interval to be contained and its completeness state to agree with the shared full-line length.

RED on the reduced behavioral harness: 21 tests, 20 pass / 1 fail. The invalid pair remained `reported` and raw-detail disclosable. RED stdout SHA-256 `99c21238f63dca6fbe17c0323cecd0dabd1745781bf5a49a47f2215e71ab5f04`.

Minimal correction: when either same-line excerpt is complete, enforce containment of the other excerpt's column and byte interval, equality of the derived complete/incomplete state, and the other query's reported first column.

GREEN on the reduced behavioral harness: 21/21 PASS, exit 0; stdout SHA-256 `9dd4526e131bd97573a0608c20e075c09f41d4879f4c8095c41ca8dbb654ee55`. The exact R07 projection and prior same-line overlap, disjoint-gap, and cross-line positive controls remain accepted.

Updated candidate parser blob: `5a10f54a1e4072335e710360d0d10eda6a5c823a`. Updated permanent regression suite blob: `b1fe5209e7b6fb8cc749dae8dbc16e722d5ba008`. RED summary blob `f0f714081409aac1c2e3443776daed207b55f6f3`; GREEN summary blob `2f2c06776cda9287db50a9aacc87a4d4a56ad759`. The full TypeScript module and complete M05 suite were not executed in this batch; no TypeScript strict pass is claimed.

No M04 producer, M05 core, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains OPEN/DRAFT on its historical base; independent review and any rebase/integration remain separate.

## Independent short-truncated excerpt end-known containment challenge (15 December 2026)

M04 defines `end_known = complete or len(excerpt) < 240`. Therefore a short excerpt may be truncated at its start but still prove the end of the line. The prior M05 parser enforced containment only for complete excerpts and accepted another excerpt extending beyond this known line end.

RED on the reduced behavioral harness: 23 tests, 22 pass / 1 fail. RED stdout SHA-256 `d96dcc190cc3cdb098eba99dbe201cbbcbed6bf0336c6fe383ae4f475a37f3ba`.

Minimal correction: apply same-line interval containment whenever either excerpt has a known end (`!truncated || codepoint_length < 240`), then retain the separate complete-state and first-query checks.

GREEN on the reduced behavioral harness: 23/23 PASS, exit 0; stdout SHA-256 `81cf8f00050254d981ae7f0cda2a2de9b452a772b575351f18dd891561291729`. The contained short-truncated positive control, the exact R07 projection and prior cross-query boundaries remain accepted.

Updated parser blob: `dedaa5cf928530a9013bafcc7ae905b76a518272`. Updated permanent regression suite blob: `3dfaa57262c92540b0e1c4d731a25eaeed04a2ce`. RED summary blob `4ff9eadbbf2f9b6ceac6a05e4fbf19b6d19db195`; GREEN summary blob `eac87b12eaee93ea179fb8b87f838184dd92e311`. Full TypeScript module and full suite were not executed; no new strict TypeScript pass is claimed.

No M04 producer, M05 core, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains OPEN/DRAFT on its historical base; independent review and any rebase/integration remain separate.

## Independent query-substring inclusion and visible-run challenge (15 December 2026)

The M04 producer also cross-checks relationships among searches. If one query is a substring of another, the shorter query's matching-line count must account for lines implied by the longer query, including long-query lines that were omitted from its displayed matches. Separately, all visible excerpt windows are joined by line; any literal query visible in those windows must be represented by its reported match or lie within its legitimate omitted prefix, and a visible occurrence cannot precede the reported first column on a shown line.

RED on the reduced behavioral harness: 30 tests, 26 pass / 4 fail. Invalid shapes included absent substring matches, a visible line omitted from a query with no omissions, an unrelated visible query not represented in its own results, and an omitted long-query line not reflected in the shorter query's count. RED stdout SHA-256 `e454b4211090aa47966b003c62607938dbead430784b003f279d1875e79f0974`.

Minimal DEV correction: add the producer's pairwise substring count bound and construct contiguous visible runs from the already cross-checked excerpt windows; validate visible query positions and omitted-prefix membership.

GREEN on the reduced behavioral harness: 30/30 PASS, exit 0. Positive controls preserve valid substring counts and visible hits inside the omitted prefix. GREEN stdout SHA-256 `c92b30a2d3c77bf47da6b2a53ce136a6440d059467d2a42c133633b31d2e59bd`.

Updated parser blob: `52156f72205aaaef1169de61ca4f3ed3678b8958`. Updated permanent regression suite blob: `9ce5aaaf9ab7757673be79055016d6007f81a34c`. RED summary blob `e7ec5911dc074288837d631f254aff6d2345aa7d`; GREEN summary blob `f2dd70c3f256bd6b3433ee65ec4b73e8fa54b6f7`. Full TypeScript module and complete M05 suite were not executed in this batch; no strict TypeScript pass is claimed.

No M04 producer, M05 core, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains OPEN/DRAFT on its historical base; independent review and any rebase/integration remain separate.

## Independent shared segment-cut and UTF-8 boundary challenge (15 December 2026)

M04 does more than check each page interval independently. It intersects feasible UTF-8 segment-cut positions across all matches and requires a two-page excerpt to admit a code-point boundary at the shared cut. The prior M05 consumer accepted:
- a page-1 hit starting at byte 16,381 when a 32,768-byte, two-segment source forces the only cut to byte 16,384;
- a two-page excerpt whose only feasible cut falls inside a four-byte UTF-8 code point.

RED on the reduced behavioral harness: 34 tests, 32 pass / 2 fail. RED stdout SHA-256 `4ee968057fa3cb0340ef2a7105a43e899fca43884d89177cd673635e6dc2e609`.

Minimal DEV correction: mirror M04's `min_tail`, `min_cut`, `max_cut` and shared cut-constraint intersection; for two-page matches, compute candidate cuts only at UTF-8 character boundaries and intersect them with the segment's feasible interval.

GREEN on the reduced behavioral harness: 34/34 PASS, exit 0. Exact page-1 cut and cross-page UTF-8 boundary positive controls remain accepted. GREEN stdout SHA-256 `7f21dc8cbdd9bad37c3211d79fb88050f7c92376fdf9eb5a89a77e4c8914150a`.

Updated parser blob: `52728b0d74aa43760636970346a125f04741cfd2`. Updated permanent regression suite blob: `74e71ae6dbc3700212dfa94b749969d059b0b238`. RED summary blob `f464d79326fbebdfe38da6a9bc6c6c6e33fdd055`; GREEN summary blob `e0126121e58e596b9808e1e02880f5480f7f4b06`. Full TypeScript module and complete M05 suite were not executed in this batch; no strict TypeScript pass is claimed.

No M04 producer, M05 core, transport, auth, runtime, renderer, browser, Safari, simulator, physical iPhone, project data, permission, service, workflow, deployment, cost, activation or Quant-Trade state was touched. PR94 remains OPEN/DRAFT on its historical base; independent review and any rebase/integration remain separate.


## M05 path contract parity correction (16 December 2026)

The M04 producer contract requires a non-empty path of at most 512 characters and every slash-delimited segment to match `SAFE_NAME = [A-Za-z0-9][A-Za-z0-9_.-]{0,100}`. The prior consumer checked only non-empty string. The DEV candidate now calls `validDocumentPath` before summary generation; `canDiscloseProjection` consequently fails closed through `summarizeProjection`.

- Updated parser blob: `3731b4306767f8c4592f65c8c0a6f54d77aedb56`.
- New integration test: `path-contract.test.mjs`, blob `b987bf081fc69e0f15547f0f7fac106290346374`. It covers a nominal path, the valid 512-character maximum, a 513-character path built from individually valid segments, 102-character segments, traversal, empty/absolute segments and non-ASCII.
- The integration test was **added but not executed** against the full parser module. `node --check path-contract.test.mjs` exited 0 (syntax only).
- Separate extracted-helper test on Node.js 22.16.0: `node --experimental-strip-types --test path-guard-helper.test.mjs`, 3/3 PASS. TypeScript 5.8.3 helper check `tsc --noEmit --strict --target ES2022 path-guard-helper.ts` exited 0. Python predicate comparison remains 6/6 PASS.
- Reproducible helper and logs: [M05 path-guard receipt branch](https://github.com/fahimahmedb/JARVIS/tree/dev/m05-path-contract-guard-review-20261216/evidence/lot-09/m05-path-contract-guard-review-20261216), HEAD `7267c6b263fe907c1076352d1c8485e5bcdb7b66`.
- Full TypeScript module suite, React/Vitest, DOM, renderer, WebKit/Safari, simulator and physical iPhone remain unqualified. PR #94 remains OPEN/DRAFT and unmerged. No grant membership or filesystem opening is implemented client-side.
