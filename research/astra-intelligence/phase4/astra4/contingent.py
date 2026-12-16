"""One future observation, one admissible order per indistinguishable branch.
Pure feasibility certificates only. No queue, dispatch, clock reads or effects.
"""
from dataclasses import dataclass

from astra2.strategy import label, natural, recourse, require
from astra3.learning import digest
from prototypes.feedback import seal


@dataclass(frozen=True)
class Window:
    # Only mandatory rows. As in Astra II, (duration,value,parents,allowed,fresh,done).
    # Utility is supplied separately and must include the final outcome exactly once.
    rows: dict
    start: int          # absolute date after observation, in controller ticks
    remaining: int      # unspent time then, net of commitments elsewhere
    reserve: int
    due: dict           # omitted dates are unconstrained except by the horizon


@dataclass(frozen=True)
class Move:
    fee: int
    after: dict         # bit -> None (forbidden) or {compatible world: Window}


def _scope(window):
    require(type(window) is Window and natural(window.start)
            and natural(window.reserve) and type(window.rows) is dict
            and 1 <= len(window.rows) <= 14 and type(window.due) is dict
            and window.due.keys() <= window.rows.keys()
            and all(map(natural, window.due.values())))
    base = seal(window.rows, window.remaining, "mandatory-serial-v1")
    return digest([base,window.start,window.reserve,window.due])


def _certificate(windows):
    """Lawler's backwards exchange argument, tested simultaneously in each world."""
    require(type(windows) is dict and 1 <= len(windows) <= 12 and all(map(label,windows)))
    pins, times, limits, topology = {}, {}, {}, None
    unavailable = set()
    for world, w in sorted(windows.items()):
        pins[world] = _scope(w)
        shape = {k:(frozenset(r[2]),r[5]) for k,r in w.rows.items()}
        if topology is None:
            topology = shape
        require(shape==topology, "the set of mandatory tasks and acquired work must be common")
        horizon = w.remaining-w.reserve
        if horizon < 0:
            unavailable.add(world)
        pending = {k:r for k,r in w.rows.items() if not r[5]}
        if any(not r[3] or not r[4] for r in w.rows.values()):
            unavailable.add(world)
        require(not any(dep in pending for r in w.rows.values() if r[5] for dep in r[2]),
                "unreconciled acquisition")
        times[world] = {k:r[0] for k,r in pending.items()}
        limits[world] = {k:min(horizon,w.due.get(k,w.start+horizon)-w.start) for k in pending}

    base = dict(execution_authorized=False,scope=digest(pins))
    if unavailable:
        return dict(base,status="INFEASIBLE",unavailable=sorted(unavailable))
    todo = {k for k,(_,done) in topology.items() if not done}
    total = {world:sum(row.values()) for world,row in times.items()}
    backwards = []
    while todo:
        predecessors = set().union(*(topology[k][0] for k in todo))
        sinks = sorted(todo - predecessors)
        require(sinks)
        violated = {}
        for task in sinks:
            conflict = [world for world in times if total[world] > limits[world][task]]
            if not conflict:
                break
            violated[task] = conflict
        else:
            return dict(base,status="INFEASIBLE",prefix=sorted(todo),
                        late_if_last=violated)
        # Any feasible order can move this sink to the end of the remaining prefix.
        # This can only advance other tasks. Suffix completion times do not change.
        backwards.append(task)
        todo.remove(task)
        for world in times:
            total[world] -= times[world][task]
    order = tuple(reversed(backwards))
    margins = {}
    for world, costs in times.items():
        elapsed = 0
        slack = []
        for k in order:
            elapsed += costs[k]
            slack.append(limits[world][k]-elapsed)
        margins[world] = min(slack, default=None)
    return dict(base,status="COMMON_ORDER",order=order,minimum_slack=margins)


def certificate(windows):
    """Feasibility of a predetermined order, not an instruction to start tasks."""
    try:
        return _certificate(windows)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return dict(status="UNKNOWN", execution_authorized=False)


def _branch_inputs(worlds, signal, utilities, moves):
    require(type(worlds) is tuple and 1 <= len(worlds) <= 12 and all(map(label,worlds))
            and len(set(worlds))==len(worlds) and type(signal) is dict
            and signal.keys()==set(worlds) and all(
                type(x) is int and x in (0,1) or type(x) is str and x=="?"
                for x in signal.values()))
    require(type(utilities) is dict and 1<=len(utilities)<=12 and all(map(label,utilities))
            and all(type(v) is dict and v.keys()==set(worlds)
                    and all(type(y) is int and abs(y)<=10**9 for y in v.values())
                    for v in utilities.values()))
    keys = sorted(utilities)
    require(type(moves) is dict and moves.keys()==utilities.keys()
            and all(type(r) is dict and r.keys()==set(keys)-{k} for k,r in moves.items()))
    groups = {bit:tuple(w for w in sorted(worlds) if signal[w] in (bit,"?")) for bit in (0,1)}
    groups = {b:g for b,g in groups.items() if g}
    costs = {b:{k:{k:0} for k in keys} for b in groups}
    proofs = {b:{k:{} for k in keys} for b in groups}
    for first in keys:
        for last, move in sorted(moves[first].items()):
            require(move is None or
                    (type(move) is Move and natural(move.fee) and type(move.after) is dict
                     and all(type(b) is int for b in move.after) and move.after.keys()==groups.keys()))
            for bit, compatible in groups.items():
                frames = move.after[bit] if move is not None else None
                if frames is None:
                    costs[bit][first][last]=None
                    proofs[bit][first][last]=dict(status="FORBIDDEN")
                    continue
                require(type(frames) is dict and frames.keys()==set(compatible))
                proof = _certificate(frames)
                proofs[bit][first][last]=proof
                costs[bit][first][last]=move.fee if proof["status"]=="COMMON_ORDER" else None
    return groups, costs, proofs


def advise(*, worlds, signal, utilities, moves, signal_id, objective_version, snapshot_id,
           unit, compare, current, running, confirmed, stay_confirmed):
    """Adapt the real M03 keyed recourse consumer to a single observed bit.
    None is a witnessed prohibition. Missing data is UNKNOWN. Staying must be
    confirmed for every initial commitment in every still-compatible world.
    """
    base = dict(execution_authorized=False,promotion=False)
    if running is False:
        return dict(base,status="STOP")
    if not all(x is True for x in (current,running,confirmed,stay_confirmed)):
        return dict(base,status="UNKNOWN")
    try:
        require(all(map(label,(unit,signal_id,objective_version,snapshot_id))) and callable(compare))
        groups, costs, proofs = _branch_inputs(worlds,signal,utilities,moves)
        decisions = {k:{} for k in utilities}
        for bit,sub in groups.items():
            values = {k:{w:v[w] for w in sub} for k,v in utilities.items()}
            out = compare(worlds=sub,utilities=values,switch_costs=costs[bit],
                          signal_id=signal_id,signal=dict.fromkeys(sub,bit),
                          objective="maximin",objective_version=objective_version,
                          snapshot_id=snapshot_id,confirmed=confirmed,current=current,
                          running=running,recourse_fn=recourse)
            require(out["status"]=="DEV_ADVICE" and out["execution_authorized"] is False
                    and out["worlds"]==sub and out["signal_id"]==signal_id
                    and out["snapshot_id"]==snapshot_id and out["objective_version"]==objective_version)
            for k in decisions:
                choices = out["by_commitment"][k]["branches"][bit]
                require(choices["options"] and all(costs[bit][k][action] is not None
                                                   for action in choices["options"]))
                decisions[k][bit]=choices
        report = {}
        for k,branches in decisions.items():
            value = min(d["value"] for d in branches.values())
            report[k]=dict(guarantee=value,branches=branches,
                           flexibility=value-min(utilities[k].values()))
        pin = digest([objective_version,unit,snapshot_id,signal_id,signal,utilities,costs,proofs])
        return dict(base,status="DEV_ADVICE",scope=pin,by_commitment=report,
                    groups=groups,certificates=proofs,objective_version=objective_version,
                    snapshot_id=snapshot_id,signal_id=signal_id,unit=unit)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return dict(base,status="UNKNOWN")
