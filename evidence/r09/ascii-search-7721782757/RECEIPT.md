# R09 — bounded literal ASCII search, isolated DEV
Claim #7721782757. Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab, memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56. Exact query+search excerpt 1819 B FNV32 55842052 Git dbf8c73f5715810e8278e29eee8eb1a5997334db; exact constructor excerpt 3249 B Git 2037eb76287a2facbff33431ff1c6a1df26fa2cb. Core constants/digest/refusal reproduced; no full module/runtime admission. No replay of earlier regex/bytes or FIND_MANY campaigns. No lifetime/coverage/constructor hash candidate applied.

Decision: OBSERVED_LOCAL_PARITY_AND_PERFORMANCE / CANDIDATE_C_FOR_CONSUMER_REVIEW / INCOMPLETE_RAW_EVIDENCE / NOT_INTEGRATED. A original, B ASCII miss avoids split (4978a1d356b5f137c87d0da98d922b76e228d012), C bounded ASCII sparse search (f19c4680c0b1776e2fe9e029005c4e0580ed76e1, candidate.part). C only takes fast path for exact str query and ASCII joined text; validated query contains no LF. Up to 16 matching lines, not 16 occurrences; 17th triggers exact old scan. Non-ASCII and other query types retain old scan. No change to output projection, refusal, limits, LF convention, offset contract, scope or guard. Both variants delete temporary joined string and split list before output construction to avoid new retention.

Python3.13.5 Linux x86_64 local Chat. Initial 120s container timeout: primary stdout partial.log has 1000 nominal cases checked against independent byte-based oracle and 14 adverse cases (three arms each; malformed synthetic document included), then nine completed profile medians. Initial PID and terminal exit unknown; individual paired raw data for nine profiles lost because original harness wrote raw only at end. No surviving matching bench.py process observed afterwards. No full initial-run PASS. Residual script skipped all completed cases/profiles and executed only unicode_miss, unicode_dense, small, same 8 timing/2 allocation pairs per candidate; saved raw per profile. PID679 terminal log PINS_POST_OK and inner PROCESS_EXIT=0 observed, outer tool wrapper reported status1; discrepancy retained, not a fully green wrapper. PID679 absent afterwards. Combined medians from 12 completed profile lines, not a rerun or fabricated raw. Loops report 192 AB/BA timing pairs and 48 separate allocation pairs total across both variants (only last 48/12 raw pairs preserved). Independent oracle profile checks also passed before each measurement. Input fixtures prebuilt outside timing/allocation, no RSS, native, network, actual model or project.

| Profile | A->C median ms | A->C peak bytes |
|---|---:|---:|
| ascii_lines_miss | 2.903454 -> 0.577286 | 2889497 -> 1049377 |
| ascii_tiny_miss | 59.954554 -> 0.5576915 | 5746041 -> 1049377 |
| ascii_lf_miss | 114.226992 -> 0.5475115 | 9513657 -> 1049377 |
| ascii_rare1 | 2.8543135 -> 0.744565 | 2889497 -> 1049377 |
| ascii_rare8 | 2.9190055 -> 0.879885 | 2889497 -> 1049753 |
| ascii_rare16 | 2.848850 -> 0.904256 | 2889497 -> 1049753 |
| ascii_dense | 3.966228 -> 4.2379805 | 2889497 -> 2889785 |
| ascii_dense_tiny | 23.726941 -> 23.8176865 | 1404953 -> 1405241 |
| ascii_long | 0.5898145 -> 0.2787105 | 3146129 -> 3146133 |
| unicode_miss | 15.000007 -> 15.4738315 | 9747200 -> 9747200 |
| unicode_dense | 19.3175995 -> 18.5940395 | 9621856 -> 9621856 |
| small | 0.034522 -> 0.035899 | 936 -> 936 |

Prefixed filter >=10% AND >=0.5ms improvement on >=2 target profiles, no peak +10%, no slowdown >20% AND >0.5ms. Combined filter B passes 3 miss profiles, C passes all 6 miss/rare profiles (3 additional rare positives), neither crosses regression filter. C selected for further scoped DEV composition/review, not adoption. Counterexamples: B faster than C on miss, dense ASCII C +6.85% and Unicode miss +3.16%; no universal acceleration. Rare profiles C median reduction 68.26–73.91%, peak reduction ~63.67%. Initial raw incompleteness prevents full qualification/statistical certainty; do not infer native mission gain or add historical memory gains.

Archive evidence.b64 Git 1f5577c52c9ece2c3e606378d603df1a2e582707 (10309 bytes incl LF), gzip 7730 B SHA256 c924ce80f49d2b22ff8c07f89574707f15748bc13045a0f9871f28c71652b078. Members Git pins: query.part dbf8c73f5715810e8278e29eee8eb1a5997334db; constructor.part 2037eb76287a2facbff33431ff1c6a1df26fa2cb; bench.py 915639a64742657e35a29b296bde06a77780d29a; residual.py 171396e54a705812ea35d78a3580bd484f382e58; partial.log 1259f8076044f04fbfb5c5ac7409a9b4c00c113d; residual.log 85ca0b678894d89d48b7b9b54c4aeb0b5435a865; residual_raw.json 9f666b1c609f6caf6b46a999b1c93d4501df8dd6; combined.json 96b9da7f0b87fcc9e7fd02505cee16f77401833b. Reproduce only for material new question: decode gzip JSON, verify exact pins, extract named files in fresh private scratch. Run python -I -B bench.py with sufficient bounded time and per-profile raw persistence (the historical harness timed out); residual.py reproduces only three residual profiles. Preserve historical logs and no duplicate count.

Consumer M04 owns review/integration; next discriminant only if independent: cost on original OWNER inspection composition with exact search candidate, NOT prior owner-lifetime candidate. No main/ETAT, Oracle/Mac/Quant/model/real project, new rights, merge, activation, added cost, Work/Codex/automation.
