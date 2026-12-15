"""R09 performance characterization of pinned Astra science.discriminate fragments."""
from __future__ import annotations
from graphlib import TopologicalSorter
from itertools import product
from random import Random
from hashlib import sha256
from pathlib import Path
import gc
import json
import platform
import runpy
import statistics
import sys
import time
import tracemalloc

HELPERS = 'def require(condition, reason="unrepresentable"):\n    if not condition:\n        raise ValueError(reason)\n\n\ndef natural(x):\n    return type(x) is int and 0 <= x <= 10**9\n\n\ndef label(x):\n    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())\n\n\ndef impact(graph, changed):\n    """Transitive invalidation, including versioned objective/fact nodes."""\n    require(\n        type(graph) is dict\n        and 0 < len(graph) <= 512\n        and all(\n            label(k)\n            and type(v) is tuple\n            and len(v) <= len(graph)\n            and all(label(p) and p in graph for p in v)\n            and len(set(v)) == len(v)\n            for k, v in graph.items()\n        )\n    )\n    require(type(changed) in (tuple, set, frozenset) and set(changed) <= graph.keys())\n    affected = set(changed)\n    for k in TopologicalSorter(graph).static_order():\n        if affected.intersection(graph[k]):\n            affected.add(k)\n    return dict(recheck=sorted(affected), preserve=sorted(graph.keys() - affected))\n\n\ndef frontier(options):\n    """All coordinates oriented higher-is-better by the caller. No implicit weights."""\n    require(type(options) is dict and 1 <= len(options) <= 256)\n    n = len(next(iter(options.values())))\n    require(\n        1 <= n <= 32\n        and all(\n            label(k) and type(v) is tuple and len(v) == n and all(type(x) is int for x in v)\n            for k, v in options.items()\n        )\n    )\n    return sorted(\n        k\n        for k, v in options.items()\n        if not any(w != v and all(x >= y for x, y in zip(w, v)) for w in options.values())\n    )\n'
SCIENCE = 'def predict(equations, intervention):\n    """Deterministic binary structural model, supplied exogenous state.\n    equation = (ordered parents, table indexed by binary parent values).\n    An intervention replaces an equation. This function never performs it."""\n    require(\n        type(equations) is dict\n        and 1 <= len(equations) <= 32\n        and type(intervention) is dict\n        and intervention.keys() <= equations.keys()\n        and all(type(v) is bool for v in intervention.values())\n    )\n    graph = {k: p for k, (p, t) in equations.items()}\n    impact(graph, ())\n    values = {}\n    for key in TopologicalSorter(graph).static_order():\n        parents, table = equations[key]\n        require(\n            len(parents) <= 6\n            and type(table) is tuple\n            and len(table) == 2 ** len(parents)\n            and all(type(v) is bool for v in table)\n        )\n        index = 0\n        for p in parents:\n            index = 2 * index + values[p]\n        values[key] = intervention.get(key, table[index])\n    return values\n\n\ndef discriminate(models, observed, experiments, budget):\n    """Minimax surviving hypotheses for an admitted single diagnostic design.\n    Cost is an independent Pareto dimension, not subtracted from information."""\n    require(\n        type(models) is dict\n        and 1 <= len(models) <= 24\n        and all(map(label, models))\n        and type(observed) is dict\n        and observed\n        and all(type(v) is bool for v in observed.values())\n        and type(experiments) is dict\n        and len(experiments) <= 32\n        and natural(budget)\n    )\n    variables = next(iter(models.values())).keys()\n    require(observed.keys() <= variables and all(m.keys() == variables for m in models.values()))\n    remaining = {}\n    for k, m in models.items():\n        prediction = predict(m, {})\n        if all(prediction[key] == v for key, v in observed.items()):\n            remaining[k] = m\n    choices, partitions = {}, {}\n    for name, (intervention, read, cost) in experiments.items():\n        require(label(name) and read in variables and natural(cost))\n        if cost > budget:\n            continue\n        groups = {False: [], True: []}\n        for k, m in remaining.items():\n            groups[predict(m, intervention)[read]].append(k)\n        if all(groups.values()):\n            choices[name] = (-max(map(len, groups.values())), -cost)\n            partitions[name] = groups\n    return dict(\n        compatible=sorted(remaining),\n        partitions=partitions,\n        designs=frontier(choices) if choices else [],\n        status="MODEL_MISS" if not remaining else "CONDITIONAL_ONLY",\n        execution_authorized=False,\n    )\n'
EXPECTED_HELPERS_SHA256 = "4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc"
EXPECTED_SCIENCE_SHA256 = "dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a"
BASE_MAIN_HEAD = "7d86fa7dc1986e12499b663cddb76a9461ca79d7"
BASE_ETAT_BLOB = "06f095970f0e0e7cac9d866c618e2a36099c5ef7"
R08_SUPPORT_HEAD = "594c56e35734355a73ad24485d5651797edbb037"
R08_WITNESS_BLOB = "a7fe9e271085b75c147ec75eec52d0219ac1734a"
ASTRA_SNAPSHOT = "44661d5efa3892cd41492a4eeab87c9da9242ea4"
ASTRA_SCIENCE_BLOB = "71a281f1179d338ce9fe873266b0b865b94824fa"
ASTRA_STRATEGY_BLOB = "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e"
M06_REVIEW_COMMENT = 7739979470
M06_REVIEW_HEAD = "40a3c0e79cabf6739d335058c1b663e2e5fbb289"
M06_REVIEW_RECEIPT_BLOB = "dd5463688bf4975f87a49a66942ea548ea2d3c95"

def check(ok, label):
    if not ok:
        raise AssertionError(label)

check(sha256(HELPERS.encode()).hexdigest() == EXPECTED_HELPERS_SHA256, "HELPER_FRAGMENT_PIN")
check(sha256(SCIENCE.encode()).hexdigest() == EXPECTED_SCIENCE_SHA256, "SCIENCE_FRAGMENT_PIN")
ns = {"TopologicalSorter": TopologicalSorter}
exec(compile(HELPERS + "\n" + SCIENCE, "pinned_astra_fragments", "exec"), ns)
baseline = ns["discriminate"]
baseline_predict = ns["predict"]
candidate_builder = runpy.run_path(str(Path(__file__).with_name("candidate.py")))["build_candidate"]
candidate, candidate_predict = candidate_builder(ns)

def make_case(nvars, nmodels, nexperiments, seed):
    rng = Random(seed)
    names = tuple(f"V{i}" for i in range(nvars))
    models = {}
    for m in range(nmodels):
        model = {}
        for i, name in enumerate(names):
            if i == 0:
                parents, table = (), (False,)
            else:
                parent_count = rng.randint(0, min(6, i))
                parents = tuple(rng.sample(list(names[:i]), parent_count))
                table = tuple(bool(rng.getrandbits(1)) for _ in range(2 ** len(parents)))
            model[name] = (parents, table)
        models[f"M{m}"] = model
    observed = {"V0": False}
    experiments = {
        f"E{i}": ({"V0": bool(i % 2)}, "V0", i % 4)
        for i in range(nexperiments)
    }
    return models, observed, experiments, 3

def oracle_predict(equations, intervention):
    names = tuple(equations)
    solutions = []
    for bits in product((False, True), repeat=len(names)):
        assignment = dict(zip(names, bits))
        valid = True
        for key, (parents, table) in equations.items():
            if key in intervention:
                valid = valid and assignment[key] is intervention[key]
            else:
                index = 0
                for parent in parents:
                    index = 2 * index + int(assignment[parent])
                valid = valid and assignment[key] is table[index]
            if not valid:
                break
        if valid:
            solutions.append(assignment)
    check(len(solutions) == 1, "ORACLE_UNIQUE_ASSIGNMENT")
    return solutions[0]

def oracle_discriminate(models, observed, experiments, budget):
    baseline_predictions = {k: oracle_predict(m, {}) for k, m in models.items()}
    compatible = {
        k: m for k, m in models.items()
        if all(baseline_predictions[k][v] is value for v, value in observed.items())
    }
    partitions, scores = {}, {}
    for name, (intervention, read, cost) in experiments.items():
        if cost > budget:
            continue
        groups = {False: [], True: []}
        for k, model in compatible.items():
            groups[oracle_predict(model, intervention)[read]].append(k)
        if groups[False] and groups[True]:
            partitions[name] = groups
            scores[name] = (-max(len(groups[False]), len(groups[True])), -cost)
    designs = sorted(
        name for name, score in scores.items()
        if not any(other != score and all(x >= y for x, y in zip(other, score))
                   for other in scores.values())
    )
    return {
        "compatible": sorted(compatible),
        "partitions": partitions,
        "designs": designs,
        "status": "MODEL_MISS" if not compatible else "CONDITIONAL_ONLY",
        "execution_authorized": False,
    }

# 500 new deterministic baseline-equivalence scenarios; do not rerun R08's 2,500-case campaign.
rng = Random(20261216)
for case in range(500):
    args = make_case(rng.randint(2, 16), rng.randint(1, 12), rng.randint(0, 12), 20261216 + case)
    models, observed, experiments, budget = args
    if case % 7 == 0:
        observed = {"V0": True}
    if case % 11 == 0:
        experiments = {}
    args = (models, observed, experiments, budget)
    check(baseline(*args) == candidate(*args), f"BASELINE_EQUIVALENCE_{case}")

# 160 independent finite-assignment oracle cases on the R08-tested size envelope.
rng = Random(20261218)
for case in range(160):
    args = make_case(rng.randint(2, 5), rng.randint(1, 8), rng.randint(0, 8), 20261218 + case)
    models, observed, experiments, budget = args
    if case % 5 == 0:
        observed = {"V0": True}
    args = (models, observed, experiments, budget)
    check(candidate(*args) == oracle_discriminate(*args), f"INDEPENDENT_ORACLE_{case}")

bad_cases = [
    (None, {"V0":False}, {}, 1),
    ({}, {"V0":False}, {}, 1),
    ({"M": {"V0": ((), (False,))}}, {}, {}, 1),
    ({"M": {"V0": ((), (False,))}}, {"V0":1}, {}, 1),
    ({"M": {"V0": ((), (False,))}}, {"V0":False}, {"E": ({}, "missing", 0)}, 1),
    ({"M": {"V0": ((), (False,))}}, {"V0":False}, {"E": ({}, "V0", True)}, 1),
    ({"M": {"V0": (("V0",), (False,True))}}, {"V0":False}, {}, 1),
    ({"M": {"V0": ((), (False,False))}}, {"V0":False}, {}, 1),
]
for index, args in enumerate(bad_cases):
    outcomes = []
    for fn in (baseline, candidate):
        try:
            fn(*args)
            outcomes.append(("RETURN", None))
        except Exception as exc:
            outcomes.append((type(exc).__name__, str(exc)))
    check(outcomes[0] == outcomes[1], f"REFUSAL_PARITY_{index}")

# Preserve, do not conceal, the malformed-model gap independently found by M06.
shape_case = ({"M1": None}, {"V0": False}, {}, 1)
shape_outcomes = []
for fn in (baseline, candidate):
    try:
        fn(*shape_case)
        shape_outcomes.append(("RETURN", None))
    except Exception as exc:
        shape_outcomes.append((type(exc).__name__, str(exc)))
check(shape_outcomes[0] == shape_outcomes[1], "M06_SHAPE_BUG_PARITY")
check(shape_outcomes[0][0] == "AttributeError", "M06_SHAPE_BUG_STILL_VISIBLE")

# Warm-cache mutation challenge: graph change, cycle and table invalidation.
model = {"A": ((), (False,)), "B": (("A",), (False, True))}
cache = {}
check(candidate_predict(model, {}, cache) == baseline_predict(model, {}), "CACHE_WARM")
model["B"] = (("B",), (False, True))
for fn in (baseline_predict, lambda e, i: candidate_predict(e, i, cache)):
    try:
        fn(model, {})
        raise AssertionError("CYCLE_NOT_REFUSED_AFTER_CACHE")
    except ValueError:
        pass
model["B"] = (("A",), (True,))
for fn in (baseline_predict, lambda e, i: candidate_predict(e, i, cache)):
    try:
        fn(model, {})
        raise AssertionError("BAD_TABLE_NOT_REFUSED_AFTER_CACHE")
    except ValueError:
        pass
model["B"] = (("A",), (True, False))
check(candidate_predict(model, {}, cache) == baseline_predict(model, {}), "CACHE_REVALIDATED_AFTER_MUTATION")

def measure(case, pairs=120):
    baseline_values, candidate_values, paired_gains = [], [], []
    for index in range(pairs):
        if index % 2 == 0:
            start = time.perf_counter_ns()
            baseline(*case)
            baseline_ms = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            candidate(*case)
            candidate_ms = (time.perf_counter_ns() - start) / 1e6
        else:
            start = time.perf_counter_ns()
            candidate(*case)
            candidate_ms = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            baseline(*case)
            baseline_ms = (time.perf_counter_ns() - start) / 1e6
        baseline_values.append(baseline_ms)
        candidate_values.append(candidate_ms)
        paired_gains.append((baseline_ms - candidate_ms) / baseline_ms * 100)
    baseline_median = statistics.median(baseline_values)
    candidate_median = statistics.median(candidate_values)
    p95 = lambda values: sorted(values)[int(.95 * (len(values) - 1))]
    return {
        "baseline_median_ms": round(baseline_median, 6),
        "candidate_median_ms": round(candidate_median, 6),
        "median_gain_pct": round((baseline_median - candidate_median) / baseline_median * 100, 2),
        "median_paired_gain_pct": round(statistics.median(paired_gains), 2),
        "paired_wins": sum(c < b for b, c in zip(baseline_values, candidate_values)),
        "pairs": pairs,
        "baseline_p95_ms": round(p95(baseline_values), 6),
        "candidate_p95_ms": round(p95(candidate_values), 6),
        "saved_ms_per_call": round(baseline_median - candidate_median, 6),
    }

def count_sort_calls(case, candidate_mode):
    counter = {"sort_calls": 0}
    class CountingTopologicalSorter(TopologicalSorter):
        def static_order(self):
            counter["sort_calls"] += 1
            return super().static_order()
    local_ns = {"TopologicalSorter": CountingTopologicalSorter}
    exec(compile(HELPERS + "\n" + SCIENCE, "counted_pinned_fragments", "exec"), local_ns)
    if candidate_mode:
        fn = candidate_builder(local_ns)[0]
    else:
        fn = local_ns["discriminate"]
    result = fn(*case)
    check(len(result["compatible"]) == len(case[0]), "ALL_MODELS_COMPATIBLE_FOR_SORT_COUNT")
    return counter["sort_calls"]

profiles = {
    "5v_8m_8e": make_case(5, 8, 8, 1005),
    "16v_16m_16e": make_case(16, 16, 16, 1016),
    "32v_24m_32e": make_case(32, 24, 32, 1032),
}
benchmarks, memory, sort_counts = {}, {}, {}
for name, case in profiles.items():
    baseline(*case)
    candidate(*case)
    benchmarks[name] = measure(case, 120)
    peaks = {"baseline": [], "candidate": []}
    for repeat in range(5):
        order = (("baseline", baseline), ("candidate", candidate)) if repeat % 2 == 0 else (("candidate", candidate), ("baseline", baseline))
        for label, fn in order:
            gc.collect()
            tracemalloc.start()
            fn(*case)
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            peaks[label].append(peak)
    memory[name] = {
        "baseline_peak_bytes_median": int(statistics.median(peaks["baseline"])),
        "candidate_peak_bytes_median": int(statistics.median(peaks["candidate"])),
        "delta_bytes": int(statistics.median(peaks["candidate"]) - statistics.median(peaks["baseline"])),
        "delta_pct": round((statistics.median(peaks["candidate"]) / statistics.median(peaks["baseline"]) - 1) * 100, 1),
        "repeats_per_variant": 5,
    }
    if name in ("5v_8m_8e", "32v_24m_32e"):
        bsort = count_sort_calls(case, False)
        csort = count_sort_calls(case, True)
        sort_counts[name] = {
            "baseline_static_order_calls": bsort,
            "candidate_static_order_calls": csort,
            "reduction_pct": round((1 - csort / bsort) * 100, 2),
        }
        check(bsort == 2 * len(case[0]) * (1 + len(case[2])), f"BASELINE_SORT_COUNT_{name}")
        check(csort == 2 * len(case[0]), f"CANDIDATE_SORT_COUNT_{name}")

retained_cache_objects = {}
for name, case in profiles.items():
    cache = {}
    for model in case[0].values():
        candidate_predict(model, {}, cache)
    retained_bytes = sys.getsizeof(cache)
    for equations, order, parent_signature in cache.values():
        retained_bytes += sys.getsizeof((equations, order, parent_signature))
        retained_bytes += sys.getsizeof(order) + sys.getsizeof(parent_signature)
    retained_cache_objects[name] = {
        "models_cached": len(cache),
        "retained_cache_objects_bytes": retained_bytes,
        "scope": "shallow size of cache dict/value/order/signature tuples; excludes input models and referenced keys/parent tuples",
    }

results = {
    "runtime": sys.version.split()[0],
    "platform": platform.platform(),
    "source": {
        "base_main_head": BASE_MAIN_HEAD,
        "base_etat_blob": BASE_ETAT_BLOB,
        "r08_support_head": R08_SUPPORT_HEAD,
        "r08_witness_blob": R08_WITNESS_BLOB,
        "astra_snapshot": ASTRA_SNAPSHOT,
        "astra_science_blob": ASTRA_SCIENCE_BLOB,
        "astra_strategy_blob": ASTRA_STRATEGY_BLOB,
        "science_fragment_sha256": EXPECTED_SCIENCE_SHA256,
        "helper_fragment_sha256": EXPECTED_HELPERS_SHA256,
        "m06_review_comment": M06_REVIEW_COMMENT,
        "m06_review_head": M06_REVIEW_HEAD,
        "m06_review_receipt_blob": M06_REVIEW_RECEIPT_BLOB,
    },
    "tests": {
        "new_baseline_equivalence_scenarios": 500,
        "independent_oracle_scenarios": 160,
        "invalid_input_refusal_parity": len(bad_cases),
        "existing_m06_malformed_model_attribute_error_preserved": shape_outcomes[0],
        "cache_mutation_challenges": 3,
        "result": "PASS",
    },
    "benchmark": {
        "method": "120 AB/BA paired wall-clock comparisons per profile; median and p95",
        "profiles": benchmarks,
    },
    "topological_sort_calls": sort_counts,
    "memory_tracemalloc": {
        "scope": "Python allocation peak only; not RSS; median of five alternating measurements",
        "profiles": memory,
    },
    "retained_cache_objects": retained_cache_objects,
    "limits": [
        "Exact source fragments copied from R08's pinned witness; full Astra package/import graph not executed.",
        "Finite synthetic binary structural models only; no model, runtime, Oracle, project data, or production consumer.",
        "The 16/32-variable profiles are within function bounds but exceed the R08 witness's tested 2-5 variable domain.",
        "The 5-variable/8-model/8-experiment profile matches the R08 witness maximum; actual invocation frequency and mission contribution remain UNKNOWN.",
        "Candidate cache is call-local; no cross-call cache, global state, or authority change.",
        "M06 #7739979470 found models={'M1': None} raises AttributeError before input-shape validation; this candidate preserves the existing behavior and does not resolve it.",
        "Adoption remains PARK pending the R08 input-shape guard and M02 review.",
        "Tracemalloc is not RSS.",
    ],
}
Path(__file__).with_name("RESULTS.json").write_text(json.dumps(results, sort_keys=True, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results, sort_keys=True, indent=2))
