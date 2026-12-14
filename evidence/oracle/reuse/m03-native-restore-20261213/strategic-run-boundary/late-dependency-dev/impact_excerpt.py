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


