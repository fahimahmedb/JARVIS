# R09 — PAGE path four-arm interaction, DEV-only

Claim #7720845954, distinct of #7720659115 and historical FIND_MANY #7720042916. Main base d8e3a3b80f979d3db49741bd7862a57bf6addaab. Reuse earlier receipt and exact fragments, no earlier campaigns rerun. Coverage-only candidate full file 0f4fb2b94218ca2370032af8c37d0adb1894ea71 (GET evidence/r09/coverage-buffer-20261215/candidate-memory.py at 9fafa99aa413d8f5049665c4fd934412927a5dee); direct comparison verified it differs from baseline memory.py only in page.part: 3639 B FNV32 b8478d93, Git c31a1b2748fe2aaa08e80b7a0439134c8e9cbe56 locally. Construction candidate c1bf868a62bbeccebebaf8a88cadd9af7d5016e8 exact. 00 baseline, 10 construction only, 01 coverage only, 11 both. No change to native/consumer branches, no cache, no weakened guard.

## Real experiment

Linux x86_64 Python3.13.5 PID637, python -I -B interaction.py, exit0 observed. Distinct scratch, same core definitions and excerpt hashes as RECEIPT. Executed exact document_result page path with synthetic reader and running-state fixture. 42 scenarios x 4 arms = 168 calls, exact output/refusal and guard/read-count equality; nominal first/middle/last pages, valid noncanonical split canonicalized, altered first byte with fresh per-page hash rejected whole identity, wrong scope and index, three STOP checkpoints, UTF-8 crossing, empty and invalid final byte. No model/tool registration/HTTP or real-project run; no new proof of native admission or STOP persistence.

6 profiles x 16 rotated timing quartets = 96 quartets / 384 calls, separately 24 allocation quartets / 96 calls; warm, tracemalloc peaks not RSS, same inputs, no trace during timing. Predeclared materiality filter 20% full-path peak reduction vs 00 on >=3/5 cap profiles, no peak +10%, no median +20% AND +0.5ms. Result 5/5, false, false. No threshold change.

| Profile | Peak bytes 00 / 10 / 01 / 11 | Median ms 00 / 10 / 01 / 11 |
|---|---|---|
| ASCII cap | 4264561 / 4264561 / 2183725 / 2183725 | 4.409532 / 4.333633 / 4.293492 / 4.258130 |
| BMP cap | 4265649 / 4265649 / 3146268 / 2193005 | 6.532873 / 5.882330 / 6.424906 / 5.912236 |
| nonBMP cap | 5243422 / 5008538 / 5243422 / 2928688 | 6.931928 / 5.444938 / 6.449032 / 5.590206 |
| mixed cap | 6292015 / 5460290 / 6292015 / 3414496 | 8.287540 / 7.468815 / 8.145096 / 6.610014 |
| noncanonical ASCII cap | 4265577 / 4265577 / 3226320 / 3226352 | 6.770160 / 6.156403 / 6.660956 / 5.977223 |
| mixed 218620B | 1312279 / 1194468 / 1312279 / 780803 | 1.445438 / 1.258436 / 1.416334 / 1.214064 |

Decision PASS_SCOPE_PAGE_FOUR_ARM_PARITY_AND_MEASURES / CANDIDATE_COMBINED_CONSUMER_REVIEW_REQUIRED. Useful local peak drop 24.36–48.80% at cap, combined helps where isolated candidates did not. Not a qualification of complete native mission; prior PARK memory adoption on full FIND_MANY path remains valid for that scope. M04 to decide adoption/review (including full source and other caller paths); M06 no forced pin change. Before attributing mission gain, measure real reader composition or admitted path, check upstream temporary allocation. No code change in main/ETAT, no merge, no activation, no host/model/network/real project, no cost incurred, no permissions modified.

## Reproduction

interaction.b64 Git 36065d85e9f29df7a3663f264029a376478c8c37, 6656 chars gzip SHA256 d14470cb26a0bbf1a5d7cf97c1d854c15546e0c3f225465a907f5d9fd9dd22e1. Decode base64 gunzip JSON mapping named files to texts, stage only in fresh mode0700 scratch. Members interaction.py 737d52f1ca128bb3c3139e53ae95b4af77fb6472, interaction.log 2725245b5c7290885216dfce232368f4eb0dc046, interaction_raw.json d029ac7256522bcc65966b4e90792e1bead22417. Reuse probe.py from scripts-and-logs.b64 and four source fragments using RECEIPT extraction instructions. Run python -I -B interaction.py only when materially necessary, it executes setup only and the new experiment, not previous test campaigns. Preserve historical logs and raw data.