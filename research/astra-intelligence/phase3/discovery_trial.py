"""Find small counterexamples, no model, acquisition or changes to the selector."""
from pathlib import Path
import itertools
from random import Random
from time import perf_counter_ns,process_time_ns
from statistics import median
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from learn_trial import dataset, estimate, exact_value, portfolio, require, oracle, CONTRACT, digest
from astra2.science import falsifiers
from astra3.value import best_value

FLAGS=dict(confirmed=True,current=True,running=True)


def propose(data, placebo=False):
    """Mine syntactic conditions only, excluding the independent certificate."""
    observations=[]
    for _,_,rows,budget in data:
        out=estimate(rows,budget)
        if out["value"]!=out["upper"]:
            observations.append((out["features"],out["value"]==oracle(rows,budget)))
    features=sorted(set.union(set(),*(x for x,_ in observations)))
    labels=[y for _,y in observations]
    if placebo:
        labels=labels[1:]+labels[:1]
    result={}
    for width in (1,2):
        for group in itertools.combinations(features,width):
            hits=[label for (x,_),label in zip(observations,labels) if x.issuperset(group)]
            if len(hits)>=2 and all(hits) and not any(set(g)<=set(group) for g in result):
                result[group]=len(hits)
    return result


def examples():
    items=tuple(itertools.product(range(1,5),repeat=2))
    for n in range(2,5):
        cases=list(itertools.combinations_with_replacement(items,n))
        for budget in range(1,4*n+1):
            for pairs in cases:
                if budget<=sum(d for d,_ in pairs):
                    yield pairs,budget


def tasks(pairs):
    return {chr(65+i):(w,v,(),True,True,False) for i,(w,v) in enumerate(pairs)}


def challenge():
    seeds=tuple(dataset(34011,"discovery"))
    real,control=propose(seeds),propose(seeds,True)
    hypotheses=sorted(real.keys()|control.keys())
    witness={group:dict(support=real.get(group),control=control.get(group),
                        tested=0,failures=0,smallest=None) for group in hypotheses}
    observed=[]
    comparisons=blocked=covered=errors=0
    def flush():
        outcomes={str(i):row[-1] for i,row in enumerate(observed)}
        predictions={"&".join(group):{str(i):True for i,row in enumerate(observed)
                                     if row[2].issuperset(group)} for group in hypotheses}
        predictions={k:v for k,v in predictions.items() if v}
        if predictions:
            report=falsifiers(predictions,outcomes)
            for k,info in report.items():
                entry=witness[tuple(k.split("&"))]
                entry["tested"]+=info["tested"]
                entry["failures"]+=len(info["contradicted"])
                if info["contradicted"] and entry["smallest"] is None:
                    case=observed[min(map(int,info["contradicted"]))]
                    entry["smallest"]=dict(items=case[0],budget=case[1],greedy=case[3],reference=case[4])
        observed.clear()

    for pairs,budget in examples():
        rows=tasks(pairs)
        approx=estimate(rows,budget)
        ref=oracle(rows,budget)
        current=best_value(rows,budget,cell_limit=1024,**FLAGS)
        comparisons+=1
        if current["status"]!="VALUE_ONLY":
            blocked+=1
        else:
            errors+=current["value"]!=ref
        require(approx["upper"]>=ref>=approx["value"])
        if approx["upper"]==approx["value"]:
            covered+=1
            continue
        observed.append((pairs,budget,approx["features"],approx["value"],ref,approx["value"]==ref))
        if len(observed)==512:
            flush()
    flush()
    require(blocked==0 and errors==0)
    return dict(train=digest(seeds),examined=comparisons,certificates=covered,
                specialized_errors=errors,refusals=blocked,
                hypotheses={"&".join(k):v for k,v in witness.items()})


def benchmark(n):
    rng=Random(35000+n)
    records=[]
    for i in range(120):
        pairs=[(rng.randint(1,18),rng.randint(1,25)) for _ in range(n)]
        rows=tasks(pairs)
        budget=sum(x for x,_ in pairs)//(2+i%2)
        ref=oracle(rows,budget)
        methods=[("general",lambda:portfolio(rows,budget,CONTRACT)),
                 ("certificate",lambda:exact_value(rows,budget,**FLAGS)),
                 ("capacity",lambda:best_value(rows,budget,cell_limit=1024,**FLAGS))]
        record={}
        order=methods[i%3:]+methods[:i%3]
        for k,fn in (order if i%2 else order[::-1]):
            start=perf_counter_ns()
            item=fn()
            record[k]=perf_counter_ns()-start
            require(item["value"]==ref and sum(rows[x][0] for x in item["plan"])<=budget
                    and sum(rows[x][1] for x in item["plan"])==ref and not item["execution_authorized"])
        records.append(record)
    return dict(n=n,median_ns={k:median(r[k] for r in records) for k in records[0]},
                faster_than_general=sum(r["capacity"]<r["general"] for r in records),
                faster_than_certificate=sum(r["capacity"]<r["certificate"] for r in records),
                wall_ns=records)


if __name__=="__main__":
    start, cpu=perf_counter_ns(),process_time_ns()
    report=challenge()
    result=dict(synthetic=True,model=False,qualification="UNKNOWN",promotion=False,challenge=report,
                wall_ns=perf_counter_ns()-start,cpu_ns=process_time_ns()-cpu,
                timings=[benchmark(n) for n in (5,9,12)])
    print(json.dumps(result,indent=2))
