"""Offline M03 decision support. No state transitions, scheduling or execution."""

from graphlib import TopologicalSorter
from prototypes.feedback import seal
from prototypes.information import advise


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


def portfolio(
    rows, budget, version, *, reserve=0, due=None, benefits=(), exclusions=(), required=(), start=0
):
    """M02 serial rows. Each state stores ONE feasible witness, not a unique order.
    Deadlines are absolute. Joint rewards apply once when the full set is present.
    Already earned rewards are sunk. Dependencies of certified done rows are
    assumed reconciled upstream. Objective: maximum incremental value."""
    identity = seal(rows, budget, version)
    require(len(rows) <= 14 and natural(start) and natural(reserve) and reserve <= budget)
    due = {} if due is None else due
    require(type(due) is dict and due.keys() <= rows.keys() and all(map(natural, due.values())))
    require(all(type(s) is tuple and len(s) <= 64 for s in (benefits, exclusions, required)))
    names = tuple(sorted(rows))
    bit = {x: 1 << i for i, x in enumerate(names)}

    def mask(xs):
        require(
            type(xs) is tuple
            and len(xs) <= len(rows)
            and all(x in rows for x in xs)
            and len(set(xs)) == len(xs)
        )
        return sum(bit[x] for x in xs)

    need = mask(required)
    conflicts = [mask(pair) for pair in exclusions if len(pair) == 2]
    require(len(conflicts) == len(exclusions))
    done = sum(bit[x] for x, r in rows.items() if all(r[3:]))
    require(not any(done & c == c for c in conflicts), "inconsistent commitments")
    bonus = []
    for group, value in benefits:
        require(group and type(value) is int and abs(value) <= 10**9)
        m = mask(group)
        if done & m != m:
            bonus.append((m, value))
    eligible = [
        (x, bit[x], d, v, mask(deps))
        for x, (d, v, deps, a, f, completed) in sorted(rows.items())
        if a and f and not completed
    ]
    # All serial orders of the same subset have the same finish time and value.
    states = {done: (0, 0, ())}
    for subset in range(done, 1 << len(names)):
        if subset not in states:
            continue
        elapsed, value, order = states[subset]
        for x, b, d, v, deps in eligible:
            target = subset | b
            if target in states or deps & subset != deps:
                continue
            if elapsed + d > budget - reserve or (x in due and start + elapsed + d > due[x]):
                continue
            if any(target & c == c for c in conflicts):
                continue
            extra = sum(w for m, w in bonus if m & b and target & m == m)
            states[target] = elapsed + d, value + v + extra, order + (x,)
    feasible = {m: s for m, s in states.items() if m & need == need}
    # This additional digest is not a compatible M02 feedback reference.
    if due or benefits or exclusions or required or reserve or start:
        import hashlib
        import json

        identity = hashlib.sha256(
            json.dumps(
                [identity, due, benefits, exclusions, required, reserve, start], sort_keys=True
            ).encode()
        ).hexdigest()
    result = dict(scope=identity, execution_authorized=False, states=len(states))
    if not feasible:
        return dict(result, status="INFEASIBLE")
    best = max(v for _, v, _ in feasible.values())
    optima = {m: s for m, s in feasible.items() if s[1] == best}
    elapsed, _, plan = min(optima.values())

    # Marginal opportunity losses relative to a constrained rerun. None=infeasible.
    def loss(b, include):
        val = max((s[1] for m, s in feasible.items() if bool(m & b) == include), default=None)
        return None if val is None else best - val

    return dict(
        result,
        status="DEV_ADVICE",
        value=best,
        plan=plan,
        elapsed=elapsed,
        tied_subsets=len(optima),
        remaining=budget - reserve - elapsed,
        force_cost={x: loss(b, True) for x, b in bit.items() if not done & b},
        omit_cost={x: loss(b, False) for x, b in bit.items() if not done & b},
    )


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


def alternatives(options):
    """Scenario columns. Expose rival criteria, never infer risk preference."""
    non_dominated = frontier(options)
    ideal = tuple(map(max, zip(*options.values())))
    regret = {k: max(a - b for a, b in zip(ideal, v)) for k, v in options.items()}
    floor = {k: min(v) for k, v in options.items()}
    robust = sorted(k for k in non_dominated if floor[k] == max(floor.values()))
    cautious = sorted(k for k in non_dominated if regret[k] == min(regret.values()))
    return dict(
        frontier=non_dominated,
        regret=regret,
        worst=floor,
        maximin=robust,
        minimax_regret=cautious,
        preference_material=not bool(set(robust) & set(cautious)),
    )


def wait_value(now, later, signal, delay_cost, *, slack, delay, confirmed, current, running):
    """One future signal. Explicit post-delay table can remove expired options.
    delay_cost is a utility debit outside the future utilities, not a time."""
    if running is False:
        return dict(status="STOP", execution_authorized=False)
    require(all(natural(x) for x in (slack, delay, delay_cost)))
    args = dict(confirmed=confirmed, current=current, running=running, objective="maximin")
    direct = advise(now, (), 0, 0, **args)
    if direct["status"] != "DEV_ADVICE":
        return direct
    if delay > slack:
        return dict(status="BLOCK_WAIT", direct=direct["direct"], execution_authorized=False)
    decision = advise(later, ((signal, 0),), 0, 0, **args)
    if decision["status"] != "DEV_ADVICE" or len(now[0]) != len(later[0]):
        return dict(status="UNKNOWN", execution_authorized=False)
    return dict(
        status="DEV_ADVICE",
        execution_authorized=False,
        direct=direct["direct"],
        delta=decision["guarantee"] - delay_cost - direct["direct"],
        signal_gain=decision["improvement"],
        later=decision,
    )


def premortem(graph, risks, observed, now):
    """Risk = (node, leading indicator, consequence, mitigation, deadline,
    reversible). No probabilistic ranking. Escalations are recommendations."""
    require(
        natural(now)
        and type(risks) is dict
        and len(risks) <= 64
        and type(observed) is dict
        and all(label(x) and type(v) is bool for x, v in observed.items())
    )
    out = {}
    for key, (node, signal, consequence, response, deadline, reversible) in risks.items():
        require(
            all(map(label, (key, node, signal, consequence, response)))
            and natural(deadline)
            and type(reversible) is bool
        )
        state = observed.get(signal)
        status = (
            "UNKNOWN"
            if state is None
            else "WATCH"
            if not state
            else "LATE"
            if deadline < now
            else "REVIEW"
            if not reversible
            else "ALERT"
        )
        out[key] = dict(
            status=status,
            slack=deadline - now,
            signal=signal,
            consequence=consequence,
            proposed=response,
            reversible=reversible,
            downstream=impact(graph, (node,))["recheck"],
            execution_authorized=False,
        )
    return out


def critical_path(graph, durations, targets, deadline):
    """Dependency lower bound under unlimited parallel capacity. Never a dispatch
    estimate. Missing duration leaves the *affected* target indeterminate."""
    impact(graph, ())
    require(
        type(durations) is dict
        and durations.keys() == graph.keys()
        and all(v is None or natural(v) for v in durations.values())
        and type(targets) is tuple
        and 1 <= len(targets) <= len(graph)
        and len(set(targets)) == len(targets)
        and set(targets) <= graph.keys()
        and natural(deadline)
    )
    order = tuple(TopologicalSorter(graph).static_order())
    finish, missing = {}, {}
    for k in order:
        missing[k] = set().union(*(missing[p] for p in graph[k]))
        if durations[k] is None:
            missing[k].add(k)
        finish[k] = (
            None if missing[k] else durations[k] + max((finish[p] for p in graph[k]), default=0)
        )
    by_target = {}
    for t in targets:
        if missing[t]:
            by_target[t] = dict(unknown=sorted(missing[t]), earliest=None)
            continue
        latest = {t: finish[t]}
        for k in reversed(order):
            if k in latest:
                start = latest[k] - durations[k]
                for p in graph[k]:
                    latest[p] = min(latest.get(p, start), start)
        floats = {k: v - finish[k] for k, v in latest.items()}
        by_target[t] = dict(
            earliest=finish[t],
            margin=deadline - finish[t],
            critical=sorted(k for k, v in floats.items() if not v),
            floats=floats,
        )
    return by_target


def recourse(utilities, switch_costs, signal, *, confirmed, current, running):
    """Maximin value of each initial commitment with one possible switch.
    Utilities are total final outcomes from the same origin. Switch cost includes
    sunk loss. None forbids the transition. No assumed execution authority."""
    if running is False:
        return dict(status="STOP", execution_authorized=False)
    if not (confirmed is True and current is True and running is True):
        return dict(status="UNKNOWN", execution_authorized=False)
    require(
        type(utilities) is dict
        and 1 <= len(utilities) <= 12
        and type(switch_costs) is dict
        and switch_costs.keys() == utilities.keys()
    )
    frontier(utilities)
    n = len(next(iter(utilities.values())))
    require(
        type(signal) is tuple
        and len(signal) == n
        and n <= 12
        and all(type(x) is int and x in (0, 1) or type(x) is str and x == "?" for x in signal)
    )
    groups = {y: [w for w, s in enumerate(signal) if s in (y, "?")] for y in (0, 1)}
    report = {}
    for first, costs in switch_costs.items():
        require(
            type(costs) is dict
            and costs.keys() == utilities.keys()
            and costs[first] == 0
            and all(x is None or natural(x) for x in costs.values())
        )
        branches = {}
        for y, worlds in groups.items():
            if not worlds:
                continue
            pay = {
                k: min(utilities[k][w] for w in worlds) - c
                for k, c in costs.items()
                if c is not None
            }
            best = max(pay.values())
            branches[y] = dict(value=best, options=sorted(k for k, v in pay.items() if v == best))
        guarantee = min(b["value"] for b in branches.values())
        report[first] = dict(
            guarantee=guarantee,
            flexibility=guarantee - min(utilities[first]),
            irreversible=sum(x is not None for x in costs.values()) == 1,
            branches=branches,
        )
    return dict(status="DEV_ADVICE", by_commitment=report, execution_authorized=False)


def strategic_review(
    rows,
    budget,
    version,
    *,
    reserve,
    due,
    shared,
    confirmed_scope,
    running,
    current,
    additive,
    evidence,
    committed=(),
    start=0,
    exclusions=(),
    required=(),
):
    """M03 pre-selection only. Preserve sunk proofs. 'shared' maps benefit ID to
    (tasks, adjustment); evidence is a controller-owned map from ID to the
    independently attested (base seal, tasks, adjustment, primary receipt).
    The base seal includes the objective version, which must also name the unit,
    and cost convention. Deadlines and reserve are hashed separately. Receipts are not authentication."""
    if running is False:
        return dict(status="STOP", execution_authorized=False)
    if running is not True or current is not True:
        return dict(status="UNKNOWN", execution_authorized=False)
    try:
        require(
            type(rows) is dict
            and type(shared) is dict
            and type(evidence) is dict
            and len(shared) <= 64
            and type(additive) is bool
            and type(due) is dict
        )
        snapshot = rows.copy()
        terms_of_plan = dict(
            due=due, reserve=reserve, start=start, exclusions=exclusions, required=required
        )
        baseline = portfolio(snapshot, budget, version, **terms_of_plan)
        identity = baseline["scope"]
        require(confirmed_scope == identity and natural(reserve) and reserve <= budget)
        require(
            type(committed) is tuple
            and len(set(committed)) == len(committed)
            and set(committed) <= snapshot.keys()
        )
        # No decision can silently reissue or discard work with an unresolved claim.
        if committed:
            return dict(status="RECONCILE", open_claims=committed, execution_authorized=False)
        return _bound_review(
            snapshot, budget, version, terms_of_plan, baseline, shared, additive, evidence
        )
    except (ValueError, TypeError):
        return dict(status="UNKNOWN", execution_authorized=False)


def _bound_review(snapshot, budget, version, terms_of_plan, baseline, shared, additive, evidence):
    """Private continuation. Call only with this frame's internally computed
    baseline. Never import an external optimum or a cached baseline here."""
    identity = baseline["scope"]
    if baseline["status"] == "INFEASIBLE":
        return dict(status="INFEASIBLE", execution_authorized=False)
    terms, unbound, receipts = [], [], {}
    accounted = set()
    for key, (group, delta) in sorted(shared.items()):
        require(
            label(key)
            and type(group) is tuple
            and 2 <= len(group) <= len(snapshot)
            and all(x in snapshot for x in group)
            and len(set(group)) == len(group)
            and type(delta) is int
            and abs(delta) <= 10**9
        )
        # Consolidate multiple adjustments on the same set upstream.
        require(frozenset(group) not in accounted, "duplicate interaction")
        accounted.add(frozenset(group))
        bound = evidence.get(key)
        if (
            type(bound) is not tuple
            or len(bound) != 4
            or type(bound[2]) is not int
            or bound[:3] != (identity, group, delta)
            or not label(bound[3])
        ):
            unbound.append(key)
        else:
            require(bound[3] not in receipts.values(), "possible double count")
            terms.append((group, delta))
            receipts[key] = bound[3]
    if (unbound or not shared) and not additive:
        return dict(status="UNKNOWN", missing=unbound, execution_authorized=False)
    if unbound:
        # Partial corrections can be worse than none. Only a confirmed fallback.
        return dict(
            status="BASELINE_ONLY", advice=baseline, missing=unbound, execution_authorized=False
        )
    advice = (
        portfolio(snapshot, budget, version, **terms_of_plan, benefits=tuple(terms))
        if terms
        else baseline
    )
    old = {x for x, v in snapshot.items() if all(v[3:])}
    base_selection = old.union(baseline["plan"])
    adjusted_baseline = baseline["value"] + sum(
        d for g, d in terms if set(g) <= base_selection and not set(g) <= old
    )
    return dict(
        status="DEV_ADVICE",
        baseline=baseline,
        advice=advice,
        conditional_difference=advice["value"] - adjusted_baseline,
        receipts=receipts,
        preserved=sorted(old),
        execution_authorized=False,
    )


def residual(rows, *, budget, spent, held, reserve, uncertain, independent, version):
    """Affected tasks unavailable until M03 reconciles their claims.
    Only for additive, serial, disjoint work. Held and spent are exclusive.
    No retry, claim mutation, release or continuation authority."""
    seal(rows, budget, version)
    require(
        all(natural(x) for x in (spent, held, reserve))
        and type(uncertain) is tuple
        and set(uncertain) <= rows.keys()
    )
    if independent is not True or spent + held + reserve > budget:
        return dict(status="BLOCK", execution_authorized=False)
    affected = impact({k: v[2] for k, v in rows.items()}, uncertain)["recheck"]
    safe = {k: v if k not in affected else (*v[:3], False, False, v[5]) for k, v in rows.items()}
    plan = portfolio(safe, budget - spent - held, version, reserve=reserve)
    return dict(status="DEV_ADVICE", advice=plan, reconcile=affected, execution_authorized=False)
