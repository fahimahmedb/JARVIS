"""One-sided optimality certificate for Astra's private D01 evaluator only.
The model must never see the numeric reference, a proof or a competing plan.
"""
from graphlib import TopologicalSorter
from math import gcd

from astra2.strategy import require
from astra3.learning import CONTRACT
from astra3.value import best_value
from prototypes.feedback import seal


def _relax(rows, budget):
    # Removing dependencies and nonpositive increments can only raise the optimum.
    free = {k:(d,v,(),True,True,False) for k,(d,v,_,a,f,done) in rows.items()
            if a and f and not done and d<=budget and v>0}
    if not free:
        return 0,()
    costs = [r[0] for r in free.values()]
    cells = 1 + min(budget,sum(costs))//gcd(*costs)
    # best_value's general fallback would invoke the very solver being checked.
    if cells > 4096:
        return None
    answer = best_value(free,budget,cell_limit=4096,confirmed=True,current=True,running=True)
    require(answer["status"]=="VALUE_ONLY" and answer["method"]=="capacity"
            and answer["execution_authorized"] is False
            and answer["scope"]==seal(free,budget,CONTRACT))
    return answer["value"],answer["plan"]


def _attain(rows, budget, value, proposed):
    # Try one witness. A failed lift is inconclusive, never evidence of a bad answer.
    acquired = {k for k,r in rows.items() if all(r[3:])}
    reached = acquired.copy()
    work = list(proposed)
    while work:
        k=work.pop()
        if k not in reached:
            reached.add(k)
            work.extend(rows[k][2])
    todo=reached-acquired
    order=TopologicalSorter({k:tuple(p for p in rows[k][2] if p in todo)
                             for k in sorted(todo)}).static_order()
    earned=used=0
    for k in order:
        d,v,parents,allowed,fresh,done=rows[k]
        if done or not allowed or not fresh or not acquired.issuperset(parents):
            return False
        used+=d
        earned+=v
        acquired.add(k)
    return earned==value and used<=budget


def certify(rows, budget, version, *, expected, fixed_additive, current, running):
    """No proposal, solver result, hidden label or callback is accepted as input.
    Scope and representation must already be attested by the controller.
    """
    base=dict(execution_authorized=False,promotion=False,reference=None)
    if running is False:
        return dict(base,status="STOP")
    if not (running is True and current is True and fixed_additive is True):
        return dict(base,status="UNKNOWN")
    try:
        require(type(rows) is dict and 1<=len(rows)<=14)
        snapshot=rows.copy()
        identity=seal(snapshot,budget,version)
        require(type(expected) is str and identity==expected)
        bound=_relax(snapshot,budget)
        if bound is None:
            return dict(base,status="NEED_ORACLE",reason="CAPACITY")
        value,witness=bound
        if not _attain(snapshot,budget,value,witness):
            return dict(base,status="NEED_ORACLE",reason="NO_MATCHING_WITNESS")
        return dict(base,status="DEV_REFERENCE",reference=(identity,value))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return dict(base,status="UNKNOWN")
