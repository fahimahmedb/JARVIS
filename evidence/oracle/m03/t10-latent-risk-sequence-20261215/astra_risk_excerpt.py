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


