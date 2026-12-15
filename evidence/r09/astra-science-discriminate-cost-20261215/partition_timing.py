#!/usr/bin/env python3
"""AB/BA timing of the newly exercised discriminating/Pareto path."""
from pathlib import Path
import runpy
import time
import statistics
import json

ctx = runpy.run_path(str(Path(__file__).with_name("partition_challenge.py")))
baseline = ctx["baseline"]
candidate = ctx["candidate"]
models = ctx["models"]
observed = ctx["observed"]
experiments = ctx["experiments"]
oracle = ctx["oracle"]
budget = 4

for _ in range(5):
    assert baseline(models, observed, experiments, budget) == oracle
    assert candidate(models, observed, experiments, budget) == oracle

baseline_times, candidate_times, paired_gains = [], [], []
for index in range(120):
    if index % 2 == 0:
        start = time.perf_counter_ns()
        baseline_result = baseline(models, observed, experiments, budget)
        baseline_ms = (time.perf_counter_ns() - start) / 1e6
        start = time.perf_counter_ns()
        candidate_result = candidate(models, observed, experiments, budget)
        candidate_ms = (time.perf_counter_ns() - start) / 1e6
    else:
        start = time.perf_counter_ns()
        candidate_result = candidate(models, observed, experiments, budget)
        candidate_ms = (time.perf_counter_ns() - start) / 1e6
        start = time.perf_counter_ns()
        baseline_result = baseline(models, observed, experiments, budget)
        baseline_ms = (time.perf_counter_ns() - start) / 1e6
    assert baseline_result == candidate_result == oracle
    baseline_times.append(baseline_ms)
    candidate_times.append(candidate_ms)
    paired_gains.append((baseline_ms - candidate_ms) / baseline_ms * 100)

p95 = lambda values: sorted(values)[int(.95 * (len(values) - 1))]
baseline_median = statistics.median(baseline_times)
candidate_median = statistics.median(candidate_times)
print(json.dumps({
    "fixture": "6 models / 3 variables / 6 experiments / 5 nonempty partitions / 3 Pareto designs",
    "pairs": 120,
    "paired_wins": sum(c < b for b, c in zip(baseline_times, candidate_times)),
    "baseline_median_ms": round(baseline_median, 6),
    "candidate_median_ms": round(candidate_median, 6),
    "median_gain_pct": round((baseline_median - candidate_median) / baseline_median * 100, 2),
    "median_paired_gain_pct": round(statistics.median(paired_gains), 2),
    "baseline_p95_ms": round(p95(baseline_times), 6),
    "candidate_p95_ms": round(p95(candidate_times), 6),
    "saved_ms_per_call": round(baseline_median - candidate_median, 6),
    "result": "PASS",
}, sort_keys=True, indent=2))
