"""DEV only: exact value witness for large capacity, bounded half-subsets."""
from bisect import bisect_right
from math import gcd
from astra2.strategy import require,natural
from astra3.value import best_value
from astra3.learning import CONTRACT
from prototypes.feedback import seal


def sparse_value(rows,budget,*,cell_limit,subset_limit,confirmed,current,running):
    """Strict positive independent additive tasks, no marginal losses or scheduling.
    subset_limit bounds generated half-subset states, not a byte or time quota.
    Reuse existing capacity path and general fallback when not selected here.
    """
    base=dict(execution_authorized=False)
    if running is False: return dict(base,status='STOP')
    if running is not True or confirmed is not True or current is not True:
        return dict(base,status='UNKNOWN')
    try:
        require(type(rows) is dict and 1<=len(rows)<=14 and natural(cell_limit) and cell_limit<=4096
                and natural(subset_limit) and subset_limit<=256)
        snapshot=rows.copy(); scope=seal(snapshot,budget,CONTRACT)
        require(all(v>0 and not parents and active and fresh and not done
                    for _,v,parents,active,fresh,done in snapshot.values()))
        items=sorted((k,d,v) for k,(d,v,*_) in snapshot.items() if d<=budget)
        quantum=gcd(*(d for _,d,_ in items)) or 1
        limit=min(budget,sum(d for _,d,_ in items))//quantum
        half=len(items)//2
        bound=(1<<half)+(1<<(len(items)-half))
        if limit+1<=cell_limit or bound>subset_limit:
            return best_value(snapshot,budget,cell_limit=cell_limit,confirmed=confirmed,current=current,running=running)
        def subsets(group):
            result=[(0,0,())]
            for k,d,v in group:
                result += [(w+d,s+v,p+(k,)) for w,s,p in result if w+d<=budget]
            return result
        left=subsets(items[:half]); right=sorted(subsets(items[half:]))
        require(len(left)+len(right)<=bound)
        weights=[]; prefix=[]; best=None
        for w,v,p in right:
            rank=(-v,w,p)
            if best is None or rank<best: best=rank
            weights.append(w); prefix.append(best)
        answer=None
        for w,v,p in left:
            j=bisect_right(weights,budget-w)-1
            if j<0: continue
            neg,rw,rp=prefix[j]
            rank=(neg-v,w+rw,p+rp)
            if answer is None or rank<answer: answer=rank
        neg,weight,plan=answer
        require(len(set(plan))==len(plan) and sum(snapshot[k][0] for k in plan)==weight<=budget
                and sum(snapshot[k][1] for k in plan)==-neg)
        return dict(base,status='VALUE_ONLY',scope=scope,method='half_subsets',value=-neg,plan=plan)
    except (ValueError,TypeError,AttributeError,IndexError,KeyError,OverflowError):
        return dict(base,status='UNKNOWN')
