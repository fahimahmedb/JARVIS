# M01 — offline mission timing phase topology (2026-12-14)

Status: PASS_LOCAL_CANDIDATE / REVIEW_REQUIRED. Not an admission, runtime test or promotion.

Baseline main 57ce607b7d945dd13282e8048ce04f82a6b47f41; tools/m01_mission_timing.py blob 0c1883c73ccdda879b99e98b65f68dc40e4faf1b; unchanged existing tests blob c45628591064e47b35f2d343eb0da0c959a11f94. Both local copies verified with git hash-object before execution. Python 3.13.5.

Reproduced: model_child nested under preflight, copy_inputs, prepare_envelope or cleanup was accepted even with HTTP/token accounting. 8 failing subtests (4 parents x with/without response), plus CLI false exit 0 on cleanup (9 failed assertions, 4 test methods, RED exit 1). The ordinary parent and no-model controls passed.

Minimal repair: model_child must be directly under transient_execution. No change to measured clocks, HTTP sum, partial-failure semantics, native counts, admission or qualification. GREEN: python -m unittest discover -s tests -v, 17/17 methods (13 existing + 4 new), exit 0; CLI invalid archive now exit 2 with no stdout. No new host or model execution.

Primary historical compatibility check: all 21 outer.log paths in the dedicated-model evidence subtree at pinned main read via GitHub. Phase-stack inspection (not a rerun of the full Python parser): 20 contain one model_child start directly under transient_execution; qa-meminfo-direct has none. No topology conflict observed. Examples: native-exclusive-arm-cold 876704a4fc8f733312dc3bd224f52d2f6146b3d4, native-prefix-zero 82c0352e6bc38d0415ef86f4a8bce4f45b3c74a9, native-reference-double fdb946c4072144f20816ba33f6b40751d31963eb, devpair-compact 87963b694f958df967872625fbd3eb7d4b52f742. Full archive replay not claimed.

Candidate blob 81d557b574e40400064b74b05b1d91d49113bde4; added test blob 38fb8f3b36bd6cbbc832bc784cd17d95e011f120. Complete RED/GREEN stdout/stderr logs bundled as gzip JSON/base64 blob fc8c99890c0a5b79990b1d9578b18b55c6fd0677. Decoded red.log git blob da6548e57532e25500b64a74be8fdcd6e3b0fe7a, green.log 987ff73ab20202a69e281a402ea2455f70b0acf1. SHA256 respectively 60f1a8dbc6e4fa2a0b318b656a7c50dd021436f8af05bd9b07d525c36f2ed333 and dcace2c5a14b493590dbdc38dafe23a0533ed00f4470695239cda82fd01a84f5.

Scope M01 offline report only. No new authority, expense, host access, deployment or status promotion. Reviewer distinct required on exact PR HEAD. C2/R4 and T-CU03 remain governed by existing admission.
