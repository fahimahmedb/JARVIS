"""A01/A02/C07/G/H. Conditional two-probe allocation, never a scheduler."""
from dataclasses import dataclass
from functools import lru_cache

from astra2.reasoning import fits
from astra2.strategy import alternatives, label, natural, require
from prototypes.information import advise

ZERO = (0, 0, 0, 0, 0)  # tokens, calls, elapsed ms, CPU ms, human s


@dataclass(frozen=True)
class Option:
    net: dict  # scenario -> verified terminal utility net of action costs
    cap: tuple  # inclusive of the check and handoff, additional to probes


@dataclass(frozen=True)
class Probe:
    outcomes: dict  # scenario -> 0, 1 or '?'. No probability assumption.
    cap: tuple
    fee: int  # in the same endorsed utility unit; NEVER converted from tokens
    signature: str  # existing controller digest of objective, state and method


def valid(v):
    return type(v) is tuple and len(v)==5 and all(map(natural,v))


def can(left, reserve, cap):
    require(all(valid(x) for x in (left,reserve,cap)))
    return fits(left[:3],reserve[:3],cap[:3]) and all(
        a >= b+c for a,b,c in zip(left[3:],reserve[3:],cap[3:]))


def spend(left, cap):
    return tuple(a-b for a,b in zip(left,cap))


def _alloc(worlds, options, probes, left, reserve, history, depth):
    require(type(worlds) is tuple and 1<=len(worlds)<=12 and all(map(label,worlds))
            and len(set(worlds))==len(worlds))
    require(type(options) is dict and 1<=len(options)<=12 and all(map(label,options))
            and type(probes) is dict and len(probes)<=6 and all(map(label,probes))
            and type(history) is frozenset and all(map(label,history))
            and type(depth) is int and 0<=depth<=2)
    require(not (options.keys() & probes.keys()))
    if not can(left,reserve,ZERO):
        return "BLOCK", {}
    for a in options.values():
        require(type(a) is Option and valid(a.cap) and type(a.net) is dict
                and a.net.keys()==set(worlds)
                and all(type(v) is int and abs(v)<=10**9 for v in a.net.values()))
    for p in probes.values():
        require(type(p) is Probe and valid(p.cap) and natural(p.fee) and label(p.signature)
                and type(p.outcomes) is dict and p.outcomes.keys()==set(worlds)
                and all((type(v) is int and v in (0,1)) or (type(v) is str and v=="?")
                        for v in p.outcomes.values()))
    require(len({p.signature for p in probes.values()})==len(probes))
    available = tuple(sorted(k for k,p in probes.items() if p.signature not in history))

    def feasible(budget):
        return tuple(sorted(k for k,a in options.items() if can(budget,reserve,a.cap)))

    def matrix(names, ws):
        return tuple(tuple(options[k].net[w] for w in ws) for k in names)

    if not feasible(left):
        return "BLOCK", {}
    flags = dict(confirmed=True, current=True, running=True, objective="maximin")
    # Terminal action feasibility depends on the probes actually used.
    # Retain Astra I for the final information decision at each node.
    @lru_cache(None)
    def last(ws, budget, signals):
        acts = feasible(budget)
        if not acts:
            return None
        base = advise(matrix(acts,ws), (), 0, 0, depth=0, **flags)
        # Do not let name order select a dominated action among equal floors.
        leaders = tuple(acts[i] for kind,i in base["optima"] if kind == "direct")
        undominated = alternatives(dict(zip(leaders, matrix(leaders,ws))))["maximin"]
        choice = (base["guarantee"], "finish", undominated[0])
        for key in signals:
            p = probes[key]
            if not can(budget,reserve,p.cap) or base["ceiling"]-p.fee<=choice[0]:
                continue
            after = feasible(spend(budget,p.cap))
            if not after:
                continue
            signal = tuple(p.outcomes[w] for w in ws)
            check = advise(matrix(after,ws), ((signal,p.fee),), p.fee, 0, depth=1, **flags)
            if check["guarantee"] > choice[0]:
                # A direct action in 'after' cannot beat the original feasible superset.
                require(("observe",0) in check["optima"])
                choice = (check["guarantee"], "probe", key)
        return choice

    direct = last(worlds, left, ())
    short = last(worlds, left, available) if depth else direct
    best, branches = short, ()
    immediate = feasible(left)
    table = dict(zip(immediate,matrix(immediate,worlds)))
    ceiling = min(max(column) for column in zip(*table.values()))
    if depth==2:
        for name in available:
            p=probes[name]
            if not can(left,reserve,p.cap) or ceiling-p.fee<=best[0]:
                continue
            balance=spend(left,p.cap)
            children=[]
            rest=tuple(k for k in available if k!=name)
            for value in (0,1):
                ws=tuple(w for w in worlds if p.outcomes[w] in (value,"?"))
                if ws:
                    child=last(ws,balance,rest)
                    if child is None:
                        break
                    children.append((value,child))
            else:
                floor=min(child[0] for _,child in children)-p.fee
                if floor>best[0]:
                    best,branches=(floor,"probe",name),tuple(children)
    # A one-step choice also records both terminal outcomes for audit.
    if best[1]=="probe" and not branches:
        p=probes[best[2]]
        branches=tuple((bit,last(ws,spend(left,p.cap),())) for bit in (0,1)
                       if (ws:=tuple(w for w in worlds if p.outcomes[w] in (bit,"?"))))
    return "DEV_ADVICE", dict(action=best[1], choice=best[2], guarantee=best[0],
                              direct=direct[0], one_step=short[0], branches=branches,
                              upper=ceiling, terminal_front=alternatives(table)["frontier"])


def allocate(worlds, options, probes, *, left, reserve, seen, depth, objective, confirmed, current, running):
    """Controller re-observes evidence, eligibility and budgets before each decision.
    'depth' is the remaining horizon, not a resettable allowance.
    """
    base = dict(execution_authorized=False)
    if running is False:
        return dict(base,status="STOP")
    if (running is not True or current is not True or confirmed is not True
            or type(objective) is not str or objective!="maximin"):
        return dict(base,status="UNKNOWN")
    try:
        # Defensive snapshot of the caller's tables before exploring.
        require(type(options) is dict and type(probes) is dict
                and all(type(v) is Option and type(v.net) is dict for v in options.values())
                and all(type(v) is Probe and type(v.outcomes) is dict for v in probes.values()))
        opts={k: Option(v.net.copy(),v.cap) for k,v in options.items()}
        obs={k: Probe(v.outcomes.copy(),v.cap,v.fee,v.signature) for k,v in probes.items()}
        status, fields = _alloc(worlds,opts,obs,left,reserve,seen,depth)
        return dict(base,status=status,**fields)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return dict(base,status="UNKNOWN")
