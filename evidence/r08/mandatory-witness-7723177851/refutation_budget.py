"""DEV only: choose a bounded counterexample design, not execute tests."""
from itertools import combinations
from astra2.science import mutate
from astra2.strategy import label, natural, require


def budgeted_mutations(checks, variants, costs, *, budget, reserve, required,
                       objective, confirmed, current, running):
    """Costs share a caller-endorsed scalar unit. Critical variants are explicit.
    Predicted differences in the supplied table are not newly executed tests.
    Prefer complete required coverage, then total coverage, cost and size.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra):
        return dict(base, status=status, **extra)
    if running is False:
        return end('STOP')
    if (running is not True or confirmed is not True or current is not True
            or type(objective) is not str or objective != 'max_coverage'):
        return end('UNKNOWN')
    try:
        require(type(checks) is dict and 1 <= len(checks) <= 12
                and type(variants) is dict and 1 <= len(variants) <= 64
                and all(type(v) is dict for v in variants.values())
                and type(costs) is dict and costs.keys() == checks.keys()
                and all(map(natural, costs.values()))
                and natural(budget) and natural(reserve)
                and type(required) is frozenset and required <= variants.keys())
        ref = mutate(checks, variants)
        if budget < reserve:
            return end('BLOCK')
        detected = {k:{v for v,row in variants.items() if row[k] != oracle}
                    for k,oracle in checks.items()}
        known = set(ref['killed'])
        require(set().union(*detected.values()) == known)
        available = budget-reserve
        best = None
        for n in range(len(checks)+1):
            for group in combinations(sorted(checks),n):
                cost = sum(costs[k] for k in group)
                if cost > available:
                    continue
                cover = set().union(*(detected[k] for k in group))
                rank = (-len(required & cover),-len(cover),cost,n,group)
                if best is None or rank < best[0]:
                    best = (rank,group,cover,cost)
        _,group,cover,cost = best
        missing = required-cover
        reference_cost = sum(costs[k] for k in ref['minimal'])
        return end('INCOMPLETE_CRITICAL' if missing else 'DEV_DESIGN',
                   selected=group, cost=cost, predicted_cover=sorted(cover),
                   critical_missing=sorted(missing), not_selected=sorted(known-cover),
                   unresolved=ref['unresolved'], reference=ref['minimal'],
                   reference_cost=reference_cost, reference_fits=reference_cost<=available)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return end('UNKNOWN')
