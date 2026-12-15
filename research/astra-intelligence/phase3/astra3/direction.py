"""S08/S09: read-only strategic deltas and delayed outcomes, never effect requests."""
from dataclasses import dataclass

from astra2.board import fingerprint
from astra2.evaluation import trajectory
from astra2.strategy import alternatives, impact, label, natural, require


def response(status, **extra):
    return dict(status=status, execution_authorized=False, promotion=False, **extra)


def revise(before, after, *, compare, worlds, utilities, unit, reversible, confirmed,
           current, running, preference=None):
    """Controller provides two independently witnessed (Frame, board.review) pairs.
    A change of priority is not a change of completed artifacts. Check both DAGs.
    """
    if running is False:
        return response("STOP")
    if running is not True or confirmed is not True or current is not True:
        return response("UNKNOWN")
    try:
        old,prior=before
        new,active=after
        require(old.project==new.project and old.tenant==new.tenant and old.snapshot!=new.snapshot
                and old.objective!=new.objective and old.now<=new.now)
        for f,r in (before,after):
            require(r["status"]=="DEV_ADVICE" and r["pin"]==fingerprint(f)
                    and r["execution_authorized"] is False
                    and set(r["completed"])=={c.key for c in f.cards if c.completed})
        require(type(reversible) is dict and type(utilities) is dict
                and reversible.keys()==utilities.keys()=={"continue","reduce","wait","drop"}
                and all(type(x) is bool for x in reversible.values()))
        comparison=compare(worlds=worlds, utilities=utilities,unit=unit,objective_version=new.objective,
                           snapshot_id=new.snapshot,confirmed=confirmed,current=current,
                           running=running,alternatives_fn=alternatives)
        require(comparison["status"]=="DEV_COMPARISON_ONLY"
                and comparison["execution_authorized"] is False)
        left,right=({c.key:c for c in f.cards} for f in (old,new))
        modified=set(left)^set(right)
        for key in left.keys() & right.keys():
            a,b=left[key],right[key]
            def identity(c):
                return (c.evidence,tuple(sorted(c.parents)),c.completed,c.admissible,c.fresh)
            if identity(a)!=identity(b):
                modified.add(key)
        affected=set()
        for cards in (left,right):
            graph={k:c.parents for k,c in cards.items()}
            affected.update(impact(graph,modified & cards.keys())["recheck"])
        acquired=set(prior["completed"])
        retained=acquired & set(active["completed"]) - affected
        invalidated=sorted(acquired-retained)
        needs_proof=sorted(set(invalidated)&set(active["completed"]))
        # An action recommended under both criteria can still be irreversible.
        require(preference in (None,"maximin","minimax_regret"))
        choices=(set(comparison["maximin"]) & set(comparison["minimax_regret"])
                 if preference is None else set(comparison[preference]))
        reversible_choices=sorted(k for k in choices if reversible[k])
        mode=("RECHECK" if needs_proof else "CLARIFY" if not choices else
              "HUMAN" if not reversible_choices else "CONDITIONAL_ONLY")
        return response(mode,retained=sorted(retained), invalidated=invalidated,
                        recheck=needs_proof, obsolete_proposals=sorted(set(prior["plan"])-set(active["plan"])),
                        alternatives=comparison["frontier"],ambiguous=comparison["preference_material"],
                        reversible_candidates=reversible_choices if mode=="CONDITIONAL_ONLY" else [])
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return response("UNKNOWN")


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
