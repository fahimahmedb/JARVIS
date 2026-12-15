"""Conditional team choice and bounded agreement, not a second dispatcher."""
from dataclasses import dataclass

from astra2.evidence import reconcile
from astra2.reasoning import effort
from astra2.resources import Bid, assign
from astra2.strategy import label, natural, require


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


def corroborate(key, claims, versions, *, now, minimum, roots, verified):
    """Primary evidence may share upstream dependencies. A partial overlap
    cannot be counted as two independent corroborations. No majority vote.
    """
    base=dict(execution_authorized=False, promotion=False)
    try:
        require(type(verified) is frozenset and type(roots) is dict)
        initial=reconcile(key,claims,versions,now,minimum)
        if initial["status"]!="SUPPORTED":
            return dict(base,status=initial["status"])
        valid=tuple(c for c in claims if c.key==key and c.visible and c.valid_until>now
                    and versions.get(c.source)==c.version)
        require(all(c.source in verified for c in valid))
        families={c.basis:_known(roots,c.basis) for c in valid}
        # Find a fully disjoint witness rather than grouping transitively:
        # A intersects B and B intersects C does not imply A intersects C.
        if len(families)>14:
            return dict(base,status="UNKNOWN")
        groups=sorted(families)

        def find(start, used, remaining):
            if not remaining:
                return ()
            for j in range(start,len(groups)-remaining+1):
                g=groups[j]
                if not used.isdisjoint(families[g]):
                    continue
                other=find(j+1,used|families[g],remaining-1)
                if other is not None:
                    return (g,)+other
            return None
        witness=find(0,frozenset(),minimum)
        return dict(base,status="SUPPORTED" if witness else "SHARED_ORIGIN",witness=witness)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):
        return dict(base,status="UNKNOWN")
