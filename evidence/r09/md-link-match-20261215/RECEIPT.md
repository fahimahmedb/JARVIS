# R09 — native link matcher / hybrid candidate — local evidence only

Parent evidence: 9ddc09a043b3360c2a52692763f15a40d4e63eeb; coordination #21 comment 7719459838. Same original source pin and exact receipt/guard excerpt as preceding lot; no product modification.

Archive evidence.json.gz.b64: git blob 2188cb6cc3c207e1a05033d9e49e286bba042c0a; decoded gzip SHA256 e9fe5406819c2db6ef22d1f8271ffb3c2b86c6ab1cd6830d6886845be40f8586. Contains exact scripts, candidate excerpts, stdout, all timed pairs and allocation measurements. Restore in isolated directory with receipt.py, guard.part, native.part and md_cost.py from previous pinned harness; decode gzip JSON and write each named file. No native runtime access. Commands timeout 20s python -I -B match.py and timeout 24s python -I -B hybrid.py; both exited 0. Python 3.13.5 Linux x86_64; PIDs 768,820. match.py SHA256 b2c7c769d87faf1bbb64b13d09f7b319b224b9de86dbc6f075fc54c58f48306a; hybrid.py SHA256 8502408fe9ab4c4c7f98d62e95413cc741efd3a3f0699545bbe13dfca7787dc9. Native source blob e824ef56bb7b4092e82c80af9cac0c957abd2caf excerpt FNV 3ccb5106; receipt c6dad37397d7aa2853b3b05822baff6bb5d619f8; guard excerpt FNV 85a4d66c.

A: candidate excerpt 25e81eaa23af2a76cda0cbfbfe0d797685b748d2. Exact collapsed and normalized parity for 117649 exhaustive strings, 2200 random, 13 explicit; 12 whole receipt comparisons incl rejection/revocation. 24 paired timings. Failed predeclared ordinary criterion: dense links 2.230 to 5.693ms. Residual criterion also false because unrelated-link fixture lacked closing bracket before valid link: original regex legitimately matches the entire opening run. Keep both failure and fixture, do not mislabel it as residual.

B: hybrid candidate excerpt b6e98c3243b4ea1225478df498749d1111e11f3a. Native substitution preserved for no repeated opening bracket within same closing-bracket region; otherwise use original regex anchored at first opening of each such region, preserving leftmost matches and skipping redundant start positions on failure. Non-exact-str fallback to original. No change to bound quote, authority or receipt verification. Exact collapsed and normalized parity for 823543 exhaustive length-seven strings, 1500 random, 13 explicit; 12 whole receipt comparisons, 24 paired timings. Corrected unrelated-link fixture includes closing bracket and non-link marker. Predeclared both residual >=10x and ordinary <=20% or <=0.2ms regression: PASS locally.

Median ms original -> hybrid:
- ordinary 16KiB 0.304 -> 0.314
- links 16KiB 0.398 -> 0.388
- dense links 64KiB 2.058 -> 2.102
- malformed 8KiB 176.270 -> 0.215 (820.35x)
- unrelated valid link 8KiB 186.491 -> 0.174 (1069.39x)
- mixed 8KiB 12.972 -> 0.197 (65.85x)

Traced Python peak allocations only, not RSS. No universal complexity guarantee, finite parity tests not formal proof. Timings synthetic, not representative fleet latency. Fixture memory and loader; full receipt functions locally exercised, no Oracle, Hermes native, model, real project or E2E mission. Decision: CANDIDATE_LOCAL_PASS, independent M06 review and native qualification required before integration. Earlier partial path remains PARK; scanner alone REJECT. Do not rerun completed lots absent new evidence or material decision. No product files or main/ETAT edited, no activation, no additional cost committed.
