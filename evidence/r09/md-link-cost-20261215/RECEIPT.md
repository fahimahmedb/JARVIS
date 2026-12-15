# R09 — Markdown normalizer cost, 15/12/2026

**PASS_SCOPE_OBSERVED_SYNTHETIC_LATENCY / PARK_PARTIAL_FAST_PATH / RESIDUAL_CONFIRMED.** Independent continuation of quote snapshot experiment #7719351933, not PR81 or M04/R07. No product file touched. Input documents synthetic only. No security exploit or native/production incident claimed.

Source pin and preparation are identical to ../quote-snapshot-20261215/RECEIPT.md: complete receipt blob c6dad37397d7aa2853b3b05822baff6bb5d619f8, guard excerpt FNV32 85a4d66c, actual upstream normalizer excerpt FNV32 3ccb5106 from full remote e824ef56bb7b4092e82c80af9cac0c957abd2caf. Existing loader and memory acquisition represented by explicit fixtures; actual receipt, bound-quote checks and normalizer execute. Candidate excerpt Git SHA f2fdc8e51c0a545acd72f2886ceef4927c3f629c is scratch only. It avoids link substitution only when exact str lacks the necessary closing-bracket/open-parenthesis token. No change to bound quote checks or native pinned source.

## Experiment 1: bounded, partial terminal

Command: timeout 35s python -I -B md_cost.py (container tool also bounded). Python 3.13.5 Linux x86_64. The terminal tool reported timeout; exact shell exit/PID UNKNOWN. Process listing afterwards showed no matching process. The six completed profile medians are retained from exact stdout log. No final JSON or PASS line; do not claim full execution of the intended seventh profile. Reaching the first profile followed successful assertions in the pre-timing control flow (19,608 finite strings, 600 random strings, 13 explicit controls including subclass, 11 full receipt comparisons). No separate terminal record for those counts. The six completed medians each followed six alternating paired runs with receipt equality checked; raw per-pair data was not saved before timeout. No replay of completed six profiles.

| Synthetic profile | Original ms | Candidate ms | Original/candidate |
|---|---:|---:|---:|
| plain 16 KiB | 0.271 | 0.284 | 0.96 |
| valid-link 16 KiB | 0.363 | 0.383 | 0.95 |
| bracket-heavy no-link 2 KiB | 11.934 | 0.051 | 232.08 |
| bracket-heavy no-link 8 KiB | 176.036 | 0.157 | 1119.71 |
| bracket-heavy no-link 16 KiB | 736.785 | 0.287 | 2566.52 |
| bracket-heavy no-link 32 KiB | 2945.282 | 0.481 | 6124.98 |

Local cost observed, not a global JARVIS speedup. Approximate 4x original growth from 8 to 16 to 32 KiB under the tested structure; no general complexity guarantee.

## Experiment 2: new smaller residual-only profiles

Correction to the test harness: only previously unmeasured residual cases, max 8 KiB, progressive JSON checkpoint, explicit 20s timeout. No re-execution of first six profiles. PID628 exit0, 4 profiles and 24 pairs, complete raw JSON. Actual result/trace equal. The candidate does not address documents with unrelated valid or malformed link markers, so the partial fast path is PARK, not an integration recommendation.

| Residual | Original ms | Candidate ms |
|---|---:|---:|
| malformed marker 2 KiB | 11.615 | 12.973 |
| malformed marker 4 KiB | 45.199 | 45.605 |
| malformed marker 8 KiB | 177.597 | 179.609 |
| unrelated valid link 8 KiB | 208.244 | 209.051 |

## Exact evidence and reproduction

[evidence.json.gz.b64](evidence.json.gz.b64) Git blob 2ad38e09afe884dd77a0d781196941e3767bdc89, gzip SHA256 98314e5672528736f9eab16787c62eaa907684283c70941b24c1d1f899ad47cf. Contains exact md_cost.py SHA256 6be9acfae176527f62f13768c80c20ae0f91e40395c5ff7c1cd3d041b0f6fced; md_residual.py 21f21ea4ec8c0648d3aa3d7d73b291e17bf175d283dc43f545c264d2002fa095; first incomplete stdout cc90c7ac16cc1d97521da98a090179248feb31d1eed01391c6098cc09208f5a6; residual stdout a825534dafb86aac27fc6c6df79eebe9494ba03604ada0b149a6ea8844ea0fdf; residual-result.json da76ef45140caddf3dc976f98887d8fc6962b439f12de0b5eaa8073c076a2682. Git readback exact against local hash. Extract archive in isolated local scratch using base64.b64decode -> gzip.decompress -> json.loads, writing only these five filenames. Prepare source excerpts as in prior receipt. Run residual harness if needed, not automatically repeat completed first profiles or timeout. No Oracle/Mac/model/project access or deployment.

Decision: preserve existing product; partial fast path alone not sufficient. M06 to consider actual bounded document normalization cost and review a more complete correction only if equivalence and residual challenge established. No new gate, permissions, native upstream modification, main merge, or additional cost.
