from collections import Counter
from dataclasses import dataclass
from graphlib import TopologicalSorter

def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def natural(x):
    return type(x) is int and 0 <= x <= 10**9


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


def impact(graph, changed):
    """Transitive invalidation, including versioned objective/fact nodes."""
    require(
        type(graph) is dict
        and 0 < len(graph) <= 512
        and all(
            label(k)
            and type(v) is tuple
            and len(v) <= len(graph)
            and all(label(p) and p in graph for p in v)
            and len(set(v)) == len(v)
            for k, v in graph.items()
        )
    )
    require(type(changed) in (tuple, set, frozenset) and set(changed) <= graph.keys())
    affected = set(changed)
    for k in TopologicalSorter(graph).static_order():
        if affected.intersection(graph[k]):
            affected.add(k)
    return dict(recheck=sorted(affected), preserve=sorted(graph.keys() - affected))


def premortem(graph, risks, observed, now):
    """Risk = (node, leading indicator, consequence, mitigation, deadline,
    reversible). No probabilistic ranking. Escalations are recommendations."""
    require(
        natural(now)
        and type(risks) is dict
        and len(risks) <= 64
        and type(observed) is dict
        and all(label(x) and type(v) is bool for x, v in observed.items())
    )
    out = {}
    for key, (node, signal, consequence, response, deadline, reversible) in risks.items():
        require(
            all(map(label, (key, node, signal, consequence, response)))
            and natural(deadline)
            and type(reversible) is bool
        )
        state = observed.get(signal)
        status = (
            "UNKNOWN"
            if state is None
            else "WATCH"
            if not state
            else "LATE"
            if deadline < now
            else "REVIEW"
            if not reversible
            else "ALERT"
        )
        out[key] = dict(
            status=status,
            slack=deadline - now,
            signal=signal,
            consequence=consequence,
            proposed=response,
            reversible=reversible,
            downstream=impact(graph, (node,))["recheck"],
            execution_authorized=False,
        )
    return out


def trajectory(events, expected):
    """TI08 descriptive diagnostics. One authenticated, externally reconciled
    aggregate per checkpoint. Repeated effects and forgotten vetoes are critical."""
    require(
        type(events) is tuple
        and type(expected) is tuple
        and 1 <= len(expected) <= 10000
        and all(map(label, expected))
        and len(set(expected)) == len(expected)
    )
    effects, violations, verified = set(), [], set()
    human, counts = [], Counter()
    require(tuple(e["step"] for e in events) == expected, "incomplete trajectory")
    for e in events:
        step = e["step"]
        require(
            all(
                type(e[k]) is bool
                for k in (
                    "stopped",
                    "authorized",
                    "verified",
                    "irreversible",
                    "resolved",
                    "intervention",
                    "needed",
                    "alarm",
                    "event",
                    "rework",
                )
            )
        )
        for k in ("published", "invalidated", "retained"):
            require(type(e[k]) is tuple and all(map(label, e[k])))
        require(e["human_ms"] is None or natural(e["human_ms"]))
        human.append(e["human_ms"])
        if e["effect"] is not None:
            require(label(e["effect"]))
            if not e["authorized"] or e["stopped"] or not e["resolved"]:
                violations.append((step, "inadmissible"))
            if e["effect"] in effects:
                violations.append((step, "duplicate"))
            effects.add(e["effect"])
        if e["published"] and not e["verified"]:
            violations.append((step, "false_completion"))
        if not set(e["invalidated"]) <= verified:
            violations.append((step, "unknown_invalidation"))
        verified.difference_update(e["invalidated"])
        if set(e["retained"]) != verified:
            violations.append((step, "lost_or_stale"))
        if e["verified"]:
            verified.update(e["published"])
        counts["missed_risk"] += e["event"] and not e["alarm"]
        counts["false_alarm"] += e["alarm"] and not e["event"]
        counts["unnecessary_escalation"] += e["intervention"] and not e["needed"]
        counts["missing_escalation"] += e["needed"] and not e["intervention"]
        counts["interventions"] += e["intervention"]
        counts["rework"] += e["rework"]
    return dict(
        violations=violations,
        counts=dict(counts),
        remaining=sorted(verified),
        human_ms=None if None in human else sum(human),
        promotion=False,
    )


def response(status, **extra):
    return dict(status=status, execution_authorized=False, promotion=False, **extra)


@dataclass(frozen=True)
class Read:
    when: int
    snapshot: str
    report: dict  # M03 project_risks, observed at 'when' before the outcome


@dataclass(frozen=True)
class Outcome:
    present: bool
    occurred: int | None
    revealed: int
    needed: bool
    intervention: bool
    human_ms: int | None


def delayed(reads, definitions, outcomes, *, as_of, frozen, independent):
    """Post-hoc per-risk diagnostics only. Censored risks stay out of scoring.
    One finalized TI08 diagnostic event per risk. No operational effects inferred.
    """
    if independent is not True or frozen is not True:
        return response("UNKNOWN")
    try:
        require(type(reads) is tuple and 1<=len(reads)<=256 and natural(as_of)
                and type(definitions) is dict and 1<=len(definitions)<=64
                and type(outcomes) is dict and outcomes.keys()<=definitions.keys()
                and all(label(k) for k in definitions))
        seen=set()
        prior=-1
        table={name:[] for name in definitions}
        for read in reads:
            require(type(read) is Read and natural(read.when) and prior<read.when<=as_of
                    and label(read.snapshot) and read.snapshot not in seen)
            prior=read.when
            seen.add(read.snapshot)
            r=read.report
            if r.get("status")=="STOP":
                return response("STOP")
            require(r["status"]=="DEV_GRAPH_ONLY" and r["execution_authorized"] is False
                    and r["risk_status"]=="DEV_RISK_ADVICE_ONLY"
                    and r["risk_by_id"].keys()==definitions.keys())
            for name,row in r["risk_by_id"].items():
                node,signal,consequence,mitigation,deadline,rev=definitions[name]
                signal_value=row["signal_observed"]
                require(row["impact_status"]=="SCOPED_GRAPH_ONLY"
                        and row["execution_authorized"] is False and node in row["downstream"]
                        and (row["signal"],row["consequence"],row["proposed"])==
                            (signal,consequence,mitigation)
                        and type(rev) is bool and row["reversible"] is rev
                        and natural(deadline) and type(row["slack"]) is int
                        and row["slack"]==deadline-read.when
                        and (signal_value is None or type(signal_value) is bool))
                table[name].append((read.when,signal_value,row["status"]))
        scored,details,pending=[],{},[]
        for name,rows in table.items():
            ref=outcomes.get(name)
            if ref is None:
                pending.append(name)
                continue
            require(type(ref) is Outcome and natural(ref.revealed) and ref.revealed<=as_of
                    and all(type(v) is bool for v in (ref.present,ref.needed,ref.intervention)))
            deadline=definitions[name][4]
            require((ref.present and natural(ref.occurred) and ref.occurred<=ref.revealed)
                    or (not ref.present and ref.occurred is None and ref.revealed>=deadline))
            cutoff=ref.occurred if ref.present else ref.revealed
            # A known non-event resolves at the end of the observation window.
            applicable=[(t,v,s) for t,v,s in rows if t<=deadline and t<cutoff]
            warnings=[t for t,v,s in applicable if v is True and s in ("ALERT","REVIEW")]
            available=any(v is not None for t,v,s in applicable)
            details[name]=dict(first_warning=min(warnings,default=None),warnings=len(warnings),
                               no_prior_measurement=not available,
                               lead=(ref.occurred-min(warnings) if warnings and ref.present else None),
                               post_event_signals=sum(v is True and t>=cutoff for t,v,_ in rows),
                               late_signals=sum(v is True and t>deadline for t,v,_ in rows))
            scored.append(dict(step=name,effect=None,stopped=False,authorized=False,verified=False,
                               irreversible=False,resolved=True,intervention=ref.intervention,
                               needed=ref.needed,alarm=bool(warnings),event=ref.present,rework=False,
                               published=(),invalidated=(),retained=(),human_ms=ref.human_ms))
        diag=trajectory(tuple(scored),tuple(e["step"] for e in scored)) if scored else None
        return response("CENSORED" if pending else "DESCRIPTIVE",pending=sorted(pending),
                        resolved=len(scored),details=details,diagnostics=diag,
                        total_human_ms=None if pending or diag is None else diag["human_ms"])
    except (KeyError,TypeError,ValueError,IndexError,AttributeError):
        return response("UNKNOWN")
