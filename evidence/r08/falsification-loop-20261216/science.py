"""Finite DEV experiments. No causal inference from correlations, trading, or promotion."""

from dataclasses import dataclass
from graphlib import TopologicalSorter
from itertools import combinations
from .strategy import label, natural, require, impact, frontier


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


def falsifiers(hypotheses, outcomes):
    """Observed counterexamples for prespecified predictions. Unknown is not success."""
    require(type(hypotheses) is dict and 1 <= len(hypotheses) <= 256 and type(outcomes) is dict)
    report = {}
    for name, predictions in hypotheses.items():
        require(
            label(name)
            and type(predictions) is dict
            and 1 <= len(predictions) <= 512
            and all(label(k) and type(v) is bool for k, v in predictions.items())
        )
        tested = [k for k in predictions if type(outcomes.get(k)) is bool]
        report[name] = dict(
            contradicted=sorted(k for k in tested if predictions[k] != outcomes[k]),
            unknown=sorted(predictions.keys() - set(tested)),
            tested=len(tested),
        )
    return report


def mutate(checks, variants):
    """Smallest diagnostic subset covering all detected DEV mutations.
    A surviving, possibly equivalent, mutant remains unresolved."""
    require(
        type(checks) is dict
        and 1 <= len(checks) <= 12
        and type(variants) is dict
        and 1 <= len(variants) <= 64
    )
    keys = sorted(checks)
    detected = {}
    for test, oracle in checks.items():
        require(label(test) and type(oracle) is bool)
        require(
            all(
                label(k) and v.keys() == checks.keys() and type(v[test]) is bool
                for k, v in variants.items()
            )
        )
        detected[test] = {k for k, v in variants.items() if v[test] != oracle}
    cover = set().union(*detected.values())
    minimal = next(
        group
        for size in range(len(keys) + 1)
        for group in combinations(keys, size)
        if set().union(*(detected[k] for k in group)) == cover
    )
    return dict(minimal=minimal, killed=sorted(cover), unresolved=sorted(variants.keys() - cover))


@dataclass(frozen=True)
class Observation:
    family: str
    event: int
    published: int
    universe_asof: int
    decision: int
    outcome_known: int
    gross: int
    fees: int
    slippage: int


def temporal(train, holdout, embargo):
    """Synthetic point-in-time audit. Integer ticks and fixed ex ante universe.
    Both positive and negative outcomes must be retained by the data custodian."""
    require(
        type(train) is tuple
        and type(holdout) is tuple
        and train
        and holdout
        and len(train) + len(holdout) <= 10000
        and natural(embargo)
    )
    for e in train + holdout:
        require(
            type(e) is Observation
            and label(e.family)
            and type(e.gross) is int
            and all(
                natural(x)
                for x in (
                    e.event,
                    e.published,
                    e.universe_asof,
                    e.decision,
                    e.outcome_known,
                    e.fees,
                    e.slippage,
                )
            )
        )
        require(
            e.event <= e.published <= e.decision < e.outcome_known
            and e.universe_asof <= e.decision,
            "lookahead",
        )
    require(
        max(e.outcome_known for e in train) + embargo < min(e.decision for e in holdout),
        "overlapping labels",
    )
    require(not {e.family for e in train}.intersection(e.family for e in holdout), "family leakage")
    return dict(
        n=len(holdout),
        gross=sum(e.gross for e in holdout),
        net=sum(e.gross - e.fees - e.slippage for e in holdout),
        qualification="UNKNOWN",
    )


def replication(first, second, *, novelty_review, useful, clean):
    """Evidence checklist for a claim, not a proof of independence or discovery."""
    fields = {"claim", "protocol", "source", "author", "verifier", "outcome", "code", "result"}
    for r in (first, second):
        require(type(r) is dict and r.keys() == fields and all(map(label, r.values())))
    problems = []
    for k in ("claim", "protocol", "outcome"):
        if first[k] != second[k]:
            problems.append("disagree:" + k)
    for k in ("source", "code", "result"):
        if first[k] == second[k]:
            problems.append("shared:" + k)
    if len({first["author"], first["verifier"], second["author"], second["verifier"]}) < 4:
        problems.append("review_overlap")
    for k, v in [("novelty", novelty_review), ("utility", useful), ("blind", clean)]:
        if v is not True:
            problems.append(k)
    return dict(unresolved=problems, independent_review_required=True, N5="UNKNOWN")
