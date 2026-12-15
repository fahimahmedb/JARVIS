# R09 — UTF-8 construction and page-path cost (DEV only)

Claim #7720659115. Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab; source jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56, bridge jarvis/hermes_document.py e77afaed5b0722eb708af82a577d1851cda19d8b, core c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601. Exact source fragments transcribed and FNV32 length+hash independently matched connector/local. No complete module import. Core SAFE_NAME, MAX_BYTES=1048576, digest and Refusal copied exact. Real excerpt of document_result invoked for index only with in-memory synthetic reader and is_running facade, no HTTP/native/Oracle/model, no M04 omission checker, no M06 normalizer or M05 fingerprint. No code change in main or consumer branch.

## Candidate and criteria

Candidate excerpt c1bf868a62bbeccebebaf8a88cadd9af7d5016e8 (1380 B). Remove whole data.decode before strict per-segment decodes, cap backtracking at 3 bytes and reject no progress or invalid chunk with DOCUMENT_NOT_UTF8. Hashes, grants, cap, segment shape, coverage verification and STOP remain as before; no cache or new dependency. Public exception type and message matched, not traceback/cause equivalence (explicit retreat refusal can have no UnicodeError cause). No criterion change: exact output/refusal parity, measurable local allocation gain, no ordinary median slowdown >20% AND >0.5 ms. This is an exploratory filter, not product qualification.

## Executed

Linux x86_64 Python3.13.5 PID412, python -I -B probe.py. Complete final marker and raw output, PID absent; session wrapper lost exit-status retrieval, so exit status UNKNOWN, not claimed zero. Short exhaustive 65793 cases (all 65536 two-byte sequences, 256 singles, empty), 414 boundary cases, 128 mixed seeded documents; 66335 generated comparisons (some fixture contents may overlap), zero divergence. Four additional scope/identity/type/cap precedence pairs, no revoked-read acceptance on tested valid page paths. Independent strict decode oracle and joined text, digest, adjacent greedy boundary check; returned page equality. Timing 5 profiles x 2 paths x 24 AB/BA pairs = 240 pairs; peak tracemalloc 40 pairs separate. Inputs outside timed interval, warm local wall time. Not RSS or cold/native measurements.

PID450 python -I -B challenge.py exit0, 14 distinct malformed max-cap profiles, including invalid last byte after valid prefixes, invalid first byte and continuation runs near first and last cut. All baseline/candidate refuse with DOCUMENT_NOT_UTF8. 336 timing pairs and 56 allocation pairs. No rerun of main campaign. Late invalid ASCII median 0.679975→0.746064 ms; BMP 1.199754→1.258702; nonBMP 1.126078→1.181812; all below exploratory ordinary slowdown filter even if applied to invalid data. Peak allocations lower in all 14 malformed profiles (not an RSS or production guard).

| Profile | Scope | Median ms A→B | Median peak bytes A→B |
|---|---|---|---|
| ASCII 1KiB | build | .005042→.004933 | 1726→1726 |
| ASCII 1KiB | page | .018192→.018157 | 6844→6844 |
| mix 218620B | build | .567726→.429532 | 1311947→566768 |
| mix 218620B | page | 1.377006→1.243454 | 1312279→1194496 |
| ASCII 1MiB | build | 1.419776→1.398233 | 1076334→1076366 |
| ASCII 1MiB | page | 4.367624→4.322822 | 4264589→4264589 |
| BMP 1MiB | build | 2.424324→1.914260 | 3145936→1110263 |
| BMP 1MiB | page | 6.488100→5.795862 | 4265677→4265677 |
| nonBMP 1MiB | build | 2.529934→1.934572 | 5243090→1762305 |
| nonBMP 1MiB | page | 6.140732→5.538885 | 5243422→5008566 |

Decision: PASS_SCOPE_EXCERPT_PARITY_AND_LOCAL_MEASURES / CANDIDATE_CONSUMER_REVIEW_REQUIRED for producer allocation; no current product adoption, no end-to-end gain, no proven significance. Page path attenuates gain; 0% peak improvement on ASCII/BMP cap, 4.48% nonBMP cap and 8.98% mix 218620B. Consumer M04 to determine relevance and qualification; M06 only if canonical normalization path matters. No change of thresholds or protections.

## Reproduction

Decode base64 and gunzip JSON text maps, write only the listed members in fresh mode0700 scratch. scripts-and-logs.b64 Git bb73466186f6f9c2253b17015e9aebfdb05d3f19, 6148 chars, gzip SHA256 9658c636786c849b485342a38fab644709c85e3e08840ed34a0647f08f044f8e. raw.b64 Git 8f0d5f2f4471b2d544685fc067c497487b7dd3ff, 7556 chars, gzip SHA256 3a06d066ead65d04d6a043cfabc5f5d624af86874b75ac31d813666b1b5dae29. Members: probe.py 3e6b9627133294d2ede2937111eedbd1395ac43e, challenge.py 56ad6d7fd796de65403ec38aa4f208bf91ec7f13, candidate.part c1bf868a62bbeccebebaf8a88cadd9af7d5016e8, run.log f2de994760431557a26bbb11fa25e43a77ca10c7, challenge.log 6b67e5d8e4b449618d5be538f5e36a2d96989c87, raw.json 557fd37bbabb83d5d106bc8bd6b06e0e7120ca63, challenge_raw.json 52e435a2c64b37bd3719d4520ca47d2edc4bc48e. All Git blob SHA1s from actual bytes.

Obtain exact pinned memory.py and bridge file above, preserve LF. Slice memory.py from HEX40= to def pinned_document_from_bytes (defs.part 2063 B Git 6b9f2768e7b7430fa4ca28a749c3a907c7239973 FNV 592054d8), from def pinned_document_from_bytes to def document_page (pinned.part 1186 B Git 730b9d112b263f3ce557234bcc48738a03e0f0fc FNV 7165c1fa), from def document_page to def valid_document_query (page.part 3611 B Git e00415aff92c382fc10fbda09860c8c8a8cf1d52 FNV 5db46279). Slice bridge file from def _request to def _checked_projection (bridge.part 3151 B Git 166bf18b454663a6e9220102af964be295808e52 FNV c81b6dc1). All stops exclusive. Verify identity before executing. Preserve historic archives separately; python -I -B probe.py and python -I -B challenge.py only if a new material question requires replay. Candidate is evidence, not product code. No new resource, no cost incurred, no host, model, real project, rights, activation or merge.