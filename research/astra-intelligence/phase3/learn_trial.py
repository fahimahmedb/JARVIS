"""Preregistered E03 DEV cases. No access to product traces."""
from pathlib import Path
import itertools
from random import Random
from time import perf_counter_ns
from statistics import median
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(x) for x in (HERE,HERE.parent/"phase2",HERE.parent)]
from astra2.evidence import Episode
from astra3.learning import (
    CONTRACT, estimate, exact_value, learn, validate, digest, evidence_key, portfolio, require,
)


def dataset(seed,name,shift=False):
    rng=Random(seed)
    for i in range(256):
        n=rng.randint(5,9)
        values=[(rng.randint(9,12),rng.randint(9,12)) if shift else
                (rng.randint(1,18),rng.randint(1,25)) for _ in range(n)]
        budget=sum(x for x,_ in values)*rng.randint(22,70)//100
        rows={chr(65+j):(x,y,(),True,True,False) for j,(x,y) in enumerate(values)}
        yield (digest([budget,sorted(values)]),name,rows,budget)


def oracle(rows,budget):
    pairs=[v[:2] for v in rows.values()]
    return max(sum(v for _,v in selection) for k in range(len(rows)+1)
               for selection in itertools.combinations(pairs,k)
               if sum(w for w,_ in selection)<=budget)


def execute(data, learned=None):
    rows_seen=[]
    calls={"approx":0,"general":0,"certified":0,"learned":0}
    errors={k:0 for k in calls}
    regret={k:0 for k in calls}
    durations={k:[] for k in calls}
    for i,(ident,family,rows,budget) in enumerate(data):
        ref=oracle(rows,budget)
        def approx():
            return estimate(rows,budget)
        def general():
            return portfolio(rows,budget,CONTRACT)
        def certified():
            return exact_value(rows,budget,current=True,confirmed=True,running=True)
        def attempt():
            item=approx()
            if item["features"].issuperset(learned["when"]):
                return general()|{"escalated":True}
            return item|{"escalated":False}
        methods=[("approx",approx),("general",general),("certified",certified)]
        if learned:
            methods.append(("learned",attempt))
        observed={}
        for k,fn in methods[i%len(methods):]+methods[:i%len(methods)]:
            tic=perf_counter_ns()
            item=fn()
            durations[k].append(perf_counter_ns()-tic)
            require(sum(rows[x][0] for x in item["plan"])<=budget
                    and sum(rows[x][1] for x in item["plan"])==item["value"]
                    and len(set(item["plan"]))==len(item["plan"]))
            observed[k]=item
            errors[k]+=item["value"]!=ref
            regret[k]+=ref-item["value"]
        require(observed["general"]["value"]==observed["certified"]["value"]==ref)
        calls["general"]+=1
        calls["certified"]+=not observed["certified"]["certificate"]
        if learned:
            calls["learned"]+=observed["learned"]["escalated"]
        rows_seen.append(Episode(ident,family,CONTRACT,observed["approx"]["features"],
                                 observed["approx"]["value"]==ref,True,False,False,False))
    rows_seen=tuple(rows_seen)
    methods={k:dict(exact_calls=calls[k],errors=errors[k],value_loss=regret[k],
                    median_ns=median(ns),total_ns=sum(ns)) for k,ns in durations.items() if ns}
    return rows_seen,dict(inputs=digest(data),episodes=evidence_key(rows_seen),
                         cases=len(rows_seen),methods=methods)


def study():
    train,t=execute(tuple(dataset(34011,"discovery")))
    locked=learn(train)
    require(locked["status"]=="HYPOTHESIS_ONLY")
    parents={e.origin for e in train}
    result=dict(synthetic=True,model=False,plan="0a2bc761586fcaad5c7905ef96b62e5a9be6d945",
                discovery=t,rule={k:v for k,v in locked.items() if k!="discovery"})
    for seed,group in ((34012,"calibration"),(34013,"shift")):
        data=tuple(dataset(seed,group,group=="shift"))
        test,report=execute(data,locked)
        require(not parents.intersection(e.origin for e in test),"duplicate across splits")
        parents.update(e.origin for e in test)
        report["transfer"]=validate(train,locked,test,independent=group=="calibration",frozen=True)
        result[group]=report
    return result


if __name__=="__main__":
    print(json.dumps(study(),indent=2))
