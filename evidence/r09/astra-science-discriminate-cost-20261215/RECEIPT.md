# R09 — Astra III `science.discriminate` call-local graph-order reuse

Date: 15 December 2026  
Disposition: `PASS_SCOPE_SYNTHETIC_COST_CHARACTERIZATION` / `CANDIDATE_DEV_ONLY` / `PARK_ADOPTION_PENDING_R08_INPUT_SHAPE_GUARD_AND_M02_REVIEW`

## Canon and ownership

- Base `main` HEAD: `7d86fa7dc1986e12499b663cddb76a9461ca79d7`.
- Base `ETAT.md` blob: `06f095970f0e0e7cac9d866c618e2a36099c5ef7`.
- `MANDAT.md`: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md`: `60aacdfab4617ce65fbb07360c2ab221e604d411`.
- R09 role: `bb8e81d935304495ef76dc14297d2fe34375e3c7`.
- R08 source support branch HEAD: `594c56e35734355a73ad24485d5651797edbb037`.
- R08 witness blob: `a7fe9e271085b75c147ec75eec52d0219ac1734a`.
- Astra III research snapshot: `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Astra `science.py` blob: `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Astra `strategy.py` blob: `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- M06 consumer review #7739979470: branch HEAD `40a3c0e79cabf6739d335058c1b663e2e5fbb289`, receipt blob `dd5463688bf4975f87a49a66942ea548ea2d3c95`.

R09 did not modify the R08 branch, Astra research branch, `main`, `ETAT.md`, any PR, model, runtime, Oracle, Quant service, project data, permission, or activation. This support branch contains evidence and a development-only candidate only.

## Question and minimal candidate

The pinned `discriminate` calls `predict` for each compatible model's baseline and again for each affordable experiment. `predict` rebuilds and validates the same model graph and performs two topological sorts per call (`impact(...).static_order()` and its own `TopologicalSorter.static_order()`).

The candidate caches only the validated topological order and its ordered parent signature **inside one `discriminate` invocation**, keyed by the equation dictionary identity. It reuses the order only while the same dictionary, key set and parent tuples remain; a changed graph is revalidated and re-sorted. It does not cache predictions, tables, outputs or state across invocations. Table shape/type checks and intervention validation still run for every prediction. The existing public `predict` function is not changed.

The candidate is not an Astra source patch and is not integrated.

## Source pin verification

`bench.py` embeds the exact `require` / `natural` / `label` / `impact` / `frontier` and `predict` / `discriminate` fragments from the R08 witness and verifies their SHA-256 before compiling:

- helpers fragment SHA-256: `4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc`.
- science fragment SHA-256: `dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a`.

This is exact fragment reuse, not execution of the full Astra package/import graph.

## Tests and measurements actually executed

Runtime: Python `3.13.5`, Linux x86_64, isolated scratch. Command: `python3 -I -B bench.py`; process exit `0`.

- 500 new deterministic baseline/candidate equivalence scenarios: PASS.
- 160 independent finite-assignment oracle scenarios (2–5 variables, 1–8 models, 0–8 experiments): PASS.
- 8 malformed/refusal parity cases: PASS.
- 3 cache mutation challenges (changed graph/cycle, invalid table, valid restoration): PASS.
- M06 malformed-input challenge preserved exactly: `models={"M1": None}` raises the same `AttributeError: 'NoneType' object has no attribute 'keys'` in baseline and candidate. This is a pre-existing issue, not fixed by R09.
- 120 AB/BA paired timing comparisons per profile, 360 total; candidate won `360/360` pairs. Median and p95:

| Profile | Baseline median | Candidate median | Median gain | Saved per call | Baseline p95 | Candidate p95 |
|---|---:|---:|---:|---:|---:|---:|
| 5 variables / 8 models / 8 experiments | 1.795678 ms | 0.464143 ms | 74.15% | 1.331536 ms | 2.076273 ms | 0.578376 ms |
| 16 variables / 16 models / 16 experiments | 24.198097 ms | 5.311931 ms | 78.05% | 18.886167 ms | 28.625118 ms | 6.286586 ms |
| 32 variables / 24 models / 32 experiments | 154.096946 ms | 28.481164 ms | 81.52% | 125.615781 ms | 191.608585 ms | 37.129098 ms |

Instrumented `TopologicalSorter.static_order()` calls:
- 5v/8m/8e: `144 → 16` (`−88.89%`).
- 32v/24m/32e: `1,584 → 48` (`−96.97%`).

Memory observations:
- `tracemalloc` peak (median of five alternating measurements; not RSS): 5v `9,920 → 11,064 B` (`+1,144 B`); 16v `15,208 → 56,448 B` (`+41,240 B`); 32v `21,216 → 33,880 B` (`+12,664 B`).
- Shallow retained cache objects (cache dict/value/order/signature tuples only; excludes existing input models and referenced keys/parent tuples): 5v `2,144 B`; 16v `7,032 B`; 32v `16,912 B`.

The `tracemalloc` peak is noisy and not an RSS measurement. The retained-object sizes show the actual call-local cache object footprint separately; neither measure is a device/RSS profile.

## Challenge and disposition

M06 review #7739979470 found that `discriminate` reads `next(iter(models.values())).keys()` before checking that every model value is a dictionary. The malformed input above therefore raises `AttributeError`. R09 deliberately preserves this behavior and does not add the guard because the correction belongs to R08. M02 review has not been observed at the latest issue check.

The performance gain is strong in these synthetic profiles, but the 16/32-variable cases exceed the R08 witness's tested 2–5 variable domain (although they remain within the function's declared bounds). The 5v/8m/8e profile matches the R08 witness maximum; its absolute saving is about `1.33 ms` per call. Actual invocation frequency, mission-level contribution, full package/import behavior and runtime resource use remain `UNKNOWN`.

Decision: keep this as a development-only candidate. `PARK_ADOPTION_PENDING_R08_INPUT_SHAPE_GUARD_AND_M02_REVIEW`. Do not infer a real mission gain or authorize execution. After the input-shape correction and M02 review, the consuming owner can decide whether to integrate; R09 can measure the composed path only after a real admitted consumer and mission profile exist.

## Reproduction files

The four files are stored individually beside this receipt so each can be inspected and fetched independently:
- `candidate.py` — call-local graph-order reuse candidate.
- `bench.py` — exact-fragment pinning, equivalence/oracle/refusal checks, AB/BA benchmark and allocation measurements.
- `RESULTS.json` — structured results.
- `terminal.log` — executed command output and retained startup warning.

Local file hashes:
- `candidate.py` SHA-256 `6eba78c2c2cc8aa8ac39396f9b13885c7c5cf5339231dfaa4cb3092fefb18393`.
- `bench.py` SHA-256 `4a2d8d47ed21cc51a25db5a769f4e40f605e7dd0336204971d3c0d9a1701542e`.
- `RESULTS.json` SHA-256 `acc7dca7972adb6b42f86b0188e6e06e18c83a52e0185a762bedaaa212932c12`.
- `terminal.log` SHA-256 `1963faadbc51c7f59167edd4a488b154b8e419bb90672c29b408998c0b7a8073`.

The isolated Python startup emitted an unrelated `artifact_tool` spreadsheet warmup warning to stderr; the benchmark process still exited `0`, produced the results JSON and passed all assertions. The warning is retained in `terminal.log`, not silently discarded.


## Final reconciliation after publication

- Latest `main` rechecked: `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- Compared with the support base `7d86fa7dc1986e12499b663cddb76a9461ca79d7`, the four intervening main commits modify only `ETAT.md` (+2/−1); no source-code rebase is required.
- Latest issue #21 comment observed: `#7740598450` (15:43:10Z). No M02 review of this `science.discriminate` candidate was observed; M06's exact review #7739979470 remains the current consumer finding.
- R08's later S09/S08 claims #7740415383 and #7740582160 are separate topics; neither branch nor claim was modified or replayed by this R09 lot.


## Addendum — non-empty partitions, Pareto frontier and discriminating-path timing

Date: 15 December 2026, 22:30–22:35Z. This addendum extends the same R09 evidence-only lot; it does not replace the original timing results.

### Coverage gap found in the original benchmark

The original `bench.py` generator sets `V0` to `False` in every model, uses observation `V0=False` (or `V0=True`, which leaves no compatible models), and every experiment intervenes on `V0` while reading `V0`. Thus no experiment can split compatible models into both Boolean groups. A direct instrumentation probe of that legacy shape recorded zero calls to `frontier`. The previous 500/160 correctness campaigns and timing profiles therefore exercised graph-order reuse and prediction, but did not exercise non-empty partitions or the Pareto-selection path. This narrows the interpretation of those results; it does not invalidate their measured graph-order savings.

### Targeted correction and verification

Exact source pins were rechecked by SHA-256 before compilation:
- helpers: `4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc`
- science fragment: `dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a`
- candidate module: `6eba78c2c2cc8aa8ac39396f9b13885c7c5cf5339231dfaa4cb3092fefb18393`

Python 3.13.5, `python3 -I -B partition_challenge.py`, process exit 0:
- 64 seeded nontrivial model sets compared candidate and baseline with an independent finite-assignment oracle: PASS.
- A deterministic six-model fixture produced five non-empty partitions, including 3/3, 2/4 and 1/5 splits.
- Pareto frontier exactly `E_B, E_C, E_D`; two dominated alternatives and one over-budget design were excluded.
- Candidate reached the frontier exactly once; baseline/candidate/oracle outputs matched; inputs remained unchanged.
- Budget boundary, table mutation re-read and cycle-after-cache refusal: PASS.
- Execution authority remained `false`.

New files and Git blobs:
- `partition_challenge.py` — `65122ec2bba703fe3ed4228660fc21756270a3a8`; local SHA-256 `c5f2901cf1865d91df72f31d95ce406cdbd97a8c583f5cf02d395ee42b7d8353`.
- `partition_challenge_results.json` — `c34352769a79f275ddf581818a292526f99be158`; local SHA-256 `40791323b59047f50d3837d753f983cbd794b5483166a2d4ded6c4f99ef766a8`.
- `partition_challenge_terminal.log` — `bca0516d4f26f01c12a18b6a93aab1acdaaf88cb`; local SHA-256 `9b44f3c1d72beeb8e6c3359daeadfe80f96790429d81c9dff9600ca974d5286c`.

### Timing on the newly covered path

A separate `partition_timing.py` reran the functional reproducer and then performed 120 AB/BA paired comparisons on the same six-model, three-variable, six-experiment fixture with five non-empty partitions and three Pareto designs:
- baseline median `0.598979 ms`, candidate median `0.194843 ms`;
- median reduction `67.47%`, median paired reduction `66.13%`;
- candidate won `118/120` pairs;
- p95 baseline `1.251339 ms`, candidate `0.392009 ms`;
- absolute median saving `0.404137 ms/call`.

This is a small synthetic microbenchmark, not a full Astra package or mission profile. The absolute saving is sub-millisecond and must not be extrapolated to mission time. No RSS or tracemalloc claim is added.

New files and Git blobs:
- `partition_timing.py` — `f09bd94f514360364aa49d009ace6da40cb6cfcd`; local SHA-256 `f6311accd36006b2e74d6a30a08bad574032bd06204708999a25bca0283b5792`.
- `partition_timing_results.json` — `e5412ecb6706464039447b0d3a484a74772a12d6`; local SHA-256 `8c098f68ef19caed654acb47d6ed5099f062db2ae36ca2b445d203b5686dfb00`.
- `partition_timing_terminal.log` — `b004400fa8b96b06352c53b460287fe08e39b2da`; local SHA-256 `2879b71cd7ffcce18c31f3d245a37765704cd8a7ff220fe74600555c4251f024`.

Both terminal logs retain the unrelated spreadsheet-runtime startup warning on stderr; both processes exited 0. No warning was suppressed.

### Final canon reconciliation for this addendum

- Latest `main` observed: `df6132a060927f90ddb09d0194394b3350e3bd0a` (22:30:32Z).
- Since the R09 support base `7d86fa7dc1986e12499b663cddb76a9461ca79d7`, seven main commits change only `ETAT.md` (+13/−1); role R09 remains blob `bb8e81d935304495ef76dc14297d2fe34375e3c7`, unchanged.
- Latest `ETAT.md` blob: `2c22297ac1246e57aaf4b262d06343edc3556379`.
- R08 source support HEAD remains `594c56e35734355a73ad24485d5651797edbb037`; M06 consumer review #7739979470 remains the current consumer finding.
- No M02 review of this exact `science.discriminate` candidate was observed after R09 terminal #7740626145. The latest issue #21 comment observed is #7751916636 (M02 PR96, unrelated to this candidate).
- Support branch remains evidence-only. It has no product-source, PR, `main`, `ETAT.md`, model, runtime, Oracle, Quant, project-data, permission or activation changes.

### Disposition

The partition/Pareto coverage gap is closed for the pinned fragments and synthetic finite domain. The added discriminating-path microbenchmark is positive but saves only about `0.404 ms` per small synthetic call. Original graph-order benchmark results remain unchanged.

`CANDIDATE_DEV_ONLY` / `PARK_ADOPTION_PENDING_R08_INPUT_SHAPE_GUARD_AND_M02_REVIEW` remains in force. No mission-level gain is established; no full package, real model, admitted consumer or production mission was executed.
