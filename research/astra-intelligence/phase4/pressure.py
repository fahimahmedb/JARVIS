"""Exploratory pressure tests distinct from the M03 WAL profiles."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import gc
import json
import sys
import tracemalloc

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
from fast_portfolio import variant

MODES=("ranked","first","always","hybrid")


def profiles():
    keys="ABCDEFGHIJKLMN"
    original={k:(1,1,(),True,True,False) for k in keys}
    def problem(rows=original,budget=7,**kw):
        return dict(rows=rows,budget=budget,version="pressure",**kw)
    yield "3432_ties",problem()
    yield "fan",problem({k:(1,i,("A",) if i else (),True,True,False)
                         for i,k in enumerate(keys)},10)
    yield "two_chains",problem({k:(1,i,(keys[i-2],) if i>=2 else (),True,True,False)
                                for i,k in enumerate(keys)},12)
    yield "late",problem(due={k:10+(i%4) for i,k in enumerate(keys)},start=9)
    yield "cross",problem(due={k:(i%4)+1 for i,k in enumerate(keys)},
                          exclusions=tuple(zip(keys[:7],keys[7:])))
    yield "signed",problem({k:(1,(-1)**i*(10**9-i),(),True,True,False)
                            for i,k in enumerate(keys)},12,
                           benefits=tuple(((k,keys[-1]),-10**9) for k in keys[:-1]))
    yield "giant_clock",problem({k:(10**8+i,7-i,(),True,True,False)
                                 for i,k in enumerate(keys)},10**9,reserve=3)
    yield "narrow",problem(budget=1)
    yield "empty",problem(budget=0)
    yield "committed",problem({k:(1,1,(),True,True,i%3==0)
                               for i,k in enumerate(keys)},4,required=("C","A"))
    yield "medium",problem(dict(list(original.items())[:8]),5)
    yield "branch",problem({k:(1,i,(keys[0],) if i>8 else (),True,True,False)
                            for i,k in enumerate(keys)},10,benefits=((("B","L"),25),))


def run():
    solve={m:variant(m).strategy.portfolio for m in MODES}
    out={}
    for name,cfg in profiles():
        target=variant("original").strategy.portfolio(**cfg)
        wall={m:[] for m in MODES}
        peaks={m:[] for m in MODES}
        for i in range(10):
            rotated=MODES[i%4:]+MODES[:i%4]
            for m in rotated[::1 if i<4 or i==8 else -1]:
                gc.collect()
                if i>=8:
                    tracemalloc.start()
                t=perf_counter_ns()
                result=solve[m](**cfg)
                elapsed=perf_counter_ns()-t
                if i>=8:
                    peaks[m].append(tracemalloc.get_traced_memory()[1])
                    tracemalloc.stop()
                else:
                    wall[m].append(elapsed)
                assert json.dumps(result)==json.dumps(target),(name,m,target,result)
        out[name]=dict(states=target["states"],tied=target.get("tied_subsets",0),
                       identical=True, median_ns={k:median(v) for k,v in wall.items()},
                       peak_bytes={k:max(v) for k,v in peaks.items()})
    return dict(synthetic=True,profiles=out)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
