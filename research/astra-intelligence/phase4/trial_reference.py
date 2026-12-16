"""DEV. Compare a lifted capacity witness with a separate subset reference."""
from collections import Counter
import json
from pathlib import Path
from random import Random
from statistics import median
import sys
from time import perf_counter_ns
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
sys.path.insert(0,str(lab.II/"tests"))
from astra4.reference import certify
from astra3.value import best_value
from prototypes.feedback import seal
from subsets import exact


def checked(rows,budget,version="v1"):
    return certify(rows,budget,version,expected=seal(rows,budget,version),
                   running=True,current=True,fixed_additive=True)


def samples():
    rng=Random(161205)
    counts=Counter(cases=0,certified=0,unsupported=0,false_certificates=0)
    for i in range(1200):
        names=list("ABCDEFGHI"[:rng.randint(1,9)])
        rng.shuffle(names)
        rows={}
        for j,k in enumerate(names):
            deps=tuple(x for x in names[:j] if rng.randrange(4)==0)
            rows[k]=(rng.randint(1,8),rng.randint(-5,12),deps,rng.randrange(9)>0,
                     rng.randrange(11)>0,rng.randrange(9)==0)
        budget=rng.randrange(4*len(names)+1)
        optimum=max(exact(rows,budget,{},(),(),()).values())
        result=checked(rows,budget)
        assert not result["execution_authorized"] and not result["promotion"]
        proved=result["status"]=="DEV_REFERENCE"
        graph=any(r[2] for r in rows.values())
        if proved:
            assert result["reference"]==(seal(rows,budget,"v1"),optimum)
        else:
            assert result["status"]=="NEED_ORACLE" and result["reference"] is None
        counts.update(cases=1,certified=int(proved),unsupported=int(not proved),
                      certified_positive=int(proved and optimum>0),graph=int(graph),
                      graph_positive_proved=int(proved and graph and optimum>0))
    return counts


def profiles():
    rows={chr(65+i):(1,i+1,(),True,True,False) for i in range(14)}
    graph=dict(rows,N=(1,14,("M",),True,True,False))
    blocked=dict(rows,N=(1,14,("A",),True,True,False))
    summary={}
    for name,panel in (("dense",rows),("dependency",graph),("blocked",blocked)):
        costs=[]
        for _ in range(3):
            start=perf_counter_ns()
            answer=max(exact(panel,9,{},(),(),()).values())
            costs.append(perf_counter_ns()-start)
        cheap=[]
        direct=[]
        for _ in range(51):
            t=perf_counter_ns()
            decision=checked(panel,9,"D01-dense-v1")
            cheap.append(perf_counter_ns()-t)
            if name=="dense":
                t=perf_counter_ns()
                strong=best_value(panel,9,cell_limit=4096,current=True,running=True,confirmed=True)
                direct.append(perf_counter_ns()-t)
                assert strong["value"]==answer
        if name=="blocked":
            assert decision["status"]=="NEED_ORACLE"
        else:
            assert decision["reference"][1]==answer
        summary[name]=dict(result=decision["status"],oracle_ns=median(costs),
                           certificate_ns=median(cheap),direct_ns=median(direct) if direct else None)
    return summary


if __name__=="__main__":
    with patch("astra3.value.portfolio",side_effect=AssertionError("circular check")):
        print(json.dumps(dict(synthetic=True,comparison=samples(),profiles=profiles()),indent=2))
