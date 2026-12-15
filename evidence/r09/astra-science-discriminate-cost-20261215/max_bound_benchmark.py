#!/usr/bin/env python3
"""Max-contract discriminating benchmark for pinned Astra III R09 candidate."""
from graphlib import TopologicalSorter
from itertools import product
from random import Random
from statistics import median
from time import perf_counter_ns
from hashlib import sha256
from pathlib import Path
from copy import deepcopy
import gc
import json
import platform
import sys
import tracemalloc

HELPERS = '''def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def natural(x):
    return type(x) is int and 0 <= x <= 10**9


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


def impact(graph, changed):
    """Transitive invalidation, including versioned objective/fact nodes."""
    require(
        type(graph) is dict
        and 0 < len(graph) <= 512
        and all(
            label(k)
            and type(v) is tuple
            and len(v) <= len(graph)
            and all(label(p) and p in graph for p in v)
            and len(set(v)) == len(v)
            for k, v in graph.items()
        )
    )
    require(type(changed) in (tuple, set, frozenset) and set(changed) <= graph.keys())
    affected = set(changed)
    for k in TopologicalSorter(graph).static_order():
        if affected.intersection(graph[k]):
            affected.add(k)
    return dict(recheck=sorted(affected), preserve=sorted(graph.keys() - affected))


def frontier(options):
    """All coordinates oriented higher-is-better by the caller. No implicit weights."""
    require(type(options) is dict and 1 <= len(options) <= 256)
    n = len(next(iter(options.values())))
    require(
        1 <= n <= 32
        and all(
            label(k) and type(v) is tuple and len(v) == n and all(type(x) is int for x in v)
            for k, v in options.items()
        )
    )
    return sorted(
        k
        for k, v in options.items()
        if not any(w != v and all(x >= y for x, y in zip(w, v)) for w in options.values())
    )
'''

SCIENCE = '''def predict(equations, intervention):
    """Deterministic binary structural model, supplied exogenous state.
    equation = (ordered parents, table indexed by binary parent values).
    An intervention replaces an equation. This function never performs it."""
    require(
        type(equations) is dict
        and 1 <= len(equations) <= 32
        and type(intervention) is dict
        and intervention.keys() <= equations.keys()
        and all(type(v) is bool for v in intervention.values())
    )
    graph = {k: p for k, (p, t) in equations.items()}
    impact(graph, ())
    values = {}
    for key in TopologicalSorter(graph).static_order():
        parents, table = equations[key]
        require(
            len(parents) <= 6
            and type(table) is tuple
            and len(table) == 2 ** len(parents)
            and all(type(v) is bool for v in table)
        )
        index = 0
        for p in parents:
            index = 2 * index + values[p]
        values[key] = intervention.get(key, table[index])
    return values


def discriminate(models, observed, experiments, budget):
    """Minimax surviving hypotheses for an admitted single diagnostic design.
    Cost is an independent Pareto dimension, not subtracted from information."""
    require(
        type(models) is dict
        and 1 <= len(models) <= 24
        and all(map(label, models))
        and type(observed) is dict
        and observed
        and all(type(v) is bool for v in observed.values())
        and type(experiments) is dict
        and len(experiments) <= 32
        and natural(budget)
    )
    variables = next(iter(models.values())).keys()
    require(observed.keys() <= variables and all(m.keys() == variables for m in models.values()))
    remaining = {}
    for k, m in models.items():
        prediction = predict(m, {})
        if all(prediction[key] == v for key, v in observed.items()):
            remaining[k] = m
    choices, partitions = {}, {}
    for name, (intervention, read, cost) in experiments.items():
        require(label(name) and read in variables and natural(cost))
        if cost > budget:
            continue
        groups = {False: [], True: []}
        for k, m in remaining.items():
            groups[predict(m, intervention)[read]].append(k)
        if all(groups.values()):
            choices[name] = (-max(map(len, groups.values())), -cost)
            partitions[name] = groups
    return dict(
        compatible=sorted(remaining),
        partitions=partitions,
        designs=frontier(choices) if choices else [],
        status="MODEL_MISS" if not remaining else "CONDITIONAL_ONLY",
        execution_authorized=False,
    )
'''

CANDIDATE = Path(__file__).with_name("candidate.py").read_text(encoding="utf-8")

EXPECTED = {
    "helpers": "4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc",
    "science": "dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a",
    "candidate": "6eba78c2c2cc8aa8ac39396f9b13885c7c5cf5339231dfaa4cb3092fefb18393",
}
actual = {"helpers": sha256(HELPERS.encode()).hexdigest(), "science": sha256(SCIENCE.encode()).hexdigest(), "candidate": sha256(CANDIDATE.encode()).hexdigest()}
assert actual == EXPECTED, (actual, EXPECTED)

# Apply the exact R08 input-shape guard to both sides, in scratch only.
GUARD = "require(all(type(m) is dict for m in models.values()))"
SCIENCE_GUARDED = SCIENCE.replace(
    "    variables = next(iter(models.values())).keys()",
    "    " + GUARD + "\n    variables = next(iter(models.values())).keys()"
)
CANDIDATE_GUARDED = CANDIDATE.replace(
    "        variables = next(iter(models.values())).keys()",
    "        " + GUARD + "\n        variables = next(iter(models.values())).keys()"
)
assert SCIENCE_GUARDED != SCIENCE and CANDIDATE_GUARDED != CANDIDATE

class CountingTopologicalSorter(TopologicalSorter):
    calls = 0
    def static_order(self):
        type(self).calls += 1
        return super().static_order()

ns = {"TopologicalSorter": CountingTopologicalSorter}
exec(compile(HELPERS + "\n" + SCIENCE_GUARDED, "pinned_science_with_r08_guard", "exec"), ns)
baseline = ns["discriminate"]
candidate_ns = {}
exec(compile(CANDIDATE_GUARDED, "pinned_candidate_with_r08_guard", "exec"), candidate_ns)
candidate, _ = candidate_ns["build_candidate"](ns)

# 32 variables, 24 models, 32 experiments. Only V31 depends on V0/V1;
# all models agree on observed V0=V1=False, then split at 12/12, 8/16, 4/20.
variables = [f"V{i}" for i in range(32)]
models = {}
for i in range(24):
    a = i < 12
    b = i < 8
    c = i < 4
    equations = {"V0": ((), (False,)), "V1": ((), (False,)), "V2": ((), (False,))}
    for node in range(3, 31):
        equations[f"V{node}"] = ((f"V{node-1}",), (False, True))
    # V31 reads V0, V1 and the terminal chain node V30. The nonzero
    # intervention outcomes are at table indices 2, 4 and 6 respectively.
    equations["V31"] = (("V0", "V1", "V30"), (False, False, b, False, a, False, c, False))
    # Reverse insertion order deliberately: the oracle uses the known DAG order,
    # while both implementations must recover a valid order from the graph.
    model = {name: equations[name] for name in reversed(variables)}
    models[f"M{i:02d}"] = model
observed = {name: False for name in variables[:31]}

experiments = {
    "BALANCED_12_12": ({"V0": True, "V1": False}, "V31", 6),
    "MID_8_16": ({"V0": False, "V1": True}, "V31", 2),
    "NARROW_4_20": ({"V0": True, "V1": True}, "V31", 0),
}
patterns = [
    ("BALANCED_12_12", {"V0": True, "V1": False}),
    ("MID_8_16", {"V0": False, "V1": True}),
    ("NARROW_4_20", {"V0": True, "V1": True}),
]
for j in range(29):
    name, intervention = patterns[j % 3]
    experiments[f"DOMINATED_{j:02d}"] = (intervention, "V31", 7 + j)
budget = 35
assert len(models) == 24 and len(variables) == 32 and len(experiments) == 32

# Independent closed-form oracle for this explicitly constrained fixture.
def oracle_predict(model, intervention):
    # Independent ordered equation evaluation for this known chain-shaped DAG;
    # deliberately does not call graphlib, impact(), predict(), or the candidate.
    values = {}
    for name in variables[:31]:
        parents, table = model[name]
        index = 0
        for parent in parents:
            index = 2 * index + int(values[parent])
        values[name] = intervention.get(name, table[index])
    parents, table = model["V31"]
    assert parents == ("V0", "V1", "V30")
    index = 0
    for parent in parents:
        index = 2 * index + int(values[parent])
    values["V31"] = intervention.get("V31", table[index])
    return values

def oracle_discriminate(models, observed, experiments, budget):
    compatible = {}
    for name, model in models.items():
        prediction = oracle_predict(model, {})
        if all(prediction[k] is v for k, v in observed.items()):
            compatible[name] = model
    partitions, scores = {}, {}
    for name, (intervention, read, cost) in experiments.items():
        if cost > budget:
            continue
        groups = {False: [], True: []}
        for model_name, model in compatible.items():
            groups[oracle_predict(model, intervention)[read]].append(model_name)
        if groups[False] and groups[True]:
            partitions[name] = groups
            scores[name] = (-max(len(groups[False]), len(groups[True])), -cost)
    designs = sorted(
        name for name, score in scores.items()
        if not any(other != score and all(x >= y for x, y in zip(other, score)) for other in scores.values())
    )
    return {
        "compatible": sorted(compatible),
        "partitions": partitions,
        "designs": designs,
        "status": "MODEL_MISS" if not compatible else "CONDITIONAL_ONLY",
        "execution_authorized": False,
    }

expected = oracle_discriminate(models, observed, experiments, budget)
assert expected["compatible"] == sorted(models)
assert len(expected["partitions"]) == 32
assert expected["partitions"]["BALANCED_12_12"] == {False: [f"M{i:02d}" for i in range(12,24)], True: [f"M{i:02d}" for i in range(12)]}
assert expected["partitions"]["MID_8_16"] == {False: [f"M{i:02d}" for i in range(8,24)], True: [f"M{i:02d}" for i in range(8)]}
assert expected["partitions"]["NARROW_4_20"] == {False: [f"M{i:02d}" for i in range(4,24)], True: [f"M{i:02d}" for i in range(4)]}
assert expected["designs"] == ["BALANCED_12_12", "MID_8_16", "NARROW_4_20"]

before = deepcopy((models, observed, experiments))
assert baseline(models, observed, experiments, budget) == expected
assert candidate(models, observed, experiments, budget) == expected
assert (models, observed, experiments) == before
assert expected["execution_authorized"] is False

# Count graph-sort invocations on the exact max-bound fixture.
CountingTopologicalSorter.calls = 0
assert baseline(models, observed, experiments, budget) == expected
baseline_sort_calls = CountingTopologicalSorter.calls
CountingTopologicalSorter.calls = 0
assert candidate(models, observed, experiments, budget) == expected
candidate_sort_calls = CountingTopologicalSorter.calls
assert baseline_sort_calls == 2 * 24 * (1 + 32)  # two sorts per prediction
assert candidate_sort_calls == 2 * 24                  # two sorts per model, cached per call

# Warm-up and paired AB/BA measurements. Check result equality each pair.
for _ in range(5):
    assert baseline(models, observed, experiments, budget) == expected
    assert candidate(models, observed, experiments, budget) == expected
baseline_ms, candidate_ms, paired = [], [], []
for i in range(60):
    if i % 2 == 0:
        t = perf_counter_ns(); rb = baseline(models, observed, experiments, budget); bt = (perf_counter_ns()-t)/1e6
        t = perf_counter_ns(); rc = candidate(models, observed, experiments, budget); ct = (perf_counter_ns()-t)/1e6
    else:
        t = perf_counter_ns(); rc = candidate(models, observed, experiments, budget); ct = (perf_counter_ns()-t)/1e6
        t = perf_counter_ns(); rb = baseline(models, observed, experiments, budget); bt = (perf_counter_ns()-t)/1e6
    assert rb == rc == expected
    baseline_ms.append(bt); candidate_ms.append(ct); paired.append((bt-ct)/bt*100)

p95 = lambda xs: sorted(xs)[int(.95*(len(xs)-1))]
bm, cm = median(baseline_ms), median(candidate_ms)

# tracemalloc peak, alternating order, five repeats per variant.
peaks = {"baseline": [], "candidate": []}
for repeat in range(3):
    order = (("baseline", baseline), ("candidate", candidate)) if repeat % 2 == 0 else (("candidate", candidate), ("baseline", baseline))
    for label, fn in order:
        gc.collect(); tracemalloc.start(); result = fn(models, observed, experiments, budget)
        _, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
        assert result == expected
        peaks[label].append(peak)
peak_b, peak_c = int(median(peaks["baseline"])), int(median(peaks["candidate"]))

# Warm-cache mutation refusal/revalidation on the same candidate helper.
cache = {}
model = {"A": ((), (False,)), "B": (("A",), (False, True))}
_, predict_cached = candidate_ns["build_candidate"](ns)
assert predict_cached(model, {}, cache) == ns["predict"](model, {})
model["B"] = (("B",), (False, True))
try:
    predict_cached(model, {}, cache)
except ValueError:
    cycle_refused = True
else:
    cycle_refused = False
assert cycle_refused
model["B"] = (("A",), (True,))
try:
    predict_cached(model, {}, cache)
except ValueError:
    bad_table_refused = True
else:
    bad_table_refused = False
assert bad_table_refused
model["B"] = (("A",), (True, False))
assert predict_cached(model, {}, cache) == ns["predict"](model, {})

results = {
    "result": "PASS_SCOPE_MAX_CONTRACT_NONEMPTY_PARTITION_PARETO",
    "runtime": sys.version.split()[0],
    "platform": platform.platform(),
    "source_sha256": actual,
    "r08_guard": GUARD,
    "fixture": {
        "variables": len(variables), "models": len(models), "experiments": len(experiments),
        "affordable_experiments": sum(cost <= budget for _, _, cost in experiments.values()),
        "compatible_models": len(expected["compatible"]),
        "nonempty_partitions": len(expected["partitions"]),
        "partition_sizes": {"BALANCED_12_12": [12,12], "MID_8_16": [8,16], "NARROW_4_20": [4,20]},
        "pareto_frontier": expected["designs"],
        "dominated_designs": 29,
        "budget": budget,
    },
    "correctness": {
        "baseline_equals_closed_form_oracle": True,
        "candidate_equals_closed_form_oracle": True,
        "inputs_immutable": True,
        "execution_authorized": False,
        "cycle_after_cache_refused": cycle_refused,
        "invalid_table_after_cache_refused": bad_table_refused,
        "valid_table_after_mutation_revalidated": True,
    },
    "topological_sort_calls": {
        "baseline": baseline_sort_calls,
        "candidate": candidate_sort_calls,
        "reduction_pct": round((1-candidate_sort_calls/baseline_sort_calls)*100, 2),
    },
    "timing": {
        "pairs": 60,
        "paired_wins": sum(c < b for b,c in zip(baseline_ms,candidate_ms)),
        "baseline_median_ms": round(bm,6),
        "candidate_median_ms": round(cm,6),
        "median_gain_pct": round((bm-cm)/bm*100,2),
        "median_paired_gain_pct": round(median(paired),2),
        "baseline_p95_ms": round(p95(baseline_ms),6),
        "candidate_p95_ms": round(p95(candidate_ms),6),
        "saved_ms_per_call": round(bm-cm,6),
    },
    "memory_tracemalloc": {
        "repeats_per_variant": 3,
        "baseline_peak_bytes_median": peak_b,
        "candidate_peak_bytes_median": peak_c,
        "delta_bytes": peak_c-peak_b,
        "delta_pct": round((peak_c/peak_b-1)*100,1),
        "scope": "Python allocation peak only; not RSS; median of three alternating measurements",
    },
    "limits": [
        "Pinned helper/science/candidate fragments only; no full Astra package/import graph.",
        "Synthetic deterministic binary models only; no real model, runtime, Oracle, project data, or production consumer.",
        "This fixture reaches the declared maximum 32 variables / 24 models / 32 experiments; it is not evidence that real missions use this shape.",
        "The closed-form oracle is independent of graphlib and the candidate but specialized to this fixture's explicit DAG shape.",
        "Tracemalloc peak is not process RSS or device memory.",
        "R08 guard is composed in scratch only; no source branch or product code modified.",
        "Execution remains unauthorized.",
    ],
}
print(json.dumps(results, sort_keys=True, indent=2))
