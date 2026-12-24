"""Exact bounded Astra functions, only for declared advisory comparisons; no dispatch.
Source commit 44661d5efa3892cd41492a4eeab87c9da9242ea4
"""
from dataclasses import dataclass
from itertools import product
from astra_strategy import require,natural,label,impact

# Exact source research/astra-intelligence/phase2/astra2/strategy.py, blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e
def frontier(options):
    """All coordinates oriented higher-is-better by the caller. No implicit weights."""
    require(type(options) is dict and 1 <= len(options) <= 256)
    n = len(next(iter(options.values())))
    require(
        1 <= n <= 32
        and all(
            label(k) and type(v) is tuple and len(v) == n and all(type(x) is int for x in v)
            for k, v in options.items()
        )
    )
    return sorted(
        k
        for k, v in options.items()
        if not any(w != v and all(x >= y for x, y in zip(w, v)) for w in options.values())
    )

# Exact source research/astra-intelligence/phase2/astra2/reasoning.py, blob 01077c32daca298831cd6ad26a8d795e6fe630c6
def fits(remaining, reserve, cost):
    """Tokens, calls, wall ms, all inclusive of coordination. No implied conversion."""
    require(
        all(
            type(v) is tuple and len(v) == 3 and all(map(natural, v))
            for v in (remaining, reserve, cost)
        )
    )
    return all(r >= s + c for r, s, c in zip(remaining, reserve, cost))

def effort(
    observations,
    *,
    target,
    signature,
    minimum_net,
    alpha,
    independent,
    frozen,
    remaining,
    reserve,
    cap,
):
    """Single prespecified optional escalation, independent parent missions.
    Each row = parent, stratum, reference utility, optional utility, incremental
    cost, critical event. Utilities and cost normalized to [0,1] by an external
    frozen contract. Hoeffding range [-2,1]. No optional stopping or mining."""
    from math import log, sqrt

    def unit(v):
        return type(v) in (float, int) and 0 <= v <= 1

    require(
        type(observations) is tuple
        and len(observations) <= 50000
        and label(target)
        and label(signature)
        and unit(minimum_net)
        and unit(alpha)
        and 0 < alpha < 1
    )
    if independent is not True or frozen is not True:
        return dict(status="UNKNOWN")
    if not fits(remaining, reserve, cap):
        return dict(status="BLOCK")
    seen, changes = set(), []
    for parent, stratum, base, candidate, cost, critical in observations:
        require(
            label(parent)
            and parent not in seen
            and parent != target
            and label(stratum)
            and all(unit(v) for v in (base, candidate, cost))
            and type(critical) is bool
        )
        seen.add(parent)
        if stratum == signature:
            if critical:
                return dict(status="VETO")
            changes.append(candidate - base - cost)
    if not changes:
        return dict(status="UNKNOWN")
    n = len(changes)
    estimate = sum(changes) / n
    lower = max(-2, estimate - 3 * sqrt(-log(alpha) / (2 * n)))
    return dict(
        status="CONSIDER" if lower > minimum_net else "KEEP_BASELINE",
        n=n,
        lower=lower,
        net=estimate,
        execution_authorized=False,
    )

# Exact source research/astra-intelligence/phase2/astra2/resources.py, blob f73922d7ad2033780583259e5c3887067f3775cd
@dataclass(frozen=True)
class Bid:
    producer: str
    method: str
    quality_floor: int
    cost: tuple  # tokens, calls, serial milliseconds
    qualified: bool

def assign(work, bids, *, envelope, reserve, handoff, capacities, reviewer):
    """Exact Pareto set for a small independent work partition. No scheduling.
    Work maps task to (deliverable identity, dependency tuple). Reviewer is
    (distinct identity, accepted verification method, all-inclusive cost)."""
    require(
        type(work) is dict
        and 1 <= len(work) <= 6
        and type(bids) is dict
        and work.keys() == bids.keys()
        and type(capacities) is dict
        and all(label(k) and natural(v) for k, v in capacities.items())
    )
    keys = sorted(work)
    outputs = [work[k][0] for k in keys]
    require(all(map(label, outputs)) and len(set(outputs)) == len(outputs), "duplicate deliverable")
    graph = {k: work[k][1] for k in keys}
    impact(graph, ())
    person, verification, review_cost = reviewer
    require(label(person) and label(verification))
    fits(envelope, reserve, handoff)
    fits(envelope, reserve, review_cost)
    choices = []
    for k in keys:
        require(type(bids[k]) is tuple and 1 <= len(bids[k]) <= 4)
        pool = []
        for b in bids[k]:
            require(
                type(b) is Bid
                and label(b.method)
                and label(b.producer)
                and natural(b.quality_floor)
                and type(b.qualified) is bool
            )
            if (
                b.qualified
                and b.producer != person
                and b.method != verification
                and fits(envelope, reserve, b.cost)
            ):
                pool.append(b)
        choices.append(pool)
    alternatives = {}
    for team in product(*choices):
        people = tuple(b.producer for b in team)
        if any(people.count(p) > capacities.get(p, 0) for p in set(people)):
            continue
        # Interdependent tasks stay under one producer.
        by_task = dict(zip(keys, people))
        if any(by_task[k] != by_task[d] for k in keys for d in graph[k]):
            continue
        transfers = len(set(people)) - 1
        cost = tuple(
            sum(b.cost[i] for b in team) + transfers * handoff[i] + review_cost[i] for i in range(3)
        )
        if fits(envelope, reserve, cost):
            # Quality is compared for each deliverable, not averaged.
            score = tuple(b.quality_floor for b in team) + tuple(-x for x in cost)
            witness = tuple((k, b.producer, b.method) for k, b in zip(keys, team))
            alternatives.setdefault(score, (witness, cost, transfers))
    if not alternatives:
        return dict(status="BLOCK", execution_authorized=False)
    # Bound quadratic frontier work. Never silently truncate a comparison.
    if len(alternatives) > 256:
        return dict(status="UNKNOWN", execution_authorized=False)
    scores = {str(i): s for i, s in enumerate(alternatives)}
    best = frontier(scores)
    return dict(
        status="DEV_ADVICE",
        execution_authorized=False,
        options=[alternatives[scores[x]] for x in best],
        feasible_vectors=len(scores),
    )

def eligible(hosts, *, now, ram, storage, inference):
    """No pooling. Available resources must already be net of OS and rollback."""
    require(
        type(hosts) is dict
        and 1 <= len(hosts) <= 8
        and all(natural(x) for x in (now, ram, storage))
        and ram
        and type(inference) is bool
    )
    ok = []
    for name, row in hosts.items():
        require(label(name))
        if row is None:
            continue
        admitted, until, free, disk, idle, arm = row
        require(type(arm) is bool)
        if (
            admitted is True
            and idle is True
            and all(natural(x) for x in (until, free, disk))
            and until > now
            and free >= ram
            and disk >= storage
            and (not inference or arm is True)
        ):
            ok.append(name)
    return sorted(ok)

# Exact source research/astra-intelligence/phase3/astra3/team.py, blob e473156d8d909c3ccc307eb9da928b2ab7ab143e
@dataclass(frozen=True)
class Evidence:
    rows: tuple  # held-out parent missions for this frozen routing policy
    target: str
    stratum: str
    margin: float
    alpha: float
    independent: bool
    frozen: bool

def _known(groups, principal):
    deps = groups[principal]
    require(type(deps) is frozenset and deps and all(map(label,deps)))
    return deps

def choose(work, bids, *, envelope, reserve, handoff, capacities, reviewer, lineage,
           evidence, running, current):
    """Quality floors are per-output guarantees supplied by the controller.
    Require evidence on the *policy* vs strongest eligible single producer,
    never evaluate a newly selected team on its own selection cases.
    """
    base = dict(execution_authorized=False)
    if running is False:
        return dict(base,status="STOP")
    if current is not True or running is not True:
        return dict(base,status="UNKNOWN")
    try:
        require(type(bids) is dict and type(work) is dict and work.keys()==bids.keys()
                and 1<=len(work)<=6 and type(lineage) is dict and type(reviewer) is tuple)
        review_group = _known(lineage, reviewer[0])
        eligible, lookup, people = {}, {}, set()
        for task, choices in bids.items():
            require(type(choices) is tuple and 1<=len(choices)<=4)
            filtered=[]
            for b in choices:
                require(type(b) is Bid and type(b.qualified) is bool and label(b.producer)
                        and label(b.method) and natural(b.quality_floor))
                if not b.qualified or b.method==reviewer[1] or b.producer==reviewer[0]:
                    continue
                sources=_known(lineage,b.producer)
                if not sources.isdisjoint(review_group):
                    continue
                key=(task,b.producer,b.method)
                require(key not in lookup)
                lookup[key]=b.quality_floor
                people.add(b.producer)
                filtered.append(b)
            if not filtered:
                return dict(base,status="NO_INDEPENDENT_REVIEW")
            eligible[task]=tuple(filtered)
        # Multiple aliases must not duplicate capacity or independent support.
        for p in people:
            if any(p!=q and not lineage[p].isdisjoint(lineage[q]) for q in people):
                return dict(base,status="RECONCILE_ORIGINS")

        def compare(pool):
            out=assign(work,pool,envelope=envelope,reserve=reserve,handoff=handoff,
                       capacities=capacities,reviewer=reviewer)
            require(out["status"] in ("BLOCK","DEV_ADVICE"))
            return [(tuple(lookup[t] for t in plan),cost,plan) for plan,cost,_ in out.get("options",())]
        solos=[]
        for person in sorted(people):
            group={k:tuple(b for b in options if b.producer==person)
                   for k,options in eligible.items()}
            if all(group.values()):
                solos.extend(compare(group))
        if not solos:
            return dict(base,status="NO_SOLO_COMPARISON")
        targets=tuple(map(max,zip(*(q for q,_,_ in solos))))
        plans=compare(eligible)
        # Require strictly better than every eligible solo on at least one
        # component, no loss anywhere. A coordinatewise upper envelope may not
        # itself be achievable by one solo.
        strong=[r for r in plans if len({x[1] for x in r[2]})>1
                and all(x>=y for x,y in zip(r[0],targets))
                and all(r[0]!=q for q,_,_ in solos)]
        if not strong:
            return dict(base,status="KEEP_SOLO",solo_upper=targets)
        if len(strong)!=1:
            return dict(base,status="PREFERENCE_REQUIRED",options=strong)
        quality,cost,plan=strong[0]
        if type(evidence) is not Evidence:
            return dict(base,status="KEEP_SOLO",reason="NO_HELD_OUT_SUPPORT")
        e=evidence
        gate=effort(e.rows,target=e.target,signature=e.stratum,minimum_net=e.margin,
                    alpha=e.alpha,independent=e.independent,frozen=e.frozen,
                    remaining=envelope,reserve=reserve,cap=cost)
        if gate["status"]!="CONSIDER":
            return dict(base,status="KEEP_SOLO",reason=gate["status"])
        return dict(base,status="CONSIDER_TEAM",team=plan,quality=quality,
                    solo_upper=targets,total=cost,net_lower=gate["lower"])
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):
        return dict(base,status="UNKNOWN")
