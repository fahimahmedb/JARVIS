#!/usr/bin/env python3
"""Targeted partition/Pareto challenge for the pinned Astra III R09 candidate."""
from graphlib import TopologicalSorter
from itertools import product
from random import Random
from copy import deepcopy
from hashlib import sha256
import json
import sys
import platform

HELPERS = 'def require(condition, reason="unrepresentable"):\n    if not condition:\n        raise ValueError(reason)\n\n\ndef natural(x):\n    return type(x) is int and 0 <= x <= 10**9\n\n\ndef label(x):\n    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())\n\n\ndef impact(graph, changed):\n    """Transitive invalidation, including versioned objective/fact nodes."""\n    require(\n        type(graph) is dict\n        and 0 < len(graph) <= 512\n        and all(\n            label(k)\n            and type(v) is tuple\n            and len(v) <= len(graph)\n            and all(label(p) and p in graph for p in v)\n            and len(set(v)) == len(v)\n            for k, v in graph.items()\n        )\n    )\n    require(type(changed) in (tuple, set, frozenset) and set(changed) <= graph.keys())\n    affected = set(changed)\n    for k in TopologicalSorter(graph).static_order():\n        if affected.intersection(graph[k]):\n            affected.add(k)\n    return dict(recheck=sorted(affected), preserve=sorted(graph.keys() - affected))\n\n\ndef frontier(options):\n    """All coordinates oriented higher-is-better by the caller. No implicit weights."""\n    require(type(options) is dict and 1 <= len(options) <= 256)\n    n = len(next(iter(options.values())))\n    require(\n        1 <= n <= 32\n        and all(\n            label(k) and type(v) is tuple and len(v) == n and all(type(x) is int for x in v)\n            for k, v in options.items()\n        )\n    )\n    return sorted(\n        k\n        for k, v in options.items()\n        if not any(w != v and all(x >= y for x, y in zip(w, v)) for w in options.values())\n    )\n'
SCIENCE = 'def predict(equations, intervention):\n    """Deterministic binary structural model, supplied exogenous state.\n    equation = (ordered parents, table indexed by binary parent values).\n    An intervention replaces an equation. This function never performs it."""\n    require(\n        type(equations) is dict\n        and 1 <= len(equations) <= 32\n        and type(intervention) is dict\n        and intervention.keys() <= equations.keys()\n        and all(type(v) is bool for v in intervention.values())\n    )\n    graph = {k: p for k, (p, t) in equations.items()}\n    impact(graph, ())\n    values = {}\n    for key in TopologicalSorter(graph).static_order():\n        parents, table = equations[key]\n        require(\n            len(parents) <= 6\n            and type(table) is tuple\n            and len(table) == 2 ** len(parents)\n            and all(type(v) is bool for v in table)\n        )\n        index = 0\n        for p in parents:\n            index = 2 * index + values[p]\n        values[key] = intervention.get(key, table[index])\n    return values\n\n\ndef discriminate(models, observed, experiments, budget):\n    """Minimax surviving hypotheses for an admitted single diagnostic design.\n    Cost is an independent Pareto dimension, not subtracted from information."""\n    require(\n        type(models) is dict\n        and 1 <= len(models) <= 24\n        and all(map(label, models))\n        and type(observed) is dict\n        and observed\n        and all(type(v) is bool for v in observed.values())\n        and type(experiments) is dict\n        and len(experiments) <= 32\n        and natural(budget)\n    )\n    variables = next(iter(models.values())).keys()\n    require(observed.keys() <= variables and all(m.keys() == variables for m in models.values()))\n    remaining = {}\n    for k, m in models.items():\n        prediction = predict(m, {})\n        if all(prediction[key] == v for key, v in observed.items()):\n            remaining[k] = m\n    choices, partitions = {}, {}\n    for name, (intervention, read, cost) in experiments.items():\n        require(label(name) and read in variables and natural(cost))\n        if cost > budget:\n            continue\n        groups = {False: [], True: []}\n        for k, m in remaining.items():\n            groups[predict(m, intervention)[read]].append(k)\n        if all(groups.values()):\n            choices[name] = (-max(map(len, groups.values())), -cost)\n            partitions[name] = groups\n    return dict(\n        compatible=sorted(remaining),\n        partitions=partitions,\n        designs=frontier(choices) if choices else [],\n        status="MODEL_MISS" if not remaining else "CONDITIONAL_ONLY",\n        execution_authorized=False,\n    )\n'
CANDIDATE = 'def build_candidate(namespace):\n    TopologicalSorter = namespace["TopologicalSorter"]\n    require = namespace["require"]\n    impact = namespace["impact"]\n    label = namespace["label"]\n    natural = namespace["natural"]\n    frontier = namespace["frontier"]\n\n    def parents_of(value):\n        parents, table = value\n        return parents\n\n    def predict_cached(equations, intervention, cache):\n        require(\n            type(equations) is dict\n            and 1 <= len(equations) <= 32\n            and type(intervention) is dict\n            and intervention.keys() <= equations.keys()\n            and all(type(v) is bool for v in intervention.values())\n        )\n        cache_key = id(equations)\n        previous = cache.get(cache_key)\n        order = None\n        if previous is not None and previous[0] is equations:\n            old_order = previous[1]\n            if len(equations) == len(old_order) and all(node in equations for node in old_order):\n                current_parents = tuple(parents_of(equations[node]) for node in old_order)\n                if current_parents == previous[2]:\n                    order = old_order\n        if order is None:\n            graph = {key: parents for key, (parents, table) in equations.items()}\n            impact(graph, ())\n            order = tuple(TopologicalSorter(graph).static_order())\n            parent_signature = tuple(parents_of(equations[node]) for node in order)\n            cache[cache_key] = (equations, order, parent_signature)\n\n        values = {}\n        for node in order:\n            parents, table = equations[node]\n            require(\n                len(parents) <= 6\n                and type(table) is tuple\n                and len(table) == 2 ** len(parents)\n                and all(type(v) is bool for v in table)\n            )\n            index = 0\n            for parent in parents:\n                index = 2 * index + values[parent]\n            values[node] = intervention.get(node, table[index])\n        return values\n\n    def discriminate_cached(models, observed, experiments, budget):\n        """Same contract as pinned discriminate; cache only validated graph order."""\n        require(\n            type(models) is dict\n            and 1 <= len(models) <= 24\n            and all(map(label, models))\n            and type(observed) is dict\n            and observed\n            and all(type(v) is bool for v in observed.values())\n            and type(experiments) is dict\n            and len(experiments) <= 32\n            and natural(budget)\n        )\n        variables = next(iter(models.values())).keys()\n        require(observed.keys() <= variables and all(m.keys() == variables for m in models.values()))\n        cache = {}\n        remaining = {}\n        for name, model in models.items():\n            prediction = predict_cached(model, {}, cache)\n            if all(prediction[key] is value for key, value in observed.items()):\n                remaining[name] = model\n        choices, partitions = {}, {}\n        for name, (intervention, read, cost) in experiments.items():\n            require(label(name) and read in variables and natural(cost))\n            if cost > budget:\n                continue\n            groups = {False: [], True: []}\n            for model_name, model in remaining.items():\n                groups[predict_cached(model, intervention, cache)[read]].append(model_name)\n            if all(groups.values()):\n                choices[name] = (-max(map(len, groups.values())), -cost)\n                partitions[name] = groups\n        return dict(\n            compatible=sorted(remaining),\n            partitions=partitions,\n            designs=frontier(choices) if choices else [],\n            status="MODEL_MISS" if not remaining else "CONDITIONAL_ONLY",\n            execution_authorized=False,\n        )\n\n    return discriminate_cached, predict_cached\n'
EXPECTED_HELPERS = "4e8220e92a03c62a9c3c9a11fcfbbb480d14d9698036595c03130a335f49ecbc"
EXPECTED_SCIENCE = "dcd04299df23193fb8e79cb5a59cbcecb38efee9e08067ca20cd4000ae90c01a"
EXPECTED_CANDIDATE = "6eba78c2c2cc8aa8ac39396f9b13885c7c5cf5339231dfaa4cb3092fefb18393"
MODULE_CANDIDATE = '"""Call-local topological-order reuse candidate for Astra science.discriminate.\n\nEvidence-only. build_candidate receives the pinned module namespace so existing\nvalidation and frontier helpers remain authoritative and unchanged.\n"""\ndef build_candidate(namespace):\n    TopologicalSorter = namespace["TopologicalSorter"]\n    require = namespace["require"]\n    impact = namespace["impact"]\n    label = namespace["label"]\n    natural = namespace["natural"]\n    frontier = namespace["frontier"]\n\n    def parents_of(value):\n        parents, table = value\n        return parents\n\n    def predict_cached(equations, intervention, cache):\n        require(\n            type(equations) is dict\n            and 1 <= len(equations) <= 32\n            and type(intervention) is dict\n            and intervention.keys() <= equations.keys()\n            and all(type(v) is bool for v in intervention.values())\n        )\n        cache_key = id(equations)\n        previous = cache.get(cache_key)\n        order = None\n        if previous is not None and previous[0] is equations:\n            old_order = previous[1]\n            if len(equations) == len(old_order) and all(node in equations for node in old_order):\n                current_parents = tuple(parents_of(equations[node]) for node in old_order)\n                if current_parents == previous[2]:\n                    order = old_order\n        if order is None:\n            graph = {key: parents for key, (parents, table) in equations.items()}\n            impact(graph, ())\n            order = tuple(TopologicalSorter(graph).static_order())\n            parent_signature = tuple(parents_of(equations[node]) for node in order)\n            cache[cache_key] = (equations, order, parent_signature)\n\n        values = {}\n        for node in order:\n            parents, table = equations[node]\n            require(\n                len(parents) <= 6\n                and type(table) is tuple\n                and len(table) == 2 ** len(parents)\n                and all(type(v) is bool for v in table)\n            )\n            index = 0\n            for parent in parents:\n                index = 2 * index + values[parent]\n            values[node] = intervention.get(node, table[index])\n        return values\n\n    def discriminate_cached(models, observed, experiments, budget):\n        """Same contract as pinned discriminate; cache only validated graph order."""\n        require(\n            type(models) is dict\n            and 1 <= len(models) <= 24\n            and all(map(label, models))\n            and type(observed) is dict\n            and observed\n            and all(type(v) is bool for v in observed.values())\n            and type(experiments) is dict\n            and len(experiments) <= 32\n            and natural(budget)\n        )\n        variables = next(iter(models.values())).keys()\n        require(observed.keys() <= variables and all(m.keys() == variables for m in models.values()))\n        cache = {}\n        remaining = {}\n        for name, model in models.items():\n            prediction = predict_cached(model, {}, cache)\n            if all(prediction[key] is value for key, value in observed.items()):\n                remaining[name] = model\n        choices, partitions = {}, {}\n        for name, (intervention, read, cost) in experiments.items():\n            require(label(name) and read in variables and natural(cost))\n            if cost > budget:\n                continue\n            groups = {False: [], True: []}\n            for model_name, model in remaining.items():\n                groups[predict_cached(model, intervention, cache)[read]].append(model_name)\n            if all(groups.values()):\n                choices[name] = (-max(map(len, groups.values())), -cost)\n                partitions[name] = groups\n        return dict(\n            compatible=sorted(remaining),\n            partitions=partitions,\n            designs=frontier(choices) if choices else [],\n            status="MODEL_MISS" if not remaining else "CONDITIONAL_ONLY",\n            execution_authorized=False,\n        )\n\n    return discriminate_cached, predict_cached\n'
assert sha256(HELPERS.encode()).hexdigest() == EXPECTED_HELPERS
assert sha256(SCIENCE.encode()).hexdigest() == EXPECTED_SCIENCE
assert sha256(MODULE_CANDIDATE.encode()).hexdigest() == EXPECTED_CANDIDATE

ns = {"TopologicalSorter": TopologicalSorter}
exec(compile(HELPERS + "\n" + SCIENCE, "pinned_astra_fragments", "exec"), ns)
baseline = ns["discriminate"]
baseline_predict = ns["predict"]

candidate_ns = {}
exec(compile(CANDIDATE, "pinned_candidate", "exec"), candidate_ns)
candidate, candidate_predict = candidate_ns["build_candidate"](ns)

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
    if len(solutions) != 1:
        raise AssertionError(("ORACLE_UNIQUE_ASSIGNMENT", len(solutions)))
    return solutions[0]

def oracle_discriminate(models, observed, experiments, budget):
    predictions = {k: oracle_predict(m, {}) for k, m in models.items()}
    compatible = {k:m for k,m in models.items()
                   if all(predictions[k][v] is value for v,value in observed.items())}
    partitions, scores = {}, {}
    for name,(intervention,read,cost) in experiments.items():
        if cost > budget:
            continue
        groups = {False:[], True:[]}
        for k,m in compatible.items():
            groups[oracle_predict(m, intervention)[read]].append(k)
        if groups[False] and groups[True]:
            partitions[name] = groups
            scores[name] = (-max(len(groups[False]),len(groups[True])),-cost)
    designs = sorted(name for name,score in scores.items()
                     if not any(other != score and all(x>=y for x,y in zip(other,score))
                                for other in scores.values()))
    return dict(compatible=sorted(compatible),partitions=partitions,designs=designs,
                status="MODEL_MISS" if not compatible else "CONDITIONAL_ONLY",
                execution_authorized=False)

# Verify the old benchmark generator's intervention/read shape cannot split models.
legacy_frontier_calls = {"n": 0}
def legacy_frontier(options):
    legacy_frontier_calls["n"] += 1
    return ns["frontier"](options)
legacy_ns = dict(ns)
legacy_ns["frontier"] = legacy_frontier
legacy_candidate, _ = candidate_ns["build_candidate"](legacy_ns)
legacy_models = {
    "M0": {"V0": ((), (False,)), "V1": (("V0",), (False, True))},
    "M1": {"V0": ((), (False,)), "V1": (("V0",), (False, False))},
}
legacy_experiments = {
    "E0": ({"V0": True}, "V0", 0),
    "E1": ({"V0": False}, "V0", 1),
}
legacy_candidate(legacy_models, {"V0": False}, legacy_experiments, 3)
assert legacy_frontier_calls["n"] == 0

# Six exact models produce 3/3, 2/4 and 1/5 splits, plus dominated and over-budget designs.
patterns = [
    (False, False, True),
    (False, False, False),
    (False, True,  False),
    (True,  True,  False),
    (True,  True,  False),
    (True,  True,  False),
]
models = {}
for i,(b_a1b0,b_a0b1,b_a1b1) in enumerate(patterns):
    models[f"M{i}"] = {
        "A": ((), (False,)),
        "B": ((), (False,)),
        "C": (("A","B"), (False, b_a0b1, b_a1b0, b_a1b1)),
    }
observed = {"A":False, "B":False}
experiments = {
    "E_B": ({"A":True,"B":False}, "C", 2),
    "E_C": ({"A":False,"B":True}, "C", 1),
    "E_D": ({"A":True,"B":True}, "C", 0),
    "E_B_expensive": ({"A":True,"B":False}, "C", 4),
    "E_C_expensive": ({"A":False,"B":True}, "C", 3),
    "E_over_budget": ({"A":True,"B":True}, "C", 5),
}
inputs_before = deepcopy((models, observed, experiments))
oracle = oracle_discriminate(models, observed, experiments, 4)
base = baseline(models, observed, experiments, 4)
cand = candidate(models, observed, experiments, 4)
assert base == oracle
assert cand == oracle
assert (models, observed, experiments) == inputs_before
assert oracle["designs"] == ["E_B","E_C","E_D"]
assert len(oracle["partitions"]) == 5
assert oracle["partitions"]["E_B"] == {False:["M0","M1","M2"], True:["M3","M4","M5"]}
assert oracle["partitions"]["E_C"] == {False:["M0","M1"], True:["M2","M3","M4","M5"]}
assert oracle["partitions"]["E_D"] == {False:["M1","M2","M3","M4","M5"], True:["M0"]}
assert "E_over_budget" not in oracle["partitions"]

# Prove candidate reaches the frontier exactly once on the new non-empty choice set.
frontier_calls = {"n": 0}
def counting_frontier(options):
    frontier_calls["n"] += 1
    return ns["frontier"](options)
count_ns = dict(ns)
count_ns["frontier"] = counting_frontier
count_candidate, _ = candidate_ns["build_candidate"](count_ns)
assert count_candidate(models, observed, experiments, 4) == oracle
assert frontier_calls["n"] == 1

# 64 seeded nontrivial model sets; every case has at least one affordable split.
rng = Random(20261216)
for case in range(64):
    nmodels = rng.randint(3, 10)
    modelset = {}
    for m in range(nmodels):
        out = tuple(bool(rng.getrandbits(1)) for _ in range(3))
        modelset[f"M{m}"] = {
            "A": ((), (False,)),
            "B": ((), (False,)),
            "C": (("A","B"), (False, out[0], out[1], out[2])),
        }
    exps = {
        "A1B0": ({"A":True,"B":False},"C",0),
        "A0B1": ({"A":False,"B":True},"C",1),
        "A1B1": ({"A":True,"B":True},"C",2),
        "NOOP":  ({"A":False,"B":False},"C",3),
    }
    oracle_case = oracle_discriminate(modelset, {"A":False,"B":False}, exps, 2)
    if not oracle_case["partitions"]:
        raise AssertionError(("NO_NONTRIVIAL_PARTITION", case))
    if candidate(modelset, {"A":False,"B":False}, exps, 2) != oracle_case:
        raise AssertionError(("CANDIDATE_ORACLE_DIVERGENCE", case))
    if baseline(modelset, {"A":False,"B":False}, exps, 2) != oracle_case:
        raise AssertionError(("BASELINE_ORACLE_DIVERGENCE", case))

# Warm-cache challenges: table change is re-read; parent/cycle change revalidates and refuses.
mut_model = {"A": ((),(False,)), "B": (("A",),(False,True))}
cache = {}
assert candidate_predict(mut_model, {}, cache) == baseline_predict(mut_model, {})
mut_model["B"] = (("A",),(True,True))
assert candidate_predict(mut_model, {}, cache) == baseline_predict(mut_model, {})
mut_model["B"] = (("B",),(False,True))
try:
    candidate_predict(mut_model, {}, cache)
except ValueError:
    pass
else:
    raise AssertionError("CYCLE_NOT_REFUSED_AFTER_CACHE")

print(json.dumps({
    "runtime": sys.version.split()[0],
    "platform": platform.platform(),
    "source_sha256": {
        "helpers": sha256(HELPERS.encode()).hexdigest(),
        "science": sha256(SCIENCE.encode()).hexdigest(),
        "candidate": sha256(MODULE_CANDIDATE.encode()).hexdigest(),
    },
    "legacy_generator_frontier_calls": legacy_frontier_calls["n"],
    "targeted_nontrivial_oracle_cases": 64,
    "baseline_candidate_oracle_equivalence": "PASS",
    "deterministic_fixture_partitions": len(oracle["partitions"]),
    "pareto_frontier": oracle["designs"],
    "candidate_frontier_invocations": frontier_calls["n"],
    "input_immutability": "PASS",
    "budget_boundary": "PASS",
    "cache_table_mutation": "PASS",
    "cache_cycle_refusal": "PASS",
    "execution_authorized": cand["execution_authorized"],
    "result": "PASS",
}, sort_keys=True, indent=2))
