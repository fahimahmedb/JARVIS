"""Paired DEV fixtures for Astra II assign → Astra III choose → R08 bound_choose."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import gc
import json
import sys
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab


def call(cfg):
    return assign(**{k: v for k, v in cfg.items() if k != "lineage"})


def flip(cfg):
    return dict(cfg, bids={k: v[::-1] for k, v in reversed(list(cfg["bids"].items()))})


def linked(cfg, plan, *, critical=False, stale=False, running=True):
    # Synthetic parents, never evidence of real mission quality.
    parents = tuple((f"p{i}", (sha256(str(i).encode()).hexdigest(),)) for i in range(256))
    e = Evidence((), "next", "", 0.02, 0.05, True, True)
    sig = guard.signature(cfg, plan, "best-solo", "DEV-v1", parents, e)
    rows = tuple((p, sig, .10, .70, .10, critical and i == 0)
                 for i, (p, _) in enumerate(parents))
    return guard.bound_choose(
        cfg, expected_team=plan, solo_policy="best-solo", context="DEV-v2" if stale else "DEV-v1",
        expected_parents=parents, observed_parents=parents, expected_signature=sig,
        evidence=replace(e, rows=rows, stratum=sig), scope_attested=True, current=True,
        running=running)


def fixtures():
    stress = lab.r08_stress()
    def convert(fn):
        work, bids, caps, lineage = fn()
        return dict(work=work, bids={k: tuple(Bid(**vars(b)) for b in v) for k,v in bids.items()},
                    capacities=caps, lineage=lineage, reviewer=stress.R,
                    envelope=stress.E, reserve=stress.Z, handoff=stress.Z)
    pair, maximum = map(convert, (stress.pair_fixture, stress.max_fixture))
    unique = dict(pair, bids={k: v[:2] for k,v in pair["bids"].items()})
    overflow = dict(maximum, bids={k: tuple(replace(x, quality_floor=i)
                                            for i,x in enumerate(v))
                                    for k,v in maximum["bids"].items()})
    return unique, pair, maximum, overflow


def independent(cfg):
    """Independent exhaustive oracle for the generated domain only."""
    keys = sorted(cfg["work"])
    who, method, review = cfg["reviewer"]
    feasible = {}
    for offers in product(*(cfg["bids"][k] for k in keys)):
        if not all(b.qualified and b.producer != who and b.method != method for b in offers):
            continue
        owners = dict(zip(keys, (b.producer for b in offers)))
        if any(owners[k] != owners[d] for k, (_,ds) in cfg["work"].items() for d in ds):
            continue
        counts = Counter(owners.values())
        if any(n > cfg["capacities"].get(p,0) for p,n in counts.items()):
            continue
        hops = len(counts)-1
        used = [r+h*hops for r,h in zip(review,cfg["handoff"])]
        for b in offers:
            for i,c in enumerate(b.cost):
                used[i] += c
        if any(u+r > m for u,r,m in zip(used,cfg["reserve"],cfg["envelope"])):
            continue
        option = (tuple((k,b.producer,b.method) for k,b in zip(keys,offers)),tuple(used),hops)
        feasible[option] = tuple(-b.quality_floor for b in offers) + tuple(used)
    # Strict improvement in at least one coordinate, none worse.
    scores = set(feasible.values())
    beaten = {a for a in scores if any(
        max(x-y for x,y in zip(b,a)) <= 0 and sum(b)<sum(a) for b in scores)}
    return {k for k,v in feasible.items() if v not in beaten}


def sample(rng):
    work, bids = {}, {}
    for i in range(rng.randint(2, 4)):
        name = f"t{i}"
        work[name] = (f"d{i}", (f"t{i-1}",) if i and rng.random()<.20 else ())
        offers = [Bid(p, "v" if rng.random()<.04 else "m", rng.randrange(3),
                      (1+rng.randrange(2), 1, 1), rng.random()>.06) for p in "abc"]
        rng.shuffle(offers)
        bids[name] = tuple(offers)
    return dict(work=work,bids=bids,envelope=(rng.randint(6,14),9,10),
                reserve=(1,1,1),handoff=(rng.randrange(2),0,0),
                reviewer=("a" if rng.random()<.05 else "check","v",(1,1,1)),
                capacities={p:rng.randint(1,4) for p in "abc"})


def sweep():
    rng = Random(161201)
    stats = Counter(tables=1000, missing=0, extra=0, duplicate=0, reversed_diff=0,
                    lost_tables=0, frontier=0, blocked=0)
    for _ in range(1000):
        cfg = sample(rng)
        truth = independent(cfg)
        left, right = call(cfg), call(flip(cfg))
        assert not left["execution_authorized"] and not right["execution_authorized"]
        assert left["status"]==right["status"]==("DEV_ADVICE" if truth else "BLOCK")
        options = left.get("options", ())
        actual = set(options)
        stats.update(missing=len(truth-actual), extra=len(actual-truth),
                     duplicate=len(options)-len(actual), lost_tables=int(bool(truth-actual)),
                     reversed_diff=int(actual!=set(right.get("options",()))),
                     frontier=len(truth), blocked=int(not truth))
        if patched:
            assert options == right.get("options", ()) and actual == truth and len(options)==len(truth)
    return stats


def checks():
    unique, pair, maximum, overflow = fixtures()
    top = lambda cfg: tuple((k, next(b.producer for b in v if b.quality_floor==10), "do")
                            for k,v in sorted(cfg["bids"].items()))
    out = {}
    for name,cfg in (("tied", pair), ("reversed", flip(pair)), ("unique", unique)):
        decision = linked(cfg, top(cfg))
        assert decision["execution_authorized"] is decision["promotion"] is False
        out[name] = dict(status=decision["status"], team=decision.get("team"),
                         options=len(decision.get("options", ())))
    for name,kwargs in (("critical",dict(critical=True)),("stale",dict(stale=True)),
                        ("stopped",dict(running=False))):
        out[name] = linked(unique, top(unique), **kwargs)["status"]
    for name,cfg in (
        ("alias", dict(unique, lineage=dict(unique["lineage"], a=unique["lineage"]["d"]))),
        ("no_solo", dict(unique, capacities=dict(unique["capacities"], solo=1))),
        ("capacity", dict(unique, capacities=dict(unique["capacities"], a=1))),
        ("repeat", dict(unique, bids=dict(unique["bids"], t0=unique["bids"]["t0"]*2))),
    ):
        out[name] = linked(cfg, top(unique))["status"]
    out["max_options"] = len(call(maximum)["options"])
    out["overflow"] = call(overflow)["status"]
    return out


def cost(cfg, repeats):
    times = []
    call(cfg)
    for _ in range(repeats):
        start = perf_counter_ns()
        call(cfg)
        times.append(perf_counter_ns()-start)
    gc.collect()
    tracemalloc.start()
    result = call(cfg)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return dict(median_ns=median(times), samples=repeats, python_peak=peak,
                options=len(result.get("options", ())))


if __name__=="__main__":
    if sys.argv[1:] not in (["reference"],["candidate"],["candidate","--check"]):
        raise SystemExit("reference | candidate [--check]")
    patched = sys.argv[1]=="candidate"
    with lab.assignment_copy(patched):
        from astra2.resources import assign, Bid
        from astra3.team import Evidence
        guard = lab.bound_team()
        result = dict(variant=sys.argv[1], synthetic=True, checks=checks())
        if "--check" not in sys.argv:
            result["sweep"] = sweep()
            result["local_cost"] = {name:cost(cfg,n) for name,cfg,n in
                 zip(("unique","pairs","maximum"), fixtures(), (31,13,9))}
    print(json.dumps(result, indent=2))
