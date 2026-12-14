"""Independent subset reference. Feasible order by scheduling backwards:
among remaining sinks, put a latest-due one last (Lawler's rule).
Unlike a permutation search each subset is checked just once."""

from itertools import combinations


def exact(rows, budget, due, shared, exclusive, mandatory):
    completed = {x for x, v in rows.items() if all(v[3:])}
    pool = [x for x, r in rows.items() if r[3] and r[4] and not r[5]]
    scores = {}
    for k in range(len(pool) + 1):
        for picked in combinations(pool, k):
            selected = frozenset(picked)
            available = completed | selected
            if not set(mandatory) <= available or any(set(pair) <= available for pair in exclusive):
                continue
            if any(not set(rows[x][2]) <= available for x in picked):
                continue
            elapsed = sum(rows[x][0] for x in picked)
            if elapsed > budget:
                continue
            todo = set(selected)
            while todo:
                parents = set().union(*(rows[x][2] for x in todo))
                x = max(todo - parents, key=lambda j: (due.get(j, budget), j))
                if elapsed > due.get(x, budget):
                    break
                elapsed -= rows[x][0]
                todo.remove(x)
            else:
                value = sum(rows[x][1] for x in picked)
                value += sum(
                    d for g, d in shared if set(g) <= available and not set(g) <= completed
                )
                scores[selected] = value
    return scores
