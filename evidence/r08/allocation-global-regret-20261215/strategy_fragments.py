def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def natural(x):
    return type(x) is int and 0 <= x <= 10**9


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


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
