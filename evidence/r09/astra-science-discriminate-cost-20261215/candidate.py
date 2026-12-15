"""Call-local topological-order reuse candidate for Astra science.discriminate.

Evidence-only. build_candidate receives the pinned module namespace so existing
validation and frontier helpers remain authoritative and unchanged.
"""
def build_candidate(namespace):
    TopologicalSorter = namespace["TopologicalSorter"]
    require = namespace["require"]
    impact = namespace["impact"]
    label = namespace["label"]
    natural = namespace["natural"]
    frontier = namespace["frontier"]

    def parents_of(value):
        parents, table = value
        return parents

    def predict_cached(equations, intervention, cache):
        require(
            type(equations) is dict
            and 1 <= len(equations) <= 32
            and type(intervention) is dict
            and intervention.keys() <= equations.keys()
            and all(type(v) is bool for v in intervention.values())
        )
        cache_key = id(equations)
        previous = cache.get(cache_key)
        order = None
        if previous is not None and previous[0] is equations:
            old_order = previous[1]
            if len(equations) == len(old_order) and all(node in equations for node in old_order):
                current_parents = tuple(parents_of(equations[node]) for node in old_order)
                if current_parents == previous[2]:
                    order = old_order
        if order is None:
            graph = {key: parents for key, (parents, table) in equations.items()}
            impact(graph, ())
            order = tuple(TopologicalSorter(graph).static_order())
            parent_signature = tuple(parents_of(equations[node]) for node in order)
            cache[cache_key] = (equations, order, parent_signature)

        values = {}
        for node in order:
            parents, table = equations[node]
            require(
                len(parents) <= 6
                and type(table) is tuple
                and len(table) == 2 ** len(parents)
                and all(type(v) is bool for v in table)
            )
            index = 0
            for parent in parents:
                index = 2 * index + values[parent]
            values[node] = intervention.get(node, table[index])
        return values

    def discriminate_cached(models, observed, experiments, budget):
        """Same contract as pinned discriminate; cache only validated graph order."""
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
        cache = {}
        remaining = {}
        for name, model in models.items():
            prediction = predict_cached(model, {}, cache)
            if all(prediction[key] is value for key, value in observed.items()):
                remaining[name] = model
        choices, partitions = {}, {}
        for name, (intervention, read, cost) in experiments.items():
            require(label(name) and read in variables and natural(cost))
            if cost > budget:
                continue
            groups = {False: [], True: []}
            for model_name, model in remaining.items():
                groups[predict_cached(model, intervention, cache)[read]].append(model_name)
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

    return discriminate_cached, predict_cached
