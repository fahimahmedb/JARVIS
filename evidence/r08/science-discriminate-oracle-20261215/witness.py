from graphlib import TopologicalSorter
from itertools import product
from random import Random
from hashlib import sha256
import json

HELPERS = '''\
def require(condition, reason="unrepresentable"):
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

SCIENCE = '''\
def predict(equations, intervention):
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

ns = {"TopologicalSorter": TopologicalSorter}
exec(compile(HELPERS + "\n" + SCIENCE, "pinned_astra_fragments", "exec"), ns)
predict = ns["predict"]
discriminate = ns["discriminate"]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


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
    check(len(solutions) == 1, (equations, intervention, solutions))
    return solutions[0]


def oracle_discriminate(models, observed, experiments, budget):
    baseline = {k: oracle_predict(m, {}) for k, m in models.items()}
    compatible = {
        k: m for k, m in models.items()
        if all(baseline[k][v] is value for v, value in observed.items())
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
        if not any(
            other != score and all(x >= y for x, y in zip(other, score))
            for other in scores.values()
        )
    )
    return {
        "compatible": sorted(compatible),
        "partitions": partitions,
        "designs": designs,
        "status": "MODEL_MISS" if not compatible else "CONDITIONAL_ONLY",
        "execution_authorized": False,
    }


def normalize(result):
    return {
        "compatible": result["compatible"],
        "partitions": {
            name: {outcome: sorted(ids) for outcome, ids in groups.items()}
            for name, groups in result["partitions"].items()
        },
        "designs": result["designs"],
        "status": result["status"],
        "execution_authorized": result["execution_authorized"],
    }


def make_model(names, rng):
    model = {}
    for i, name in enumerate(names):
        parents = tuple(p for p in names[:i] if rng.random() < 0.38)
        table = tuple(bool(rng.getrandbits(1)) for _ in range(2 ** len(parents)))
        model[name] = (parents, table)
    return model


rng = Random(20261215)
scenario_count = 2500
oracle_prediction_checks = selector_checks = order_invariance_checks = renaming_checks = 0
for case in range(scenario_count):
    nvars = rng.randint(2, 5)
    names = tuple(chr(65+i) for i in range(nvars))
    nmodels = rng.randint(1, 8)
    models = {f"M{i}": make_model(names, rng) for i in range(nmodels)}
    baselines = {k: oracle_predict(m, {}) for k, m in models.items()}
    observed_names = rng.sample(list(names), rng.randint(1, nvars))
    if case % 5 == 0:
        truth = baselines[rng.choice(list(models))]
        observed = {v: truth[v] for v in observed_names}
    else:
        observed = {v: bool(rng.getrandbits(1)) for v in observed_names}
    nexperiments = rng.randint(0, 8)
    experiments = {}
    for j in range(nexperiments):
        chosen = rng.sample(list(names), rng.randint(0, nvars))
        intervention = {v: bool(rng.getrandbits(1)) for v in chosen}
        read = rng.choice(names)
        cost = rng.randint(0, 6)
        experiments[f"E{j}"] = (intervention, read, cost)
    budget = rng.randint(0, 6)

    for model in models.values():
        for intervention in ({},) + tuple(x[0] for x in experiments.values()):
            check(predict(model, intervention) == oracle_predict(model, intervention), (case, model, intervention))
            oracle_prediction_checks += 1

    actual = discriminate(models, observed, experiments, budget)
    expected = oracle_discriminate(models, observed, experiments, budget)
    check(normalize(actual) == normalize(expected), (case, actual, expected))
    selector_checks += 1

    model_items = list(models.items())
    experiment_items = list(experiments.items())
    rng.shuffle(model_items)
    rng.shuffle(experiment_items)
    permuted = discriminate(dict(model_items), observed, dict(experiment_items), budget)
    check(normalize(permuted) == normalize(actual), (case, normalize(permuted), normalize(actual)))
    order_invariance_checks += 1

    if case < 300 and experiments:
        model_rename = {old: f"Q{i}" for i, old in enumerate(models)}
        experiment_rename = {old: f"X{i}" for i, old in enumerate(experiments)}
        renamed_models = {model_rename[k]: v for k, v in models.items()}
        renamed_experiments = {experiment_rename[k]: v for k, v in experiments.items()}
        renamed = discriminate(renamed_models, observed, renamed_experiments, budget)
        mapped_compatible = sorted(model_rename[k] for k in actual["compatible"])
        mapped_partitions = {
            experiment_rename[name]: {
                outcome: sorted(model_rename[k] for k in group)
                for outcome, group in groups.items()
            }
            for name, groups in actual["partitions"].items()
        }
        mapped_designs = sorted(experiment_rename[k] for k in actual["designs"])
        check(renamed["compatible"] == mapped_compatible, "renamed compatible set")
        check(normalize(renamed)["partitions"] == mapped_partitions, "renamed partitions")
        check(renamed["designs"] == mapped_designs, "renamed frontier")
        renaming_checks += 1

m1 = {"A": ((), (False,)), "B": (("A",), (False, True))}
m2 = {"A": ((), (False,)), "B": (("A",), (False, False))}
models = {"M1": m1, "M2": m2}
obs = {"B": False}
experiments = {
    "probe_a": ({"A": True}, "B", 1),
    "probe_a_tie": ({"A": True}, "B", 1),
    "too_expensive": ({"A": True}, "B", 2),
    "no_split": ({"A": False}, "B", 0),
}
result = discriminate(models, obs, experiments, 1)
check(result["compatible"] == ["M1", "M2"], "compatible fixture")
check(result["partitions"]["probe_a"] == {False: ["M2"], True: ["M1"]}, "intervention fixture")
check(result["designs"] == ["probe_a", "probe_a_tie"], "equal frontier labels preserved")
check("too_expensive" not in result["partitions"], "over-budget excluded")
check("no_split" not in result["partitions"], "non-discriminating excluded")
check(result["execution_authorized"] is False, "no execution authority")

miss = discriminate(models, {"B": True}, experiments, 1)
check(miss["status"] == "MODEL_MISS" and miss["designs"] == [], "model miss")

cycle = {"A": (("B",), (False, True)), "B": (("A",), (False, True))}
try:
    predict(cycle, {})
    raise AssertionError("cycle accepted")
except ValueError:
    pass
try:
    predict(m1, {"A": 1})
    raise AssertionError("non-bool intervention accepted")
except ValueError:
    pass
try:
    discriminate(models, {"B": False}, {"bad": ({}, "missing", 0)}, 1)
    raise AssertionError("unknown read accepted")
except ValueError:
    pass

summary = {
    "source_blob": "71a281f1179d338ce9fe873266b0b865b94824fa",
    "helper_blob": "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e",
    "source_fragment_sha256": sha256(SCIENCE.encode()).hexdigest(),
    "helper_fragment_sha256": sha256(HELPERS.encode()).hexdigest(),
    "seed": 20261215,
    "scenarios": scenario_count,
    "oracle_prediction_checks": oracle_prediction_checks,
    "selector_oracle_checks": selector_checks,
    "order_invariance_checks": order_invariance_checks,
    "renaming_checks": renaming_checks,
    "counterexamples": 8,
    "result": "PASS",
    "qualification": "DEV_ONLY",
    "execution_authorized": False,
    "limitations": [
        "exact source fragments were copied from pinned blobs; full package import not exercised",
        "finite synthetic binary structural models only",
        "no real causal inference, model, runtime, Oracle, project data, or production consumer exercised",
        "no independent reviewer or adoption"
    ]
}
print(json.dumps(summary, sort_keys=True, indent=2))
