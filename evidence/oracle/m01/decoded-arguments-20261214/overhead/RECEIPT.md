# M01 — bounded local overhead of decoded-argument validation

PASS_SCOPE_M01_DECODED_ARGUMENTS_LOCAL_OVERHEAD_ONLY / NO_CHANGE_REQUIRED, 2026-12-14. Distinct from PR55 correctness tests. The extra serialization may allocate another decoded JSON representation; compare exact versions on valid bodies, including near existing 4 MiB limit, before promotion. No new gate or threshold.

Full baseline c2e571ccd6be8ce4da541a648ae98ae5d6c9b637, full candidate 9347eb8914fa4506017dc4bd4b7867c4e5fda5d3, each rehashed in every child. Python3.13.5 Linux isolated local scratch, 12 fresh subprocesses (3 per version/case, alternating AB/BA/AB, not statistical independence), all exit0, stderr empty. Synthetic count 64000/64110, not actual tokenizer. Nominal canonical sizes 130178/130405 B; near-cap 130178/3930398 B with array of 1,900,001 zeros. Both under 4194304 B. All outputs SHA256 and both body pins identical across versions and repetitions within each case; qualified=false preserved. Near-cap is a stress case for parser, not a feasible 64K native request.

| Case | Baseline wall min/median/max ms | Candidate wall min/median/max ms | Baseline peak median KiB | Candidate peak median KiB |
|---|---:|---:|---:|---:|
| Nominal | 9.680/10.154/16.716 | 11.717/12.455/25.093 | 98460 | 98192 |
| Near-cap | 440.006/550.034/550.050 | 509.510/538.186/552.046 | 135680 | 139076 |

Near-cap peak median difference +3396 KiB (3.31640625 MiB); CPU medians 549.194/537.440 ms; ranges overlap. Peak ru_maxrss includes process setup and potential inherited high water, not allocation delta nor cgroup/ARM memory. CPU/wall include substitute callback and canonical hashing, host scheduling uncontrolled. No causal speedup, no statistically supported absence of overhead, no capacity guarantee or changed reserve. Observed stress peak max 139088 KiB candidate. These two scenarios do not establish worst case for all JSON. No further code change justified by this measured contrast; retain existing cap and native admission requirements.

Reproduction: stage complete pinned modules as baseline.py and candidate.py in isolated scratch with script, then python -I -B benchmark_decoded_arguments.py. Script blob 6b0a561ea6f1a6306010ed145eeb6b07591c4939. Exact stdout/stderr combined log blob 36107c33b2ab83f2b914d2534921eb4dd3be9251, gzip/base64 file 5e2855f8bd4dd4d8b5344029c40c6cba77735f16; local roundtrip checked. Evidence-only branch descendant of reviewed candidate to avoid moving PR55 HEAD; not additional product change. No Oracle/Mac access, model, cost, rights, activation or ETAT mutation.
