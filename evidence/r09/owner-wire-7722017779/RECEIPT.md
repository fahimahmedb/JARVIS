# R09 — OWNER inspection JSON wire amplification (isolated DEV)
Claim #7722017779. Main d8e3a3b80f979d3db49741bd7862a57bf6addaab. Distinct from R09 claims #7721950118 (C composition) and #7721967500 (GET budget); no replay of T03 native, lifetime or search benchmarks. No production modification.
 
## Scope, exact inputs and decision
owner_document.py d799b845013d5b5e3c98d4a777f6da9523e5ee24; exact fragment from def _validate_request to before def _read_live_token (2526 B Git ddc7c0cbd869f146af8d15a45d1d445f374119c2). memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56; prefix through before @dataclass(frozen=True) class SourceTask (9007 B Git 9ab100019d32f19aef97d78bdc0605429102614b). Both local fragment pins checked before and after runs. core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 constants/digest/refusal reproduced in explicit facade; synthetic Reader/head and model parser facade; no full CLI, GitHubDocumentReader/GhReadOnlyGet runtime, GH credential, native model, actual project or host. The serialized baseline reproduces main's json.dumps(indent=2,ensure_ascii=True) + newline as UTF-8 bytes, not actual stdout capture. Other formats are experimental only.
 
PASS_SCOPE_LOCAL_PROJECTION_AND_SERIALIZATION / OBSERVED_WIRE_AMPLIFICATION / NO_CHANGE_REQUIRED_CURRENT_CLI / PARK_FORMAT_ADOPTION. Output source cap is not output wire cap. Real parsed projections preserved across all three formats in the eight profiles, independent byte/UTF8 boundary and search oracle, source Git/SHA256 identity and selected page checks, synthetic HEAD/read sequence. Exact guard refusals retained for aggregate 4 MiB + 8, invalid newline query, page index beyond document. No changes to limits, criteria, format or authorization. No claim that downstream consumer accepts UTF-8 wire or has same limits. No proof of performance at mission scale.
 
## Observed sizes (bytes incl newline)
| Profile | source | projected matches | current pretty ASCII | compact ASCII | compact UTF8 |
|---|---:|---:|---:|---:|---:|
| single_small | 482 | 2 | 3023 | 2268 | 2268 |
| dense_ascii | 134960 | 640 | 403723 | 279901 | 279901 |
| dense_bmp | 390320 | 640 | 1164765 | 1041487 | 571585 |
| dense_nonbmp | 518000 | 640 | 2073329 | 1949507 | 717555 |
| dense_control | 134960 | 640 | 1288333 | 1164511 | 1164511 |
| aggregate_cap | 4194304 | 640 | 404634 | 281356 | 281356 |
| no_hits | 134960 | 0 | 43499 | 39613 | 39613 |
| separate mixed challenge | 550770 | 640 | 2172549 | 2048727 | 881367 |
 
Mixed challenge: two selected 16 KiB NUL pages plus non-BMP matching lines, 8 sources, 4 distinct queries, limit 20, 2 requested pages. Pretty output 75,397 bytes over 2 MiB (MAX_RESPONSE_BYTES upstream, not downstream requirement). Compact UTF8 -59.43% bytes in this challenge; decoded projections identical. Dense control input amplifies 9.546x; aggregate-cap input shrinks to 0.0965x; no universal input/output ratio. Compact ASCII removes whitespace but control escapes remain. No proposal to weaken guards, truncate evidence, use compression or change output schema. Consumers M04/M05: if/when admitted dynamic path uses this manual shape, distinguish source byte budget, individual GET byte budget, projection bytes, actual token budget, downstream limits, and encode/parse cost; no gate added for current manual pilot.
 
## Measurement / limitations
Python 3.13.5 Linux x86_64 Chat container private scratch. PID407 terminal PASS_PROJECTION_ORACLE_7_PROFILES_3_REFUSALS; PINS_POST_OK; initial wrapper used tee without pipefail, independent Python exit code not captured, no claim of separately verified exit. PID436 distinct mixed challenge, pipefail shell success, terminal PASS_DISTINCT_WIRE_CAP_CHALLENGE; PINS_POST_OK. Both PIDs no longer observed matching scratch. 84 AB/BA timing pairs (7 profiles x2 variants x6), 28 separate allocation pairs (7x2x2); raw persisted per profile, verified counts. Challenge is size/parity only, not timed. No measurement of actual terminal I/O, RSS, end-to-end mission, native ARM, network, tokenization. Example dense_nonbmp current vs compact UTF8 median 1.899 -> 1.491 ms, tracemalloc peak 4147403 -> 2045364 B; small/ASCII compact UTF8 can be slower, no general latency win. Synthetic fixture choice, not representative frequency or maximum proof. Counterexample to wire size assumption, not a bug in current upstream cap.
 
## Reproducer / archive
archive.b64 Git 89e1c05ebd64da9858f81c673ae627bc18ac189a, 8117 bytes incl LF; gzip 6085 B SHA256 dee9a200ea234dad30bb5a74b3da31c90fb622fe89e90fb3ce7a1d028b3d480c, decoded JSON map of six text members: probe.py 1defd6ab12e7639d14c997a96127bb5e1961c733; challenge.py 0ccb93728b0cf2b6603537b02c4b6c5d3e789105; raw.json d6da7147e2cd094912971640707cb2fb33d937ac; terminal.log a1631fb4a05f5900eb60b019486ba5373c98a17a; challenge.json 3968526b7d3ec90a153be37cd216ef042f556c26; challenge.log 7306b23d577dd2c38b2b57d5fb8f145094803958. Reconstruct the two exact fragments from pinned main in a new private scratch, preserving LF, verify Git blob hashes. Decode gzip JSON, write only named members; run python -I -B probe.py and python -I -B challenge.py only for a material new question. No rereun required for this receipt. Archive remote GET blob/length matched local before receipt.
 
No Oracle/Mac/Quant, project credentials, new rights, model, host, spend, activation, merge/main/ETAT, Work/Codex/automation. M04 owns any product decision. No independent review claimed. Next: consume other R09 terminal(s) without duplication; measure actual mission I/O only if admitted, otherwise PARK format.
