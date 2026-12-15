"""Independent finite enumeration. These are unit-valued decision tables, not LLM trials."""
from itertools import combinations, product
from pathlib import Path
from statistics import median
import random
import time
import sys
import json

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(x) for x in (HERE,HERE/"tests",HERE.parent/"phase2",HERE.parent)]
from test_allocation import W, check, branching, Probe, Option, ZERO


def oracle(ws,actions,probes,cap):
    # Enumerate compatible outcome patterns from scratch, independent of advise.
    def budget(group,act=None):
        rows=[probes[k].cap for k in group]
        if act:
            rows.append(actions[act].cap)
        return all(sum(v[i] for v in rows)<=x for i,x in enumerate(cap))

    def branches(worlds,qs):
        for outcomes in product((0,1), repeat=len(qs)):
            sub=[w for w in worlds if all(probes[q].outcomes[w] in (o,"?")
                                          for q,o in zip(qs,outcomes))]
            if sub:
                yield sub

    def stop(part,group):
        best=max((min(a.net[w] for w in part)
                  for k,a in actions.items() if budget(group,k)),default=-10**10)
        return best-sum(probes[k].fee for k in group)
    scores=[]
    for n in range(3):
        scores.append(max(min(stop(part,bundle) for part in branches(ws,bundle))
                          for bundle in combinations(probes,n)))
    # All pairs of second decisions on the two observation branches, including stop.
    adaptive=scores[0]
    for k in probes:
        sub=list(branches(ws,(k,)))
        choices=[()] + [(p,) for p in probes if p!=k]
        for acts in product(choices,repeat=len(sub)):
            adaptive=max(adaptive,min(stop(child,(k,)+q)
                                     for cell,q in zip(sub,acts) for child in branches(cell,q)))
    return dict(stop=scores[0],one_step=max(scores[:2]),fixed=max(scores),adaptive=adaptive)


def sample(rng,i):
    ws=tuple("ABCDEF"[:rng.randrange(3,7)])
    actions={"safe":Option(dict.fromkeys(ws,0),ZERO)}
    for k in range(4):
        caps=ZERO if i%2 else tuple(rng.randrange(3) for _ in range(5))
        actions[str(k)]=Option({w:rng.randrange(-7,17) for w in ws},caps)
    probes={k:Probe({w:rng.choice((0,0,1,1,"?")) for w in ws},
                    (rng.randrange(1,5),1,rng.randrange(1,5),rng.randrange(1,5),rng.randrange(2)),
                    rng.randrange(3),k) for k in "pqrs"}
    return ws,actions,probes,(7,3,7,7,3)


def run():
    rng=random.Random(151225)
    times=[]
    total={k:0 for k in ("stop","one_step","fixed","adaptive")}
    wins=dict.fromkeys(total,0)
    choices={"finish":0,"probe":0}
    uncertain=0
    for i in range(800):
        ws,a,p,c=sample(rng,i)
        expected=oracle(ws,a,p,c)
        start=time.perf_counter_ns()
        out=check(ws,a,p,left=c)
        times.append(time.perf_counter_ns()-start)
        if any(out[key]!=expected[k] for key,k in (
               ("guarantee","adaptive"),("direct","stop"),("one_step","one_step"))):
            raise AssertionError((i,expected,out))
        choices[out["action"]]+=1
        uncertain+=any("?" in o.outcomes.values() for o in p.values())
        for k,v in expected.items():
            total[k]+=v
            wins[k]+=expected["adaptive"]>v
    a,p=branching()
    # Strong misspecification: the first instrument always reports the opposite
    # group. The second probe reports a possible value in either group.
    results=[]
    for true in W:
        first=1-p["root"].outcomes[true]
        predicted=[w for w in W if p["root"].outcomes[w]==first]
        second=check(W,a,p)["branches"][first][1][-1]
        forecast=next(w for w in predicted if p[second].outcomes[w]==0)
        results.append(a[forecast].net[true]-p["root"].fee-p[second].fee)
    return dict(synthetic=True,seed=151225,cases=len(times),ambiguous=uncertain,
                oracle_disagreements=0, floor_total=total,adaptive_strictly_beats=wins,
                next_step=choices, example=oracle(W,a,p,(10,2,20,20,2)),
                wrong_instrument_net=results, safe_baseline=3,
                median_wall_ns=median(times),wall_ns=times)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
