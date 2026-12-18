"""Reference tree for the finite two-observation DEV certificate (not a tool).

Minimize the worst total cost only among trees that settle every possible
branch. Unknown signals keep the world on both branches. There is no model,
document, probability, authority or operational estimate here.
"""
from functools import lru_cache


def _integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi


def best_two_read_certificate(labels, offers, *, budget, reserve, depth=2):
    """Return all equally cheapest first offers and a unanimous direct answer."""
    if (type(labels) is not tuple or not 1 <= len(labels) <= 12
            or not all(type(k) is str and 0 < len(k) <= 48 for k in labels)
            or not _integer(budget,2,8) or not _integer(reserve,1,budget-1)
            or not _integer(depth,0,2) or type(offers) is not tuple or len(offers)>6):
        raise ValueError("UNREPRESENTABLE_FINITE_CERTIFICATE")
    for item in offers:
        if (type(item) is not tuple or len(item)!=3 or type(item[0]) is not str
                or not item[0] or len(item[0])>48 or not _integer(item[1],1,8)
                or type(item[2]) is not tuple or len(item[2])!=len(labels)
                or not all(_integer(x,0,1) or type(x) is str and x=="?" for x in item[2])):
            raise ValueError("BAD_OBSERVATION_PARTITION")
    if len({item[0] for item in offers})!=len(offers):
        raise ValueError("DUPLICATE_OBSERVATION")

    @lru_cache(maxsize=None)
    def visit(worlds, available, balance, steps):
        choices={labels[w] for w in worlds}
        if len(choices)==1:
            return 0,next(iter(choices)),()
        if steps==0:
            return None,None,()
        worst=None
        first=[]
        for i in available:
            ident, fee, signals=offers[i]
            if fee>balance:
                continue
            groups=tuple(tuple(w for w in worlds if signals[w] in (value,"?")) for value in (0,1))
            branches=tuple(visit(ws,tuple(j for j in available if j!=i),balance-fee,steps-1)[0]
                           for ws in groups if ws)
            if any(cost is None for cost in branches):
                continue
            cost=fee+max(branches)
            if worst is None or cost < worst:
                first=[]
                worst=cost
            if cost==worst:
                first.append((fee,ident))
        return worst,None,tuple(k for _,k in sorted(first))

    cost,direct,initial=visit(tuple(range(len(labels))),tuple(range(len(offers))),budget-reserve,depth)
    return {"minimum_worst_cost":cost,"direct_label":direct,"first_offers":initial,
            "state":"PARK" if cost is None else "FINITE_FIXTURE_CERTIFICATE_ONLY","authority_granted":False}
