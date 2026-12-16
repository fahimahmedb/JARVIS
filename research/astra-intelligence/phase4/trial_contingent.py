"""DEV. Separate-world hindsight, robust common order and M03 conditional policy."""
from collections import Counter
from dataclasses import replace
from itertools import permutations, product
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
from astra2.strategy import portfolio, recourse
from astra4.contingent import Window, Move, certificate, advise


def window(costs, due, start=0, remaining=40, reserve=0, parents=None):
    rows = {k:(d,0,(parents or {}).get(k,()),True,True,False) for k,d in costs.items()}
    return Window(rows,start,remaining,reserve,due)


def scenario():
    # Current A. A switch is too late after 0, feasible exactly on time after 1.
    early = window({"DO":1},{"DO":11},start=10)
    late = replace(early,start=11)
    moves = {"A":{"B":Move(0,{0:{"bad":late},1:{"good":early}})},"B":{"A":None}}
    return dict(worlds=("bad","good"), signal={"bad":0,"good":1}, moves=moves,
                utilities={"A":{"bad":5,"good":0},"B":{"bad":9,"good":10}},
                signal_id="market",objective_version="v1",snapshot_id="s1",unit="points",
                confirmed=True,running=True,current=True,stay_confirmed=True,compare=lab.keyed_recourse())


def check(order,w):
    seen={k for k,r in w.rows.items() if r[5]}
    if len(set(order))!=len(order) or set(order)!=w.rows.keys()-seen:
        return False
    elapsed=0
    for task in order:
        d,_,deps,allowed,fresh,_=w.rows[task]
        if not (allowed and fresh and seen.issuperset(deps)):
            return False
        elapsed += d
        if task in w.due and w.start+elapsed>w.due[task]:
            return False
        seen.add(task)
    return elapsed+w.reserve<=w.remaining


def orders(frames):
    rows = next(iter(frames.values())).rows
    return any(all(check(order,w) for w in frames.values())
               for order in permutations(k for k,r in rows.items() if not r[5]))


def s10(w):
    if w.reserve > w.remaining:  # Existing S10 rejects a negative residual domain.
        return False
    return portfolio(w.rows,w.remaining,"DEV",reserve=w.reserve,due=w.due,
                     start=w.start,required=tuple(w.rows))["status"]=="DEV_ADVICE"


def envelope(frames):
    first=next(iter(frames.values()))
    costs={k:max(w.rows[k][0] for w in frames.values()) for k in first.rows}
    limits={k:min(w.due.get(k,w.start+w.remaining)-w.start for w in frames.values())
            for k in first.rows}
    limit=min(w.remaining-w.reserve for w in frames.values())
    if limit<0 or min(limits.values())<0:
        return False
    return s10(window(costs,limits,remaining=limit,parents={k:r[2] for k,r in first.rows.items()}))


def random_frames(rng,worlds,n):
    tasks="ABCDEF"[:n]
    parents={k:tuple(j for j in tasks[:i] if rng.randrange(7)==0) for i,k in enumerate(tasks)}
    result={}
    for world in worlds:
        costs={k:rng.randint(1,5) for k in tasks}
        perm=list(tasks)
        rng.shuffle(perm)
        start=rng.randint(0,20)
        due={}
        now=start
        for k in perm:
            now += costs[k]
            if rng.randrange(4):
                due[k]=now+rng.randint(0,2)
        reserve=rng.randint(0,2)
        remaining=sum(costs.values())+rng.randint(0,4)
        result[world]=window(costs,due,start,remaining,reserve,parents)
    return result


def clocks(rng):
    stats=Counter(graphs=800, common=0, optimistic_errors=0, envelope_losses=0, disagreements=0)
    times={k:[] for k in ("worlds","bound","certificate")}
    for _ in range(800):
        frames=random_frames(rng,"wxyz"[:rng.randint(1,4)],rng.randint(1,6))
        truth=orders(frames)
        start=perf_counter_ns()
        separate=all(s10(w) for w in frames.values())
        times["worlds"].append(perf_counter_ns()-start)
        start=perf_counter_ns()
        low=envelope(frames)
        times["bound"].append(perf_counter_ns()-start)
        start=perf_counter_ns()
        out=certificate(frames)
        times["certificate"].append(perf_counter_ns()-start)
        ok=out["status"]=="COMMON_ORDER"
        assert out["status"] in ("COMMON_ORDER","INFEASIBLE") and low<=truth<=separate
        assert ok==truth and not out["execution_authorized"]
        if ok:
            assert all(check(out["order"],w) for w in frames.values())
        stats.update(common=int(ok),optimistic_errors=int(separate and not truth),
                     envelope_losses=int(truth and not low))
    return dict(stats=stats,median_ns={k:median(v) for k,v in times.items()})


def raw(config, fees):
    keys=("worlds","signal","utilities","signal_id","objective_version","snapshot_id",
          "confirmed","current","running")
    return config["compare"](**{k:config[k] for k in keys},switch_costs=fees,
                             objective="maximin",recourse_fn=recourse)["by_commitment"]


def oracle(config):
    actions=config["utilities"]
    worlds=config["worlds"]
    groups={bit:[w for w in worlds if config["signal"][w] in (bit,"?")] for bit in (0,1)}
    groups={k:v for k,v in groups.items() if v}
    global_costs={}
    truth={}
    for a in actions:
        permitted={}
        for b in groups:
            choices={a:0}
            for k,m in config["moves"][a].items():
                if m is not None and m.after[b] is not None and orders(m.after[b]):
                    choices[k]=m.fee
            permitted[b]=choices
        global_costs[a]={k:next(iter(permitted.values()))[k]
                         if all(k in offers for offers in permitted.values()) else None
                         for k in actions}
        policies=product(*[tuple(permitted[b]) for b in groups])
        truth[a]=max(min(actions[k][w]-permitted[b][k]
                         for b,k in zip(groups,policy) for w in groups[b]) for policy in policies)
    return truth,raw(config,global_costs)


def policies(rng):
    stats=Counter(tables=300,commitments=900,strict=0,disagreements=0,unknown_signals=0)
    times=[]
    defaults=scenario()
    for _ in range(300):
        worlds=("i","j","k")
        signal={"i":0,"j":1,"k":rng.choice((0,1,"?"))}
        groups={b:tuple(w for w in worlds if signal[w] in (b,"?")) for b in (0,1)}
        utility={k:{w:rng.randint(-9,18) for w in worlds} for k in "ABC"}
        moves={}
        for a in utility:
            moves[a]={}
            for k in sorted(utility.keys()-{a}):
                after={b:random_frames(rng,ws,rng.randint(1,4)) if rng.randrange(4) else None
                       for b,ws in groups.items()}
                moves[a][k]=Move(rng.randrange(4),after)
        config=dict(defaults,worlds=worlds,signal=signal,utilities=utility,moves=moves)
        truth,low=oracle(config)
        start=perf_counter_ns()
        out=advise(**config)
        times.append(perf_counter_ns()-start)
        assert not out["execution_authorized"] and out["status"]=="DEV_ADVICE"
        stats.update(unknown_signals=int("?" in signal.values()))
        for a in truth:
            got=out["by_commitment"][a]["guarantee"]
            assert low[a]["guarantee"]<=got==truth[a]
            stats.update(strict=int(got>low[a]["guarantee"]))
    return dict(stats=stats,median_ns=median(times))


if __name__=="__main__":
    rng=Random(161203)
    config=scenario()
    proposal=advise(**config)
    cases={str(fee):raw(config,{"A":{"A":0,"B":fee},"B":{"A":None,"B":0}})
           ["A"]["guarantee"] for fee in (None,0)}
    print(json.dumps(dict(synthetic=True,constant_fee=cases,branch=proposal,
                          clocks=clocks(rng),comparison=policies(rng)),indent=2))
