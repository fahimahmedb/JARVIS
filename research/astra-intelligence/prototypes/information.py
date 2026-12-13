"""Two observations at most, robust utility over finite scenarios, no probability.
Pure adviser only. Inputs come from endorsed scenario tables, never from a model.
A signal is (tuple of 0,1 or '?' per world, cost). '?' admits either outcome.
Costs and budget are integers in the same fictional units as utility. The reserve
remains unavailable. This is not a wall-clock, permission or euro budget."""
from functools import lru_cache

def advise(values, signals, budget, reserve, *, confirmed, current, running,
           objective, depth=2):
    def result(status, **kw):
        return dict(status=status, execution_authorized=False, **kw)
    if running is False:
        return result("STOP")
    if running is not True or confirmed is not True or current is not True:
        return result("UNKNOWN")
    if objective != "maximin" or type(objective) is not str:
        return result("UNKNOWN")
    def nat(x):
        return type(x) is int and 0 <= x <= 10**9
    def bounded(x, n):
        return type(x) is tuple and 1 <= len(x) <= n
    if not (nat(budget) and nat(reserve) and nat(depth) and depth<=2
            and bounded(values,12) and bounded(values[0],12)
            and type(signals) is tuple and len(signals)<=6):
        return result("UNKNOWN")
    n=len(values[0])
    if not all(type(v) is tuple and len(v)==n and
               all(type(u) is int and abs(u)<=10**9 for u in v) for v in values):
        return result("UNKNOWN")
    for item in signals:
        if not (type(item) is tuple and len(item)==2 and nat(item[1])
                and type(item[0]) is tuple and len(item[0])==n and
                all((type(s) is int and s in (0,1)) or
                    (type(s) is str and s=='?') for s in item[0])):
            return result("UNKNOWN")
    if budget < reserve:
        return result("BLOCK")
    # Independent uncertainty within each world: no unmodelled joint constraint.
    @lru_cache(None)
    def visit(worlds, available, remaining, levels):
        direct = tuple(min(v[w] for w in worlds) for v in values)
        best = max(direct)
        choices = [('direct',i) for i,x in enumerate(direct) if x==best]
        # With perfect state information no decision rule can exceed this bound.
        ceiling = min(max(v[w] for v in values) for w in worlds)
        reads=[]
        if levels:
            for j in available:
                codes,cost=signals[j]
                if cost>remaining or ceiling-cost<max(direct):
                    continue
                groups=[]
                for obs in (0,1):
                    ws=tuple(w for w in worlds if codes[w] in (obs,'?'))
                    if not ws:
                        continue
                    sub=visit(ws,tuple(k for k in available if k!=j),
                              remaining-cost,levels-1)
                    groups.append((obs,sub))
                value=min(child['guarantee'] for _,child in groups)-cost
                reads.append((j,value,tuple(groups)))
                if value>best:
                    best=value
                    choices=[]
                if value==best:
                    choices.append(('observe',j))
        return dict(direct=max(direct),ceiling=ceiling,guarantee=best,
                    optima=tuple(choices),branches=tuple(r for r in reads if r[1]==best))
    root=visit(tuple(range(n)),tuple(range(len(signals))),budget-reserve,depth)
    states=visit.cache_info().currsize
    visit.cache_clear()
    return result("DEV_ADVICE", **root, nodes=states,
                  improvement=root['guarantee']-root['direct'])

def screen(values,signals,budget,reserve,**flags):
    """Choose computation depth for the *value* only; not all tied policies.
    Bound each second step by perfect world knowledge minus its cheapest fee.
    If no strict gain can remain, keep the short policy and mark ties unsearched.
    No external observation or generation is performed.
    """
    base=advise(values,signals,budget,reserve,depth=1,**flags)
    if base['status']!='DEV_ADVICE':
        return base
    balance=budget-reserve
    for i,(signal,cost) in enumerate(signals):
        fees=[fee for j,(_,fee) in enumerate(signals) if i!=j and cost+fee<=balance]
        if not fees or base['ceiling']-cost<=base['guarantee']:
            continue
        potential=[]
        for obs in (0,1):
            ws=[w for w,s in enumerate(signal) if s in (obs,'?')]
            if ws:
                no_more=max(min(v[w] for w in ws) for v in values)
                perfect=min(max(v[w] for v in values) for w in ws)
                potential.append(max(no_more,perfect-min(fees)))
        if min(potential)-cost>base['guarantee']:
            return dict(advise(values,signals,budget,reserve,depth=2,**flags),
                        depth_evaluated=2,unsearched_ties=False,first_pass_nodes=base['nodes'])
    return dict(base,depth_evaluated=1,unsearched_ties=True,first_pass_nodes=0)
