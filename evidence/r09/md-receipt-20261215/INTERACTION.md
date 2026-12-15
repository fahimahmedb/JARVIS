# R09 — interaction 2x2: PASS_SCOPE_PARITY / PARK_MEMORY_ADOPTION_FOR_FULL_PATH_PEAK
Claim #7719974215. Base d8e3a3b80f979d3db49741bd7862a57bf6addaab. Distinct from prior local coverage and normalizer tests: only full FIND_MANY composition at the 1 MiB document cap, four arms, including noncanonical segmentation and mutation between both coverage checks. Existing seven pins and module setup from preceding RECEIPT.md, plus exact memory candidate excerpt 65fd5fbb38c2ff4e778965c8fe0e204cc54cdcca (full candidate blob 0f4fb2b94218ca2370032af8c37d0adb1894ea71, #7719798026). Normalizer candidate b5121965f0e977f2df14e10efc9aabf3bf461903. No source modification, no product merge.

PID811 Python 3.13.5 Linux x86_64 exit0. Seven four-arm parity scenarios, 28 invocations (5 nominal, 2 inter-check tamper), identical results/trace. Mutation at first transfer guard after first coverage and search, same byte length and recalculated segment hash, rejected by second coverage as DOCUMENT_COVERAGE_IDENTITY in all four arms, including noncanonical segmentation. Nominal exact digest, quote, context, UNKNOWN, authority false. No security reduction.

Four arms: 00 baseline, 10 memory-only, 01 normalizer-only, 11 both. 40 timed quartets (8/profile), 20 allocation quartets (4/profile), balanced rotated ordering, 240 measured calls. Separate tracemalloc peak measurements. Fixture generation outside measurements. Predeclared materiality screen for memory incremental effect 11 vs 01: at least 20% peak reduction on at least 3/5 profiles, no peak +10%, no median latency +20%. Result FALSE, no peak change on any profile, all four arm peaks identical within each profile. Medians:

|Profile|Peak bytes (all arms)|Time 01 ms|Time 11 ms|
|---|---:|---:|---:|
|ascii-long|4217911|23.5866055|25.374438|
|ascii-lines|4612843|27.054770|26.9097765|
|unicode-long|9461270|20.895685|19.092820|
|markup-lines|11662826|49.074261|48.840549|
|noncanonical|6320005|27.0308795|24.995389|

No full-path peak benefit demonstrated, despite earlier real component peak reduction. Incremental latency -8.63% to +7.58%, insufficient for a general performance claim. PARK adoption of memory candidate on full-path peak rationale alone. Keep evidence for other proven consumers if a material question arises. No new optimization chase without a measured bottleneck. Normalizer proposal retains previous scoped result, not adoption. Not RSS, native ARM, real tool/model, mission or E2E proof. Fixtures synthetic; core/loader façades as in preceding receipt. No new authoritative rights or actual runtime access, no Oracle load, no cost, no Work/Codex/automation.

Reproduction: interaction.b64 exact Git blob a7d14cf0b9fa965fe20849c953c9f5f6f54899e1; gzip SHA256 4b2d260fe0555fc23ded91348ff58023234fcec97edac093607a3e26e0d57d0e, 6508 base64 chars + LF. Decode gzip JSON, write only named interaction.py, interaction-raw.json, interaction.log. Reuse earlier probe.py and seven exact inputs from RECEIPT.md, add candidate-excerpt.py exact pin above from coverage archive or candidate slice. python -u interaction.py executes new interaction only, not prior campaign; preserve historical output, no routine rerun.

Decision: PASS_SCOPE_LOCAL_FOUR_ARM_PARITY / PARK_MEMORY_ADOPTION_FOR_FULL_PATH_PEAK / NO_CHANGE_REQUIRED current product on this rationale. Consumer M04/M06 remains responsible for decision; no integration or activation.
