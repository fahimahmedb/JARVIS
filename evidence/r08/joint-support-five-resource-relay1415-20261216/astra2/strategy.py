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


