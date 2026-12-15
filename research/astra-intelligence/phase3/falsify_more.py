"""Post-selection falsification. Read only the previous immutable observations."""
from pathlib import Path
import itertools
from time import perf_counter_ns
import sys
import json

sys.path.insert(0,str(Path(__file__).resolve().parent))
from discovery_trial import tasks, estimate, oracle, FLAGS, best_value, require
from pins import source
from astra2.science import mutate, falsifiers


def run():
    report=json.loads(source("8036f704e8825202adab53bd4b7c82e7de066541",
                  "research/astra-intelligence/phase3/evidence/discovery.json",
                  "8f1a72de987d4f6348945e4d8384b84594e76f16"))
    families=report["challenge"]["hypotheses"]
    unresolved={k for k,v in families.items() if not v["failures"]}
    records={}
    tried=0
    def inspect(pairs,cap,mutation):
        nonlocal tried
        tried+=1
        rows=tasks(pairs)
        approx=estimate(rows,cap)
        matches=[name for name in sorted(unresolved) if approx["features"].issuperset(name.split("&"))]
        if not matches:
            return
        ref=oracle(rows,cap)
        require(best_value(rows,cap,cell_limit=1024,**FLAGS)["value"]==ref)
        tests={name:{"sample":True} for name in matches}
        out=falsifiers(tests,{"sample":approx["value"]==ref})
        for name,entry in out.items():
            if entry["contradicted"]:
                records[name]=dict(mutation=mutation,items=pairs,budget=cap,approx=approx["value"],oracle=ref)
                unresolved.remove(name)

    start=perf_counter_ns()
    for entry in families.values():
        small=entry["smallest"]
        if not small:
            continue
        b=small["budget"]
        # The added item cannot enter a feasible plan.
        padded=[*small["items"],[3*b+1,1]]
        require(oracle(tasks(padded),b)==small["reference"])
        inspect(padded,b,"infeasible_padding")
    if unresolved:
        # A pair of middle tasks competes with one attractive task plus a cheap filler.
        for cap in range(4,17,2):
            for w in range(cap//2+1,cap):
                for mid,lead,fill in itertools.product(range(1,13),repeat=3):
                    pairs=[[w,lead],[cap//2,mid],[cap//2,mid],[cap-w,fill]]
                    inspect(pairs,cap,"larger_values")
                    if not unresolved:
                        break
                if not unresolved:
                    break
            if not unresolved:
                break
    cases={json.dumps([r["items"],r["budget"]],separators=(",",":")):r for r in records.values()}
    checks={k:True for k in cases}
    hypotheses={name:{k:not estimate(tasks(r["items"]),r["budget"])["features"].issuperset(name.split("&"))
                      for k,r in cases.items()} for name in records}
    return dict(post_hoc=True,synthetic=True,attempts=tried,witnesses=records,remaining=sorted(unresolved),
                minimal_cover=mutate(checks,hypotheses) if checks else None,
                wall_ns=perf_counter_ns()-start,promotion=False)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
