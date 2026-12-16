"""E03 prospective calculation. No observed agent, raw outcome or new gate."""
from dataclasses import replace
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
from astra2.evidence import Episode
from astra3.learning import CONTRACT, learn, tail
from astra4.curtail import Slot, design, review, last_acceptable, ALPHA
from astra4.stages import bonferroni, evaluate, mean_fixed, spending


def fixture(n=256, applied=0):
    def episode(i, active, baseline):
        return Episode(str(i), "train" if i<4 else "f"+str(i), CONTRACT,
                       frozenset({"slack"} if active else {"fills"}),
                       baseline, True, False, False, False)
    train = tuple(episode(i,i<2,i>=2) for i in range(4))
    rule = learn(train)
    rows = tuple(episode(4+i,i>=n,True) for i in range(n+applied))
    slots = tuple(Slot(e.origin,e.family,e.features) for e in rows)
    key, count = design(train, rule, slots)
    assert count==n
    config=dict(train=train,rule=rule,slots=slots,expected=key,independent=True,
                frozen=True,current=True,prefix_attested=True,running=True)
    return rows,config


def small():
    looks=(3,6,9)
    bounds=(-1,0,1)
    for p in (Fraction(1,2),Fraction(1,5)):
        for early in (False,True):
            crossing = mean = Fraction()
            for word in product((0,1), repeat=9):
                prob = p**sum(word)*(1-p)**(len(word)-sum(word))
                for i,(n,k) in enumerate(zip(looks,bounds)):
                    count = sum(word[:n])
                    if count<=k:
                        crossing += prob
                        break
                    if early and count>max(bounds[i+1:],default=-1):
                        break
                mean += n*prob
            assert evaluate(looks,bounds,p,futile=early)==(crossing,mean)
    return 2**9


def exact():
    n = 256
    looks = (64,128,192,n)
    full = tuple(range(1,n+1))
    limit = last_acceptable(n)
    methods = {
        "one": ((n,), (limit,), False),
        "negative_block": (looks, (-1,-1,-1,limit), True),
        "negative_parent": (full, (-1,)*(n-1)+(limit,), True),
        "naive_not_valid": (looks, tuple(map(last_acceptable,looks)), False),
        "bonferroni": (looks, bonferroni(looks), True),
        "linear_spending": (looks, spending(looks), True),
    }
    cells = {}
    for rate in (0,1,2,5,10,20):
        p = Fraction(rate,100)
        control = sum(comb(n,k)*p**k*(1-p)**(n-k) for k in range(limit+1))
        row = {}
        for name,(inspections,bounds,futile) in methods.items():
            success, expected = evaluate(inspections,bounds,p,futile=futile)
            if name in ("one","negative_block","negative_parent"):
                assert success==control
            if name=="negative_parent":
                assert expected==mean_fixed(n,limit,p)
            if rate==5:
                assert (success>ALPHA)==(name=="naive_not_valid")
            row[name] = dict(probability=float(success), expected_parents=float(expected))
        cells[rate] = row
    return dict(cuts={k:v[1] for k,v in methods.items() if k!="negative_parent"},
                exact_cross_checks=True, rounded=cells)


def review_cost(rows,cfg):
    # Each call rechecks the supplied prefix. No retained mutable state or memoized outcomes.
    observations = []
    for _ in range(3):
        prefix = []
        for n in range(1,len(rows)+1):
            t = perf_counter_ns()
            review(**cfg, prefix=rows[:n])
            prefix.append(perf_counter_ns()-t)
        observations.append(prefix)
    costs = tuple(map(median,zip(*observations)))
    return {str(step):sum(costs[step-1::step]) for step in (1,64,256)}


def integration():
    rows, cfg = fixture()
    timings, results = {}, {}
    for n in (0,64,128,192,256):
        durations = []
        for _ in range(25):
            start=perf_counter_ns()
            out=review(**cfg,prefix=rows[:n])
            durations.append(perf_counter_ns()-start)
        timings[n]=median(durations)
        results[n]=out["status"]
    # Independent negative-control usage of Astra III single-look boundaries.
    for n in (64,128,192,256):
        k=last_acceptable(n)
        assert tail(n,k,ALPHA)<=ALPHA<tail(n,k+1,ALPHA)
    return dict(all_correct=results, median_ns=timings, all_prefix_ns=review_cost(rows,cfg))


if __name__=="__main__":
    print(json.dumps(dict(synthetic=True, words=small(), integration=integration(),
                          bernoulli=exact()),indent=2))
