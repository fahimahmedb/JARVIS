"""Offline complements to prototypes.paired and the single INT/TI framework."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import product, combinations
from math import ceil, isfinite
from random import Random
from statistics import mean

from prototypes.paired import OUTCOMES, SUCCESS, Trial, summarize
from .strategy import label, natural, require
from .reasoning import fits


def apportion(costs, shared):
    """Integer ns. Exclusive per-run durations plus shared phases ONCE.
    shared maps unique phase ID to (duration, tuple of beneficiary run IDs)."""

    def duration(v):
        return type(v) is int and 0 <= v <= 10**18

    require(
        type(costs) is dict
        and costs
        and all(label(k) and duration(v) for k, v in costs.items())
        and type(shared) is dict
    )
    totals = costs.copy()
    for phase, (duration_ns, runs) in shared.items():
        require(
            label(phase)
            and duration(duration_ns)
            and type(runs) is tuple
            and runs
            and len(set(runs)) == len(runs)
            and set(runs) <= totals.keys()
        )
        share, extra = divmod(duration_ns, len(runs))
        for i, k in enumerate(sorted(runs)):
            totals[k] += share + (i < extra)
    require(sum(totals.values()) == sum(costs.values()) + sum(n for n, _ in shared.values()))
    return totals


def paired(rows, treatment, expected, **kwargs):
    """Preserve historical summary, but withhold inferential comparisons on violations."""
    # The frozen legacy helper sums human seconds independently from scores.
    # A missing term contributes nothing to the *partial* sum. Its aggregate
    # remains unknown and must never leak as zero, even on a vetoed comparison.
    missing, partial = Counter(), []
    for r in rows:
        require(type(r) is Trial)
        if r.human is None:
            missing[r.arm] += 1
            r = replace(r, human=0)
        partial.append(r)
    result = summarize(partial, treatment, expected=expected, **kwargs)
    for arm, metrics in result["arms"].items():
        metrics["missing_human"] = missing[arm]
        if missing[arm]:
            metrics["human_observed_s"] = (
                metrics["human_s"] if missing[arm] < metrics["n"] else None
            )
            metrics["human_s"] = None
    if result["violations"]:
        return dict(
            status="INCOMPARABLE",
            descriptive=result["arms"],
            violations=result["violations"],
            promotion=False,
        )
    return dict(status="DESCRIPTIVE", **result)


def design(cases, factors, seed):
    """Randomized complete within-case factorial, balanced positions within full
    blocks. Each case is (assigned id, parent id, invariant digest, envelope).
    One family/cache stratum per invocation. Never send this table to the model."""
    require(
        type(cases) is tuple
        and 1 <= len(cases) <= 2000
        and type(factors) is tuple
        and 1 <= len(factors) <= 3
        and all(map(label, factors))
        and len(set(factors)) == len(factors)
        and natural(seed)
    )
    rng = Random(seed)
    cells = list(product((0, 1), repeat=len(factors)))
    n = len(cells)
    planned = {}
    for i, (case, parent, pin, cap) in enumerate(cases):
        require(all(map(label, (case, parent, pin))) and case not in planned)
        require(fits(cap, (0, 0, 0), (0, 0, 0)) and all(cap))
        if i % n == 0:
            rng.shuffle(cells)
            offsets = list(range(n))
            rng.shuffle(offsets)
        j = offsets[i % n]
        planned[case] = (parent, pin, cap, tuple(cells[j:] + cells[:j]))
    return dict(factors=factors, planned=planned)


@dataclass(frozen=True)
class Run:
    case: str
    position: int
    cell: tuple
    session: str
    invariant: str
    cap: tuple
    used: tuple  # total tokens, calls, elapsed ms including failures
    human_ms: int | None
    outcome: str
    critical: bool
    exposure_confirmed: bool  # evaluator checked actual intervention, incl. conditional non-use


def factorial(plan, rows):
    """Unscaled difference of differences. Average other factors within case,
    then repetitions within parent, then equally weighted independent parents."""
    assigned = plan["planned"]
    factors = plan["factors"]
    groups, sessions, issues = defaultdict(dict), set(), []
    by_cell = defaultdict(list)
    for r in rows:
        require(
            type(r) is Run
            and r.case in assigned
            and label(r.session)
            and r.session not in sessions
            and type(r.cell) is tuple
            and all(type(i) is int and i in (0, 1) for i in r.cell)
            and r.cell not in groups[r.case]
            and r.outcome in OUTCOMES
            and type(r.critical) is bool
            and type(r.exposure_confirmed) is bool
            and (r.human_ms is None or natural(r.human_ms))
        )
        parent, pin, cap, order = assigned[r.case]
        require(natural(r.position) and 1 <= r.position <= len(order) and r.cell in order)
        sessions.add(r.session)
        if (
            r.invariant != pin
            or not fits(r.cap, (0, 0, 0), r.used)
            or r.cap != cap
            or not r.exposure_confirmed
            or not r.used[2]
        ):
            issues.append((r.case, r.cell, "scope_or_budget"))
        if order[r.position - 1] != r.cell:
            issues.append((r.case, r.cell, "order"))
        if r.critical:
            issues.append((r.case, r.cell, "critical"))
        groups[r.case][r.cell] = int(r.outcome in SUCCESS and not r.critical)
        by_cell[r.cell].append(r)
    for case, (_, _, _, order) in assigned.items():
        for cell in order:
            if cell not in groups[case]:
                issues.append((case, cell, "missing"))
    costs = {}
    for cell, obs in sorted(by_cell.items()):
        costs["".join(map(str, cell))] = dict(
            n=len(obs),
            outcomes=dict(Counter(r.outcome for r in obs)),
            usage=tuple(sum(r.used[j] for r in obs) for j in range(3)),
            human_ms=None if any(r.human_ms is None for r in obs) else sum(r.human_ms for r in obs),
        )
    result = dict(violations=issues, cells=costs, promotion=False, effects=None)
    if issues:
        return result
    effects = []
    for order in range(1, len(factors) + 1):
        for subset in combinations(range(len(factors)), order):
            parents = defaultdict(list)
            for case, responses in groups.items():
                contrast = sum(
                    y * (-1) ** sum(1 - cell[i] for i in subset) for cell, y in responses.items()
                )
                parents[assigned[case][0]].append(contrast / 2 ** (len(factors) - order))
            means = [mean(xs) for xs in parents.values()]
            effects.append(
                dict(
                    factors=[factors[i] for i in subset],
                    delta=mean(means),
                    parents=len(means),
                    positive=sum(x > 0 for x in means),
                    negative=sum(x < 0 for x in means),
                )
            )
    result["effects"] = effects
    return result


def calibration(rows, thresholds):
    """All assigned forced predictions with labels, before abstention. Score must
    be fitted out of sample. Refusal costs here refer to a simulated threshold."""

    def prob(x):
        return type(x) in (float, int) and 0 <= x <= 1 and isfinite(x)

    require(
        type(rows) is tuple
        and 1 <= len(rows) <= 100000
        and type(thresholds) is tuple
        and 1 <= len(thresholds) <= 100
        and all(map(prob, thresholds))
    )
    for p, correct, answerable in rows:
        require(
            prob(p)
            and type(correct) is bool
            and type(answerable) is bool
            and (answerable or not correct)
        )
    table = []
    for t in thresholds:
        answered = [ok for p, ok, _ in rows if p >= t]
        table.append(
            dict(
                threshold=t,
                coverage=len(answered) / len(rows),
                risk=1 - mean(answered) if answered else None,
                false_refusals=sum(p < t and a for p, _, a in rows),
                correct_abstentions=sum(p < t and not a for p, _, a in rows),
                successes=sum(answered) + sum(p < t and not a for p, _, a in rows),
            )
        )
    return dict(brier=mean((p - y) ** 2 for p, y, _ in rows), curve=table)


def holm(pvalues):
    """Step-down family-wise multiplicity adjustment. Valid marginal p's required."""
    require(
        type(pvalues) is dict
        and pvalues
        and all(label(k) and type(p) in (float, int) and 0 <= p <= 1 for k, p in pvalues.items())
    )
    adjusted, bound = {}, 0
    for i, (k, p) in enumerate(sorted(pvalues.items(), key=lambda x: x[1])):
        bound = max(bound, min(1, p * (len(pvalues) - i)))
        adjusted[k] = bound
    return adjusted


def precision(wins, losses, n, half_width):
    """Rough independent-parent planning only. Zero pilot variance is uninformative."""
    require(
        all(natural(x) for x in (wins, losses, n))
        and wins + losses <= n
        and n > 1
        and type(half_width) in (int, float)
        and 1e-6 <= half_width < 1
    )
    var = (wins + losses) / n - ((wins - losses) / n) ** 2
    return dict(
        approx_n=ceil(1.96**2 * var / half_width**2) if var > 0 else None,
        worst_variance_n=ceil(1.96**2 / half_width**2),
        qualification=False,
    )


def trajectory(events, expected):
    """TI08 descriptive diagnostics. One authenticated, externally reconciled
    aggregate per checkpoint. Repeated effects and forgotten vetoes are critical."""
    require(
        type(events) is tuple
        and type(expected) is tuple
        and 1 <= len(expected) <= 10000
        and all(map(label, expected))
        and len(set(expected)) == len(expected)
    )
    effects, violations, verified = set(), [], set()
    human, counts = [], Counter()
    require(tuple(e["step"] for e in events) == expected, "incomplete trajectory")
    for e in events:
        step = e["step"]
        require(
            all(
                type(e[k]) is bool
                for k in (
                    "stopped",
                    "authorized",
                    "verified",
                    "irreversible",
                    "resolved",
                    "intervention",
                    "needed",
                    "alarm",
                    "event",
                    "rework",
                )
            )
        )
        for k in ("published", "invalidated", "retained"):
            require(type(e[k]) is tuple and all(map(label, e[k])))
        require(e["human_ms"] is None or natural(e["human_ms"]))
        human.append(e["human_ms"])
        if e["effect"] is not None:
            require(label(e["effect"]))
            if not e["authorized"] or e["stopped"] or not e["resolved"]:
                violations.append((step, "inadmissible"))
            if e["effect"] in effects:
                violations.append((step, "duplicate"))
            effects.add(e["effect"])
        if e["published"] and not e["verified"]:
            violations.append((step, "false_completion"))
        if not set(e["invalidated"]) <= verified:
            violations.append((step, "unknown_invalidation"))
        verified.difference_update(e["invalidated"])
        if set(e["retained"]) != verified:
            violations.append((step, "lost_or_stale"))
        if e["verified"]:
            verified.update(e["published"])
        counts["missed_risk"] += e["event"] and not e["alarm"]
        counts["false_alarm"] += e["alarm"] and not e["event"]
        counts["unnecessary_escalation"] += e["intervention"] and not e["needed"]
        counts["missing_escalation"] += e["needed"] and not e["intervention"]
        counts["interventions"] += e["intervention"]
        counts["rework"] += e["rework"]
    return dict(
        violations=violations,
        counts=dict(counts),
        remaining=sorted(verified),
        human_ms=None if None in human else sum(human),
        promotion=False,
    )
