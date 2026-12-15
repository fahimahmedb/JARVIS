"""B/F, only the maximized value and a feasible witness. No action, no scheduling."""
from math import gcd

from astra2.strategy import portfolio, require, natural
from prototypes.feedback import seal
from .learning import CONTRACT


def best_value(rows,budget,*,cell_limit,confirmed,current,running):
    """For independently certified positive, integral, additive tasks.
    cell_limit is a DEV bound in capacity slots, never an allocation request.
    """
    base=dict(execution_authorized=False)
    if running is False:
        return dict(base,status="STOP")
    if running is not True or confirmed is not True or current is not True:
        return dict(base,status="UNKNOWN")
    try:
        require(type(rows) is dict and 1<=len(rows)<=14 and natural(cell_limit) and cell_limit<=4096)
        snapshot=rows.copy()
        scope=seal(snapshot,budget,CONTRACT)
        require(all(v>0 and not parents and active and fresh and not done
                    for _,v,parents,active,fresh,done in snapshot.values()))
        items=sorted((k,d,v) for k,(d,v,*_) in snapshot.items() if d<=budget)
        quantum=gcd(*(d for _,d,_ in items)) or 1
        limit=min(budget,sum(d for _,d,_ in items))//quantum
        if limit+1>cell_limit:
            exact=portfolio(snapshot,budget,CONTRACT)
            return dict(base,status="VALUE_ONLY",scope=scope,method="general",
                        value=exact["value"],plan=exact["plan"])
        # Descending capacities ensure that each item appears at most once.
        # Masks are values, not mutable parent pointers to future cells.
        score=[0]*(limit+1)
        trace=[0]*(limit+1)
        for i,(_,duration,value) in enumerate(items):
            cost=duration//quantum
            for j in range(limit,cost-1,-1):
                alt=score[j-cost]+value
                if alt>score[j]:
                    score[j],trace[j]=alt, trace[j-cost] | (1<<i)
        plan=tuple(key for i,(key,_,_) in enumerate(items) if trace[-1] & (1<<i))
        require(sum(snapshot[k][0] for k in plan)<=budget
                and sum(snapshot[k][1] for k in plan)==score[-1])
        return dict(base,status="VALUE_ONLY",scope=scope,method="capacity",
                    value=score[-1],plan=plan)
    except (ValueError,TypeError,AttributeError,IndexError,KeyError,OverflowError):
        return dict(base,status="UNKNOWN")
