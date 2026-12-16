"""Differential and independent oracle for full serial portfolio outputs."""
from collections import Counter
from itertools import permutations
from pathlib import Path
from random import Random
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
from fast_portfolio import variant


def example(rng,n):
    names=[chr(ord("A")+i) for i in range(n)]
    rng.shuffle(names)
    rows={}
    start=rng.randint(0,200)
    reserve=rng.randint(0,6)
    dense=rng.randrange(5)==0
    due={}
    for i,k in enumerate(names):
        deps=() if dense else tuple(x for x in names[:i] if rng.randrange(7)==0)
        cost=rng.randint(1,7)
        allowed,fresh,done=(True,True,False) if dense else (
            rng.randrange(11)>0,rng.randrange(12)>0,rng.randrange(6)==0)
        rows[k]=(cost,rng.randint(-6,13),deps,allowed,fresh,done)
        if not dense and rng.randrange(3)==0:
            due[k]=start+rng.randint(-min(4,start),3*n)
    conflicts=[]
    if n>=2 and not dense:
        for _ in range(rng.randrange(4)):
            pair=tuple(rng.sample(names,2))
            if not all(all(rows[k][3:]) for k in pair):
                conflicts.append(pair)
    bonuses=tuple((tuple(rng.sample(names,rng.randint(1,min(4,n)))),rng.randint(-12,15))
                   for _ in range(rng.randint(0,5)))
    must=tuple(rng.sample(names,rng.randint(0,min(2,n)))) if not dense else ()
    return dict(rows=rows,budget=reserve+rng.randint(0,6*n),version="v1",reserve=reserve,
                due=due,required=must,exclusions=tuple(conflicts),benefits=bonuses,start=start)


def independent(config, got):
    config = dict({"benefits": (), "exclusions": (), "required": (), "due": {},
                   "start": 0, "reserve": 0}, **config)
    rows=config["rows"]
    done={k for k,r in rows.items() if all(r[3:])}
    pool=[k for k,r in rows.items() if r[3] and r[4] and not r[5]]
    states=set()
    optimal={}
    for length in range(len(pool)+1):
        for order in permutations(pool,length):
            held=done.copy()
            dt=value=0
            for k in order:
                d,v,parents,*_=rows[k]
                dt+=d
                value+=v
                if not held.issuperset(parents) or dt+config["reserve"]>config["budget"]:
                    break
                if k in config["due"] and config["start"]+dt>config["due"][k]:
                    break
                held.add(k)
                if any(held.issuperset(pair) for pair in config["exclusions"]):
                    break
            else:
                value+=sum(v for group,v in config["benefits"]
                           if held.issuperset(group) and not done.issuperset(group))
                states.add(frozenset(held))
                if held.issuperset(config["required"]):
                    optimal[order]=(value,dt,frozenset(held))
    assert got["states"]==len(states)
    if not optimal:
        assert got["status"]=="INFEASIBLE"
        return
    best=max(v for v,_,_ in optimal.values())
    distinct={s for v,t,s in optimal.values() if v==best}
    duration=min(t for v,t,s in optimal.values() if v==best)
    assert got["status"]=="DEV_ADVICE" and got["value"]==best
    assert optimal[got["plan"]][:2]==(best,duration)
    assert got["tied_subsets"]==len(distinct)
    for k in rows.keys()-done:
        for field,force in (("force_cost",True),("omit_cost",False)):
            values=[v for v,_,s in optimal.values() if (k in s)==force]
            assert got[field][k]==(best-max(values) if values else None)


def run():
    rng=Random(161204)
    modes=("original","ranked","always","hybrid")
    solvers=[variant(name).strategy.portfolio for name in modes]
    counts=Counter(cases=0, ordered_oracle=0, maximum=0)
    for i in range(4128):
        n = rng.randint(1,6 if i<200 else 10) if i<4000 else 14
        config=example(rng,n)
        outputs=[fn(**config) for fn in solvers]
        got=outputs[0]
        if not all(json.dumps(x)==json.dumps(got) for x in outputs):
            raise AssertionError((i,config,outputs))
        if i<200:
            independent(config,got)
            counts["ordered_oracle"]+=1
        counts.update(cases=1,maximum=int(n==14),states=got["states"],
                      signed_joint=int(any(v<0 for _,v in config["benefits"])),
                      due=int(bool(config["due"])),tied=int(got.get("tied_subsets",0)>1),
                      infeasible=int(got["status"]=="INFEASIBLE"))
    return dict(modes=modes,counts=counts,full_output_mismatches=0,synthetic=True)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
