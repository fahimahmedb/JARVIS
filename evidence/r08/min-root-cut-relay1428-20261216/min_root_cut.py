"""Bounded DEV diagnostic: minimum loss cut of an attested necessary-root graph.
Not a corroboration gate, probability, or authorization. No external I/O.
"""


def _label(value):
    return type(value) is str and 0 < len(value) <= 256 and bool(value.strip())


def diagnose(families, minimum, *, nominal_status, confirmed, current, running):
    base = dict(execution_authorized=False, promotion=False)
    if running is False:
        return dict(base, status="STOP")
    if running is not True or confirmed is not True or current is not True:
        return dict(base, status="UNKNOWN")
    if nominal_status in ("INSUFFICIENT", "SHARED_ORIGIN", "CONFLICT", "NOT_SUPPORTED"):
        return dict(base, status="NOT_SUPPORTED", nominal_status=nominal_status)
    if nominal_status != "SUPPORTED":
        return dict(base, status="UNKNOWN")
    if (type(families) is not dict or not 1 <= len(families) <= 14
            or type(minimum) is not int or not 1 <= minimum <= len(families)
            or not all(_label(k) and type(v) is frozenset and v
                       and all(map(_label, v)) for k, v in families.items())):
        return dict(base, status="UNKNOWN")
    names = tuple(sorted(families))
    deps = tuple(families[k] for k in names)
    roots = tuple(sorted(set().union(*deps)))
    if not 1 <= len(roots) <= 64:
        return dict(base, status="UNKNOWN")
    size = 1 << len(names)
    full = size - 1
    contains = bytearray(size)
    count = 0

    def witnesses(start, used, left, mask):
        nonlocal count
        if left == 0:
            contains[mask] = 1
            count += 1
            return
        for i in range(start, len(names) - left + 1):
            if used.isdisjoint(deps[i]):
                witnesses(i + 1, used | deps[i], left - 1, mask | (1 << i))

    witnesses(0, frozenset(), minimum, 0)
    if not count:
        return dict(base, status="UNKNOWN", reason="nominal_graph_inconsistent")
    # Subset zeta transform (boolean OR): does surviving mask contain a witness?
    for i in range(len(names)):
        bit = 1 << i
        for mask in range(size):
            if mask & bit and contains[mask ^ bit]:
                contains[mask] = 1
    # Each loss removes all families that require that root. Keep the cheapest
    # lexicographic loss tuple for each reachable union of removed families.
    best = {0: ()}
    for root in roots:
        remove = sum(1 << i for i, d in enumerate(deps) if root in d)
        for mask, prior in tuple(best.items()):
            target = mask | remove
            candidate = prior + (root,)
            old = best.get(target)
            if old is None or (len(candidate), candidate) < (len(old), old):
                best[target] = candidate
    cut = min((v for mask, v in best.items() if not contains[full ^ mask]),
              key=lambda v: (len(v), v))
    removed = tuple(k for k in names if families[k].intersection(cut))
    return dict(base, status="DEV_ROOT_CUT_ONLY", nominal_witnesses=count,
                minimum_losses=len(cut), root_cut=cut, removed_families=removed,
                states=len(best))
