"""DEV: preserve non-substitutable witnesses before optional mutation design."""
from astra2.science import mutate
from astra2.strategy import natural, require
from refutation_budget import budgeted_mutations


def design(checks, variants, costs, *, budget, reserve, required, mandatory,
           objective, confirmed, current, running):
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra):
        return dict(base, status=status, **extra)
    if running is False:
        return end('STOP')
    if running is not True or confirmed is not True or current is not True or objective != 'max_coverage':
        return end('UNKNOWN')
    try:
        require(type(checks) is dict and type(variants) is dict
                and type(costs) is dict and costs.keys() == checks.keys()
                and all(type(v) is dict for v in variants.values())
                and all(map(natural, costs.values())) and natural(budget) and natural(reserve)
                and type(mandatory) is frozenset and mandatory <= checks.keys()
                and type(required) is frozenset and required <= variants.keys())
        ref = mutate(checks, variants)
        fixed = sum(costs[k] for k in mandatory)
        if fixed + reserve > budget:
            return end('BLOCK', mandatory=sorted(mandatory), mandatory_cost=fixed)
        covered = {v for v,row in variants.items() if any(row[k] != checks[k] for k in mandatory)}
        remaining = {k:val for k,val in checks.items() if k not in mandatory}
        pending = {v:{k:row[k] for k in remaining} for v,row in variants.items() if v not in covered}
        optional = ()
        if remaining and pending:
            result = budgeted_mutations(remaining, pending, {k:costs[k] for k in remaining},
                       budget=budget-fixed, reserve=reserve, required=required-covered,
                       objective=objective, confirmed=confirmed, current=current, running=running)
            require(result['status'] in ('DEV_DESIGN','INCOMPLETE_CRITICAL'))
            optional = result['selected']
        chosen = tuple(sorted(mandatory | set(optional)))
        hit = {v for v,row in variants.items() if any(row[k] != checks[k] for k in chosen)}
        missing = required-hit
        return end('INCOMPLETE_CRITICAL' if missing else 'DEV_DESIGN', selected=chosen,
                   mandatory=sorted(mandatory), cost=sum(costs[k] for k in chosen),
                   predicted_cover=sorted(hit), critical_missing=sorted(missing),
                   unresolved=ref['unresolved'], not_selected=sorted(set(ref['killed'])-hit))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return end('UNKNOWN')
