"""Finite DEV panels of equal cost. An allocation is not a work queue or admission."""
from dataclasses import dataclass
from fractions import Fraction
from heapq import heappop, heappush
from math import comb

from astra2.strategy import label, require
from astra3.allocation import can, valid, ZERO
from astra3.learning import digest


@dataclass(frozen=True)
class Group:
    roster: tuple
    weight: Fraction
    minimum: int
    maximum: int
    # Ex ante finite-population variance, with denominator N-1; None = worst binary.
    variance: Fraction | None = None


@dataclass(frozen=True)
class Design:
    counts: tuple
    cost: tuple
    variance: Fraction
    pin: str
    cutoff_tie: bool


def binary_variance(size, bad):
    require(type(size) is int and type(bad) is int and 0 <= bad <= size and size >= 1)
    if size == 1:
        return Fraction()
    return Fraction(bad*(size-bad), size*(size-1))


def _normalize(groups):
    require(type(groups) is dict and 1 <= len(groups) <= 64 and all(map(label,groups)))
    seen = set()
    rows = []
    for key,g in sorted(groups.items()):
        require(type(g) is Group and type(g.roster) is tuple and 1 <= len(g.roster) <= 4096
                and all(map(label, g.roster)) and type(g.weight) is Fraction and g.weight > 0
                and type(g.minimum) is int and type(g.maximum) is int)
        size = len(g.roster)
        require(len(set(g.roster)) == size and seen.isdisjoint(g.roster)
                and min(2, size) <= g.minimum <= g.maximum <= size)
        seen.update(g.roster)
        require(len(seen) <= 8192)
        worst = binary_variance(size, size//2)
        require(g.variance is None or
                (type(g.variance) is Fraction and 0 <= g.variance <= worst))
        rows.append((key, sorted(g.roster), str(g.weight), g.minimum, g.maximum,
                     str(g.variance) if g.variance is not None else None))
    require(sum(g.weight for g in groups.values()) == 1)
    return rows


def variance(groups, counts):
    """Design variance under the supplied binary variances and independent SRSWOR."""
    _normalize(groups)
    require(type(counts) is dict and counts.keys()==groups.keys())
    value = Fraction()
    for key,g in groups.items():
        n, size = counts[key],len(g.roster)
        require(type(n) is int and g.minimum <= n <= g.maximum)
        v = binary_variance(size,size//2) if g.variance is None else g.variance
        value += g.weight**2 * v * Fraction(size-n,n*size)
    return value


def allocate(groups, *, envelope, reserve, unit, current, frozen, running):
    base = dict(execution_authorized=False, promotion=False)
    if running is False:
        return dict(base,status="STOP")
    if not (running is True and current is True and frozen is True):
        return dict(base,status="UNKNOWN")
    try:
        roster = _normalize(groups)
        require(valid(unit) and any(unit) and can(envelope,ZERO,ZERO) and valid(reserve))
        slots = min((m-r)//c for m,r,c in zip(envelope,reserve,unit) if c)
        counts = {k:g.minimum for k,g in sorted(groups.items())}
        floor = sum(counts.values())
        if slots < floor or not can(envelope,reserve,ZERO):
            return dict(base,status="BLOCK")
        heap = []

        def offer(k):
            n, g = counts[k], groups[k]
            if n < g.maximum:
                size = len(g.roster)
                v = binary_variance(size,size//2) if g.variance is None else g.variance
                heappush(heap, (-g.weight**2 * v / (n*(n+1)),k))

        for k in counts:
            offer(k)
        last = None
        donors = set()
        for _ in range(slots-floor):
            if not heap:
                break
            priority,k = heappop(heap)
            if priority != last:
                donors.clear()
                last = priority
            donors.add(k)
            counts[k] += 1
            offer(k)
        # Lexical order only breaks exact ties in this prespecified estimation objective.
        # A zero marginal can repeat within one group. An alternative allocation
        # requires an exchange with a DIFFERENT group at the same marginal.
        tied = any(priority == last and donors - {k} for priority,k in heap)
        cost = tuple(sum(counts.values()) * v for v in unit)
        require(can(envelope,reserve,cost))
        pin = digest(["independent-srs-v1",roster,envelope,reserve,unit,counts])
        return dict(base,status="DEV_DESIGN",design=Design(tuple(counts.items()),cost,
                    variance(groups,counts),pin,tied))
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):
        return dict(base,status="UNKNOWN")


def _unrank(ids, n, rank):
    """One subset per integer in [0,C(N,n)), using the Pascal decomposition."""
    total = comb(len(ids),n)
    require(type(rank) is int and 0 <= rank < total)
    chosen = []
    for i, unit in enumerate(ids):
        if not n:
            break
        inside = total*n//(len(ids)-i)
        if rank < inside:
            chosen.append(unit)
            total = inside
            n -= 1
        else:
            rank -= inside
            total -= inside
    require(n == rank == 0)
    return tuple(chosen)


def draw(groups, ranks, *, expected, **controls):
    """Independent uniform ranks must come from the frozen design's external caller.
    This deterministic replay cannot validate their source.
    """
    base = allocate(groups,**controls)
    if base["status"]!="DEV_DESIGN":
        return base
    try:
        plan=base["design"]
        require(type(expected) is str and plan.pin==expected and type(ranks) is dict
                and ranks.keys()==groups.keys())
        chosen = tuple((k,_unrank(sorted(groups[k].roster),n,ranks[k])) for k,n in plan.counts)
        return dict(base,status="DEV_DRAW",chosen=chosen,draw_pin=digest([plan.pin,chosen]))
    except (ValueError,TypeError,KeyError,AttributeError):
        return dict(status="UNKNOWN",execution_authorized=False,promotion=False)


def report(groups,ranks,observed,*,expected_draw,**config):
    """Conditional arithmetic, for the complete independent SRS design alone."""
    base = dict(execution_authorized=False,promotion=False,probability_source_attested=False)
    drawn = draw(groups,ranks,**config)
    if drawn["status"]!="DEV_DRAW":
        return dict(base,status=drawn["status"])
    try:
        require(type(expected_draw) is str and drawn["draw_pin"]==expected_draw
                and type(observed) is dict and observed.keys()=={x for _,ids in drawn["chosen"] for x in ids}
                and all(type(v) is int and v in (0,1) for v in observed.values()))
        risk = var = Fraction()
        detail = {}
        for k,ids in drawn["chosen"]:
            g = groups[k]
            n, size = len(ids),len(g.roster)
            errors = sum(observed[x] for x in ids)
            mean = Fraction(errors,n)
            pi = Fraction(n,size)
            # Finite-population correction. Singleton populations are a census.
            risk += g.weight*mean
            var += g.weight**2*(1-pi)*binary_variance(n,errors)/n
            joint = Fraction(n*(n-1),size*(size-1)) if size>1 else None
            detail[k] = dict(n=n, size=size, errors=errors, raw=mean, weight=g.weight,
                             inclusion=pi, distinct_pair=joint)
        return dict(base,status="CONDITIONAL_ONLY",weighted=risk, by_origin=detail,
                    raw=Fraction(sum(observed.values()),len(observed)), estimated_variance=var)
    except (ValueError,TypeError,KeyError,AttributeError):
        return dict(base,status="UNKNOWN")
