"""E03/E04, small deterministic value tasks only. No model or memory writes."""
from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
import json
from math import comb

from astra2.evidence import derive, transfer
from astra2.strategy import natural, portfolio, require
from prototypes.feedback import seal

CONTRACT="independent-positive-integer-value-v1"
VOCAB=frozenset({"disagree","equal","slack","fills","tight","loose","single",
                 "several","expensive","small_items","tie_ratio","no_tie","close","spread"})


def digest(value):
    return sha256(json.dumps(value,ensure_ascii=True,sort_keys=True,
                             separators=(",",":"),allow_nan=False).encode()).hexdigest()


def estimate(rows, budget):
    """Primal witnesses and upper bound in exact integer arithmetic."""
    require(type(rows) is dict and 1<=len(rows)<=14)
    rows=rows.copy()
    identity=seal(rows,budget,CONTRACT)
    require(all(v>0 and not parents and active and fresh and not done
                for _,v,parents,active,fresh,done in rows.values()))
    weights={k:r[0] for k,r in rows.items()}
    benefits={k:r[1] for k,r in rows.items()}
    ratios={k:Fraction(benefits[k],weights[k]) for k in rows}
    keys=[k for k in rows if weights[k]<=budget]
    density=sorted(keys,key=lambda k:(-ratios[k],weights[k],k))
    value=sorted(keys,key=lambda k:(-benefits[k],weights[k],k))

    def greedy(order):
        plan=[]
        left=budget
        score=0
        for k in order:
            if weights[k]<=left:
                plan.append(k)
                score+=benefits[k]
                left-=weights[k]
        return score,tuple(sorted(plan)),left

    by_value,by_density=greedy(value),greedy(density)
    best=max((by_value,by_density,greedy(value[:1])),key=lambda r:(r[0],r[2],r[1]))
    # Fractional relaxation. Remove only items individually infeasible.
    remaining=budget
    upper=0
    for k in density:
        if weights[k]>remaining:
            upper+=remaining*benefits[k]//weights[k]
            break
        remaining-=weights[k]
        upper+=benefits[k]
    require(best[0]<=upper)
    features=frozenset(("disagree" if by_value[1]!=by_density[1] else "equal",
                        "slack" if best[2] else "fills",
                        "tight" if 3*budget<=sum(weights.values()) else "loose",
                        "single" if len(best[1])<=1 else "several",
                        "expensive" if 2*max(weights.values())>budget else "small_items",
                        "tie_ratio" if len(set(ratios.values()))<len(ratios) else "no_tie",
                        "close" if max(benefits.values())<=2*min(benefits.values()) else "spread"))
    return dict(plan=best[1],value=best[0],upper=upper,scope=identity,features=features)


def exact_value(rows, budget, *, current, confirmed, running):
    """Return one maximizing witness only. Never for dependencies, prices or deadlines."""
    out=dict(execution_authorized=False)
    if running is False:
        return dict(out,status="STOP")
    if running is not True or current is not True or confirmed is not True:
        return dict(out,status="UNKNOWN")
    try:
        require(type(rows) is dict)
        rows=rows.copy()
        cheap=estimate(rows,budget)
        certified=cheap["upper"]==cheap["value"]
        best=cheap if certified else portfolio(rows,budget,CONTRACT)
        require(best["scope"]==cheap["scope"] and cheap["value"]<=best["value"]<=cheap["upper"])
        return dict(out,status="VALUE_ONLY",scope=cheap["scope"],plan=best["plan"],
                    value=best["value"],upper=cheap["upper"],certificate=certified)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return dict(out,status="UNKNOWN")


def evidence_key(rows):
    return digest([asdict(e) | {"features":sorted(e.features)} for e in rows])


def learn(rows):
    discovery=derive(rows,CONTRACT,VOCAB)
    usable=sum(e.contract==CONTRACT and not e.human_hint and not e.exposed for e in rows)
    eligible=[(-len(r["wins"]),r["support"],r["when"],i)
              for i,r in enumerate(discovery["candidates"]) if 2*r["support"]<=usable]
    if not eligible:
        return dict(status="NO_RULE",promotion=False)
    _,_,when,index=min(eligible)
    seal_id=digest([CONTRACT,evidence_key(rows),when])
    return dict(status="HYPOTHESIS_ONLY",discovery=discovery,index=index,when=when,
                pin=seal_id,promotion=False)


def tail(n, errors, tolerance):
    """Exact lower tail for H0: error probability >= tolerance. Independent fixed cases."""
    require(natural(n) and 0<n<=512 and natural(errors) and errors<=n
            and type(tolerance) is Fraction and 0<tolerance<1)
    a,b=tolerance.numerator,tolerance.denominator
    return Fraction(sum(comb(n,k)*a**k*(b-a)**(n-k) for k in range(errors+1)),b**n)


def validate(train,locked,holdout,*,independent,frozen):
    require(type(locked) is dict and locked.get("status")=="HYPOTHESIS_ONLY")
    require(learn(train)==locked,"unfrozen discovery")
    metrics=transfer(locked["discovery"],locked["index"],holdout)
    avoided=[e for e in holdout if not e.features.issuperset(locked["when"])]
    errors=sum(not e.baseline or e.critical for e in avoided)
    eligible=bool(avoided) and independent is True and frozen is True and not metrics["critical"]
    p=tail(len(avoided),errors,Fraction(1,20)) if eligible else None
    return dict(**metrics,avoided=len(avoided),unsafe_skips=errors,
                conditional_p=float(p) if p is not None else None,
                status="VETO" if metrics["critical"] or metrics["losses"] else
                       "DESCRIPTIVE" if p is None else
                       "BELOW_5PCT_ON_ASSUMPTIONS" if p<=Fraction(1,20) else "NOT_ESTABLISHED")
