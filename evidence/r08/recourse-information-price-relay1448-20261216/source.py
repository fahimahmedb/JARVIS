def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def natural(x):
    return type(x) is int and 0 <= x <= 10**9


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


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


