# R09 — M04 bounded UTF-8 cut scan / full verifier comparison — DEV only

## Identity and collision
Base 775832eda472762372c04ff0700d1add97de9d30; canonical jarvis/hermes_document.py e77afaed5b0722eb708af82a577d1851cda19d8b. Candidate 57ca9ca9d98459267db901590aa26ef79994547d. No product file changed on this branch. Other R09 receipt #7719698172 (8c8e6c4b5d8ba4d86ec40cb2700639c7f95eba6d, receipt b59c445fe3ede4710d52771038344c9a1e58560c) was discovered at the pre-publication check: overlapping target, different scalar early-break implementation, slice-only evidence. Do not aggregate its counts with ours or claim independent novelty of the isolated cut target. Distinct contribution: bounded byte-scan candidate, independent prefix-encoding comparison and exact full-checker comparison. No head-to-head comparison of the two candidates, no recommendation to consume both. M04 decides whether either is worth reviewing; product/mission adoption PARK.

## Change and scope
For exact built-in str only, encode validated UTF-8 once and scan internal byte offsets between the same necessary page cut bounds; reject continuation bytes and calculate width from UTF-8 lead byte. Preserve constrain and original scalar loop for subclasses. Other checker/registry guards unchanged. Original fragment e097491a4e3d2bb889324e96dfb3126ecc0a4730, candidate fragment 35dada94860ac716d014e4f992dc0af3339f04a9. Full file source transcription whitespace mismatch detected by hash and corrected before execution; no full tests on mismatched source. Extract exact _request and _checked_projection AST nodes and use producer excerpts from jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56 (41–88, 156–195); synthetic DocumentGrant/core facade, no native grant/registry/transport. Index path unchanged but NOT separately tested; full.py's comment is broader than actual campaign.

## Executed (Python 3.13.5, local isolated scratch)
Fragment bench exit 0: 11956 comparisons (11520 seeded, 432 transition, 4 subclass), original and independent prefix encoding oracle; 90 paired batches. Screen fixed before timing: >=15% and >=0.1ms savings for 12 witnesses on two heavy profiles, no >10% regression. Passed.
Full bench exit 0: 1248 original/candidate comparisons, 182 nominal accepted, 1066 mutations (1046 refused, 20 accepted identically). 156 paired batches, 13 profiles. Exact PIDs of these two completed invocations not captured. Full checker median ms:
no_hits 0.02335490 -> 0.02277085
single_short 0.02958819 -> 0.02839752
ascii_overlap 0.13495376 -> 0.13661776 (1.23% slower)
unicode_overlap 0.18736384 -> 0.17170017
ASCII 1/16/61: 0.77000532 -> 0.19832206; 0.87613564 -> 0.35691302; 1.00986934 -> 0.58808873
Unicode 1/16/61: 0.95067129 -> 0.22277294; 0.95642764 -> 0.31879228; 1.14491654 -> 0.60247260
shifted 1/16/61: 0.89760877 -> 0.20395994; 0.95638131 -> 0.31722961; 1.13949385 -> 0.60762436.
Screen >=10% and >=0.1ms savings on two crossing profiles, no >10% regression on noncrossing profiles: passed, not an official product criterion.
Challenge exit 0 PID2619: 12 common-cut contradictions refused by both arms, 24 individual excerpts accepted; inspired by existing M04 common-cut test 1e1ce67272f5f4c80d08621a7796142bcee2204e, extended boundary/order coverage, not wholly novel semantic oracle. 
No memory/RSS measurement, no real device, Oracle, model, end-to-end mission, installation or activation. Local time saved is not mission time saved.

## Reproduction
Stage exact original.py from base and verify Git blob; unpack base64/gzip JSON mappings to files in scratch. Run python -B bench.py; python -B full.py; python -B challenge.py. Harness f1373cd29d1f29fd2893676412e0e3f4e3c56b7c gzip SHA256 c8ecd6a9308ed0b9927fbeccfc3ccf03a9f1f0c054331669867950e5674317b7 (6 members). Raw ff0d245f884bd2cea06012a2b660e41a6366f06b gzip SHA256 da9b51549b141c6a8d953a5ddba91ab1475a9d7baacddc5a05513e11b3863130 (4 members). challenge.py 07584b063f9a643a4e903ef4154c30efd55bc553, challenge.log f7b9dab11be9926fcb025c3783e9bab393bdc8d6. Retain all guards and source scope. Next: M04 comparison/review only if material full-path workload established. No further variant investigation absent new evidence.
