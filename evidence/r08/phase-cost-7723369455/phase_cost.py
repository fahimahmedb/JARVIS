"""DEV: project attested shared phase requirements into additive residual costs."""
from astra2.evaluation import apportion
from astra2.strategy import natural, require


def project_costs(exclusive, phases, mandatory, *, budget, reserve, unit,
                  attested, confirmed, current, running):
    """Phase cost applies once if ANY beneficiary is selected. Integer ns only.
    Caller independently attests exclusive costs, phase identity, and requirements.
    An ex-post apportionment is NOT a marginal cost model.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra):
        return dict(base, status=status, **extra)
    if running is False:
        return end('STOP')
    if running is not True or confirmed is not True or current is not True or attested is not True:
        return end('UNKNOWN')
    try:
        require(type(unit) is str and unit=='ns' and natural(budget) and natural(reserve)
                and type(exclusive) is dict and 1 <= len(exclusive) <= 12
                and all(map(natural,exclusive.values())) and type(phases) is dict and len(phases)<=64
                and type(mandatory) is frozenset and mandatory <= exclusive.keys()
                and all(type(v) is tuple and len(v)==2 and natural(v[0]) for v in phases.values()))
        full = apportion(exclusive, phases)  # validate all IDs and conserve full-set total only
        costs = exclusive.copy()
        fixed, nonlinear = 0, []
        for name,(cost,users) in phases.items():
            if mandatory.intersection(users):
                fixed += cost
            elif len(users)==1:
                costs[users[0]] += cost
            elif cost:
                nonlinear.append(name)
        minimum = reserve + fixed + sum(exclusive[k] for k in mandatory)
        if minimum > budget:
            return end('BLOCK', minimum_ns=minimum)
        if nonlinear:
            return end('PARK_NONADDITIVE', phases=sorted(nonlinear))
        require(all(map(natural,costs.values())) and natural(reserve+fixed)
                and fixed+sum(costs.values())==sum(full.values()))
        return end('DEV_ADDITIVE_COSTS', costs=costs, reserve=reserve+fixed,
                   fixed_ns=fixed, original_reserve=reserve, full_ns=sum(full.values()))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return end('UNKNOWN')
