"""Small exhaustive overlap graphs and fixed decision fixtures, no agents dispatched."""
from pathlib import Path
from itertools import product,combinations
import sys
import json
from time import perf_counter_ns
from statistics import median

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(x) for x in (HERE,HERE/"tests",HERE.parent/"phase2",HERE.parent)]
from test_team import Claim, corroborate, fixture, choose, reconcile


def run():
    base_false=misses=false=correct=0
    elapsed=[]
    groups=[frozenset(c) for width in range(1,4) for c in combinations("xyz",width)]
    claims=tuple(Claim("k","value",name,"v",True,8,name) for name in "ABCD")
    versions=dict.fromkeys("ABCD","v")
    for bases in product(groups,repeat=4):
        for minimum in (2,3):
            # Independent test: compare summed sizes with union size.
            truth=any(sum(map(len,c))==len(set.union(set(),*c)) for c in combinations(bases,minimum))
            raw=reconcile("k",claims,versions,1,minimum)
            base_false+=not truth and raw["status"]=="SUPPORTED"
            start=perf_counter_ns()
            checked=corroborate("k",claims,versions,now=1,minimum=minimum,roots=dict(zip("ABCD",bases)),
                                verified=frozenset("ABCD"))
            elapsed.append(perf_counter_ns()-start)
            ok=checked["status"]=="SUPPORTED"
            misses+=truth and not ok
            false+=not truth and ok
            correct+=truth
    if misses or false:
        raise AssertionError((misses,false))
    scenarios={}
    for name,args in [("team",fixture()), ("sparse",fixture(3)),
                      ("expensive",fixture()|dict(handoff=(7,1,1)))]:
        ns=[]
        for _ in range(50):
            tic=perf_counter_ns()
            out=choose(**args)
            ns.append(perf_counter_ns()-tic)
        scenarios[name]=dict(median_ns=median(ns),result=out)
    return dict(synthetic=True, graphs=len(groups)**4,decisions=len(elapsed),supported=correct,
                excess_if_assume_distinct_labels=base_false, false_support=false,
                false_refusal=misses,median_ns=median(elapsed),scenarios=scenarios)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
