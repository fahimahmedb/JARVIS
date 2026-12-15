"""Time the postprocessing, not the graph reader or external attestations."""
from pathlib import Path
import sys
import json
from time import perf_counter_ns
from statistics import median

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(x) for x in (HERE,HERE/"tests",HERE.parent/"phase2",HERE.parent)]
from test_direction import history, measure, consumer, pair, board, native, facts, revise, TRUTH


def run():
    graph,ddl,compare,_=consumer()
    pairs=[]
    for f in pair():
        with board(f,ddl) as (conn,_):
            report=native.review(conn,graph,f,expected=native.fingerprint(f),attest=lambda x:x,evidence={})
            pairs.append((f,report))
    reads=history()
    result={}
    for name,fn in [("goal",lambda:revise(*pairs,compare=compare,**facts())),
                    ("risk",lambda:measure(reads))]:
        ns=[]
        expected=fn()
        if expected["status"] not in ("CONDITIONAL_ONLY","DESCRIPTIVE"):
            raise ValueError(expected)
        for _ in range(64):
            start=perf_counter_ns()
            actual=fn()
            ns.append(perf_counter_ns()-start)
            if actual!=expected:
                raise ValueError(name)
        result[name]=dict(median_ns=median(ns),wall_ns=ns,output=expected)
    result["pre_revelation"]=measure(reads,{},7)
    result["partial"]=measure(reads,{"real":TRUTH["real"]},8)
    return dict(synthetic=True,model=False,**result)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
