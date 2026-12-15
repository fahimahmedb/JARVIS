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


## Addendum — R08 guard × R09 cache candidate composition (scratch only)

Date: 15 December 2026, 22:33Z. This is a separate R09 compatibility check using the exact one-line guard from the R08 candidate; it does not edit or promote either candidate.

R08's candidate patch blob `220604f277f6cac1cae688257813daa7ed70a891` inserts:
`require(all(type(m) is dict for m in models.values()))`
immediately before `next(iter(models.values())).keys()`. R08 branch `support/r08-science-discriminate-input-shape-20261215` HEAD `b601c732b0080029c453c6e2503e1d2949823c57`, receipt blob `2169a5253fc9177dce7d49bf3fdecc64fcdda931`; its own disposition remains `PARK_ADOPTION_PENDING_M02_REVIEW_AND_SOURCE_INTEGRATION`.

R09 composed that same guard line into scratch copies of the pinned baseline and the call-local cache candidate. No R08 or Astra source branch was changed.

### Executed verification

CPython 3.13.5, `python3 -I -B r08_r09_composition.py`, process exit 0:
- Existing discriminating fixture remains equal to the independent finite-assignment oracle.
- 64 additional seeded valid model sets: guarded baseline and guarded candidate both match the oracle.
- Four malformed model-value cases (`None` first, `None` after valid, list, `dict` subclass): both guarded implementations refuse with the same `ValueError: unrepresentable`; no pre-validation `AttributeError`.
- Candidate and baseline refusal parity: PASS; execution authority remains false.
- 120 AB/BA timing pairs on the six-model, three-variable, six-experiment fixture: 118 candidate wins; baseline median `0.575405 ms`, candidate `0.194307 ms`, median reduction `66.23%` / `0.381098 ms` per synthetic call; p95 `0.958225 ms` → `0.385018 ms`.

This is scratch composition on finite synthetic inputs, not an actual applied R08 patch in Astra, not a full package/import-graph run, and not a production mission. It supports compatibility of the one-line guard with the R09 candidate but does not replace M02 review or source-owner integration.

New artifacts:
- `r08_r09_composition.py` — blob `ac1cef9f83ba38589ca6f00015848163008d36e2`; local SHA-256 `b20159c62b5682f6e0cc662805fa7fa0898a185fe64c824f1a615ba35c926821`.
- `r08_r09_composition_results.json` — blob `647c4b4ea21f0cb688adee8ff2743132ac9da2a1`; local SHA-256 `f41ecc0ebf11205c038556fb5b4234e8690abb1936acb56e57c6bb70e289881b`.
- `r08_r09_composition_terminal.log` — blob `1a2848759ff9881f9e8c722ba83620f678c89e35`; local SHA-256 `baa5920cf19047e7b46c04e2fcafd9f7b58fe307a50059f4112cdf8eb2c24a89`.

The terminal retains the unrelated spreadsheet-runtime startup warning on stderr; process exit was 0. No warning was suppressed.

### Canon refresh after composition

- Latest `main` observed: `6ed8a129be363b1781d72aa482607c0b72e1b470` (22:33:22Z).
- Since R09 support base `7d86fa7dc1986e12499b663cddb76a9461ca79d7`, ten main commits change only `ETAT.md` (+15/−2); current ETAT blob `5e818390921e799c7e3e0237ccae747d67ab1f5b`.
- R09 role remains blob `bb8e81d935304495ef76dc14297d2fe34375e3c7`.
- No M02 review of R08's exact guard or R09's cost candidate was observed in the issue comments through #7752027191. M02's latest checkpoint #7752009603 says its three DEV PRs remain DRAFT/unreviewed; none is the R08/R09 review requested here.

Disposition remains `CANDIDATE_DEV_ONLY` / `PARK_ADOPTION_PENDING_R08_INPUT_SHAPE_GUARD_AND_M02_REVIEW`. The scratch composition confirms compatibility only; no source integration, product change, activation, real consumer or mission-level saving is claimed.


## Addendum — maximum-contract discriminating path, non-empty partitions and memory trade-off

Date: 15 December 2026, 22:52Z. This is a bounded synthetic stress case for the already-pinned `science.discriminate` cache candidate. It is not the cross-milestone end-to-end benchmark parked in current `ETAT.md`.

### Scope and fixture

The fixture reaches all three declared maxima in the pinned contract: 32 variables, 24 models and 32 experiments. Each of the 24 models contains a 29-node deterministic chain plus a diagnostic output node. Model dictionaries are deliberately inserted in reverse variable order, while parent tuples define the DAG. All models satisfy the same 31 observed values, then the experiments create non-empty 12/12, 8/16 and 4/20 partitions. There are 32 affordable experiments: three non-dominated alternatives and 29 dominated alternatives.

The oracle is an independent ordered equation evaluator for this explicit chain-shaped DAG. It does not call `graphlib`, `impact`, baseline `predict` or the R09 candidate. It is independent but fixture-specialized; it is not a general structural-model solver.

The exact R08 guard line from patch blob `220604f277f6cac1cae688257813daa7ed70a891` was composed into scratch copies of baseline and candidate. Neither source branch nor Astra product code was modified.

### Executed verification

CPython 3.13.5, Linux x86_64, command `python3 -I -B benchmark.py`, process exit 0:
- Baseline and R09 candidate both exactly match the independent oracle; all 32 partitions are non-empty.
- Pareto frontier exactly `BALANCED_12_12`, `MID_8_16`, `NARROW_4_20`; all 29 dominated alternatives are excluded.
- Inputs remain unchanged; cached graph-cycle mutation is refused; malformed table mutation is refused; a subsequent valid table mutation is re-read.
- `execution_authorized=false`.
- Topological-sort calls: baseline 1,584; candidate 48; reduction 96.97%.
- 60 AB/BA pairs: candidate wins 60/60. Median baseline `171.807364 ms`, candidate `19.685272 ms`; reduction `88.54%` / `152.122092 ms` per synthetic call. p95 baseline `193.365848 ms`, candidate `22.305559 ms`.
- Median `tracemalloc` peak: baseline `41,352 bytes`, candidate `45,752 bytes`; candidate adds `4,400 bytes` / `10.6%`. This is Python allocation peak only, not process RSS or device memory.

### Reproducible artifacts and exact identities

All three uploaded artifacts were re-read from the R09 support branch. Their Git blob IDs match the local `git hash-object` values of the executed files:
- `max_bound_benchmark.py` — blob `5d821f9421cb4ab0b0a8af3daa2cf000b5c22f28`; local SHA-256 `6b1d984e75abe2c12dab1449722d3d08b2853b9029d54c05d528fd1b8afcd0df`.
- `max_bound_results.json` — blob `2e82f21d4e8381c4cddd88b8fa189584e86fe504`; local SHA-256 `583054afe1abd04071f8175c694f37290d16e778377845923170307d37e9e345`.
- `max_bound_terminal.log` — blob `a1ebc1badd04fb93579af48574841d2564612d2c`; local SHA-256 `03781ba47a5cde14eeaddbb915e423285e76195987362f3e1dd7c26c7ad19d5c`.

The benchmark verifies source SHA-256 before compiling:
- helpers `4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc`;
- science `dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a`;
- candidate module `6eba78c2c2cc8aa8ac39396f9b13885c7c5cf5339231dfaa4cb3092fefb18393`.

Candidate Git blob remains `e4237168df04ba2b1cb8e06648bdf826b386b6a6`; Astra III snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4`; source `science.py` blob `71a281f1179d338ce9fe873266b0b865b94824fa`; `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.

### R08 consumer review and current dependency state

M06 review #7752278228 remains `PASS_SCOPE_M06_CONSUMER_CONTRACT_REVIEW` / `NO_CHANGE_REQUIRED_FOR_WELL_FORMED_DOMAIN`. Its earlier committed-test provenance UNKNOWN is now closed by R08 provenance addendum #7752446006: branch HEAD `876b2775618ddc5e0adcb5092f1e960509d8e025`; runner `python3 -I -B -S provenance_runner.py`; exact versioned test blob `998177bdea81b9394afc038e593149516a89c6bc`; 5/5 PASS, exit 0. This closes only the test-file execution provenance gap.

No M02 review of the R08 `science.discriminate` input-shape contract was observed through issue comment #7752446006, and no owner integration of the guard or R09 cache candidate was observed. R08 adoption and R09 candidate adoption therefore remain `PARK_ADOPTION_PENDING_M02_REVIEW_AND_SOURCE_INTEGRATION`.

### Canon and interpretation

- Latest `main` observed: `0082957fe25ef4333bd37e2d9e63593d03906f9d` (22:51:31Z).
- Latest `ETAT.md` blob: `040584699f725d2496a4e972a1b5d1ee5d9f65f0`; R09 role blob: `bb8e81d935304495ef76dc14297d2fe34375e3c7`.
- Current ETAT §R09 continues to park the cross-milestone end-to-end benchmark until exact sources are integrated/reviewed in main and consumed by an admissible mission path. This synthetic maximum-contract stress case does not satisfy or supersede that condition.
- R09 support branch before this receipt update: `4a644885c641486f9036fe623fa0d91e3b8ea2eb`. The branch remains evidence-only; no product code, main, ETAT, PR, model, runtime, Oracle, Quant, project data, permissions, activation or spend changed.

### Disposition

`PASS_SCOPE_MAX_CONTRACT_NONEMPTY_PARTITION_PARETO` closes the synthetic max-dimension partition/Pareto coverage gap for the pinned fragments. The observed performance gain is substantial on this deliberately max-sized synthetic fixture, with a measured 10.6% Python allocation-peak increase. It is not a mission-level gain or an adoption authorization.

`CANDIDATE_DEV_ONLY` / `PARK_ADOPTION_PENDING_M02_REVIEW_AND_SOURCE_INTEGRATION` remains in force. Cross-milestone `PARK_END_TO_END_BENCHMARK` / `PARK_PERFORMANCE_MEASUREMENT` remains unchanged.


## Scope reconciliation — ETAT §R09 gate takes precedence over this diagnostic

Rechecked after the max-bound synthetic run. Latest main is `dde29812cba0ab70cc2ab4bf207172345011475c` (22:51:43Z); current ETAT blob is `a59f88fb2d9f17995c8ce661dfb5cc48eefb6a01`; R09 role blob remains `bb8e81d935304495ef76dc14297d2fe34375e3c7`.

ETAT §R09 explicitly states `PARK_END_TO_END_BENCHMARK` / `PARK_PERFORMANCE_MEASUREMENT`, says there is no further R09 benchmark/test/patch/instrument, and permits resumption only after exact sources are integrated/reviewed in main and actually consumed by an admissible mission path. This is stricter than the narrow synthetic diagnostic interpretation used when the max-bound run was started.

**Correction of status:** the max-bound benchmark above is retained for transparency as `OUT_OF_ETAT_SCOPE_DIAGNOSTIC_ONLY`. It must not be treated as an authorized new R09 work lot, an end-to-end performance result, an adoption qualification, or a reason to alter ETAT. It does not satisfy the cross-milestone gate. No further R09 benchmark, test, patch or instrument will be started before the ETAT prerequisites are met.

M06's earlier UNKNOWN on the versioned R08 test file is closed by R08 provenance addendum #7752446006: exact versioned test blob `998177bdea81b9394afc038e593149516a89c6bc`, direct import/execution by `provenance_runner.py`, 5/5 PASS, exit 0. This closes provenance only. M02 review of the R08 consumer contract and source-owner integration remain PARK; no such review was found through issue comment #7752446006.

No main or ETAT edit was made by R09. The only persisted changes are evidence files on the R09 support branch. The candidate remains DEV-only and PARK; the cross-milestone benchmark remains PARK.


## Final canon and external-cost crosswalk refresh

Latest main rechecked after the scope correction: `6401e2fc21c891c00f7c2be44063d488699550e6` (22:52:55Z); current ETAT blob `1dd81d4dff3952d38a9703de52d40e9da0652d38`; R09 role remains `bb8e81d935304495ef76dc14297d2fe34375e3c7`. ETAT §R09 is unchanged in substance: `PARK_END_TO_END_BENCHMARK` / `PARK_PERFORMANCE_MEASUREMENT`, no further R09 benchmark/test/patch/instrument until exact source integration/review in main and actual consumption by an admissible mission path. The out-of-scope diagnostic status above therefore remains mandatory.

Read-only reuse of M06 AFTER cost/custody crosswalk #7752533421, branch `m06/after-cost-custody-crosswalk-20261215` HEAD `46f37d9760965b02abae67a0f3641f298bc2ad29`, receipt blob `410b5f391eb99319c8c227518e034bab21cb0510`:
- Published Table G.1 arithmetic: five of six task/model pairs reduce total tokens; Hermes PPTX formatting is the counterexample (+42.0% total tokens and +45.6% cost).
- The external paper's cost outcomes are not JARVIS measurements and confer no JARVIS gain or admission.
- For any future admissible R09 cost comparison, retain per-task/per-family token and monetary cost outcomes, including adverse cases, and include human supervision, validation, coordination and correction time. Do not infer a blanket token/cost saving from pooled means.
- The public AFTER repository exposes oracle-side test/generator/solution files to repository readers; the intended runner boundary is not repository secrecy. This does not establish or change JARVIS holdout custody.

This read-only crosswalk changes no current permission or gate. M06 review #7752278228 plus R08 provenance addendum #7752446006 closes the versioned-test execution provenance question (5/5 PASS), but M02 consumer-contract review and source-owner integration remain absent. Latest issue comment observed: #7752533421. No ETAT or product-source edit was made by R09.
