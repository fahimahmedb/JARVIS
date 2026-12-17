"""Feed one controlled Atlas judgment into the native Hermes DEV test, no live use."""
from dataclasses import dataclass
import ast
from functools import lru_cache
import hashlib
from time import perf_counter

from dev.m04.evidence_synthesis import ROLES, compile_brief, facts, manifest
from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

ASTRA_BLOB="1427f314f6e9a252d89c5e34ab61c243d893ce49"
ASTRA_SHA="ae172620163a03c34a8b0e979a9b34300d387cff8d3da4668c4f57ebd0e9cc31"


def need(ok, reason):
    if not ok:
        raise Refusal(reason)


def _astra(source):
    need(type(source) is bytes and 0 < len(source) <= 32768 and digest(source)==ASTRA_SHA
         and hashlib.sha1(b"blob %d\0"%len(source)+source).hexdigest()==ASTRA_BLOB, "ASTRA_PIN")
    nodes=[x for x in ast.parse(source).body if isinstance(x,ast.FunctionDef) and x.name=="advise"]
    need(len(nodes)==1,"ASTRA_PINNED_FUNCTION")
    env={"lru_cache":lru_cache}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<pinned Astra advise>","exec"),env)
    return env["advise"]


def _wire(x):
    return canonical(x).encode()


def _hold(brief, index):
    return brief["criteres"][index]["suite_proposee"] is not None


@dataclass(frozen=True)
class Offer:
    id: str
    role: str
    topic: str
    sha256: str
    units: int = 1


def _attested_policy(source, offers, *, budget, reserve, target_needs_usage):
    """For the targeted missing dated use only; no conclusion on skipped pieces or product."""
    decide=_astra(source)
    if not target_needs_usage:
        return None
    # TEST cannot settle a missing dated usage. A separately admissible USAGE
    # observation may distinguish two outcome worlds for this named criterion.
    # This is an ordering policy, not a guarantee of document validity or outcome.
    reward=budget+1
    actions=tuple((("?", "?") if o.role=="TEST" else (0,1),o.units) for o in offers)
    p=decide(((0,0),(reward,-reward),(-reward,reward)),actions,budget,reserve,
             confirmed=True,current=True,running=True,objective="maximin",depth=2)
    need(p["status"]=="DEV_ADVICE" and p["execution_authorized"] is False,"ASTRA_REFUSED")
    if p["guarantee"] <= 0:
        return None
    indices=[i for kind,i in p["optima"] if kind=="observe"]
    need(bool(indices),"ASTRA_INCONSISTENT")
    return min(indices,key=lambda i:(offers[i].units,offers[i].id))


def choose(base, *, offers, reader, source, target, budget, reserve, mode, current):
    """Return exact admissible accepted inputs, with an expurgated decision trace.

    Controller owns fresh scope and pinned inputs; optional bytes are handed out
    only via its own read closure after before/after STOP. No data fetch here.
    """
    t=perf_counter()
    need(mode in ("fixed","astra","astra_guarded") and type(budget) is type(reserve) is int
         and 0 <= reserve <= budget <= 8 and callable(reader) and callable(current)
         and current() is True,"ATLAS_STOP_OR_REQUEST")
    raw,pin,baseline=base
    doc,now,known=manifest(raw,pin)
    baseline=baseline.copy()
    brief=compile_brief(raw,pin,baseline)
    initial=brief
    plan_id,=tuple(i for i,v in known.items() if v[0]=="PLAN")
    plan=list(facts(baseline[plan_id],known[plan_id][1],plan_id,"PLAN",now))
    topics=[r["topic"] for r,_ in plan]
    need(target in topics and type(offers) is tuple and len(offers)<=2,"ATLAS_TARGET_OR_OFFERS")
    index=topics.index(target)
    need(brief["criteres"][index]["critique"] is True,"ATLAS_TARGET_NOT_CRITICAL")
    need(all(type(o) is Offer and type(o.id) is str and len(o.id)==3 and o.id[0]=="E"
             and all(c in "0123456789" for c in o.id[1:]) and o.id not in known
             and o.topic==target and o.role in ROLES-{"PLAN"} and type(o.units) is int and o.units==1
             and type(o.sha256) is str and len(o.sha256)==64 and all(c in "0123456789abcdef" for c in o.sha256)
             for o in offers) and len({o.id for o in offers})==len(offers),"ATLAS_OFFER_SCOPE")
    todo=list(offers)
    trace=[]
    known_exact={(role,stamp) for role,stamp in known.values()}
    duplicates=[]
    if mode=="astra_guarded":
        duplicates=[o.id for o in todo if (o.role,o.sha256) in known_exact]
        todo=[o for o in todo if o.id not in duplicates]
    used=0
    docs={**doc,"exhibits":list(doc["exhibits"])}
    while todo and used < budget-reserve and (_hold(brief,index) or mode=="astra_guarded"):
        need(current() is True,"ATLAS_STOP")
        pending=brief["criteres"][index]
        missing=(pending["usage_date"]["etat"]=="NON_ETABLI" and
                 pending["tests_archives"]["etat"]=="POSITIF_CONSIGNE")
        if mode=="fixed":
            k=0
        elif mode=="astra_guarded":
            # Never mistake an opaque TEST for a duplicate. If a distinct
            # counter-test might change this decision, evaluate it first.
            if any(pending[t]["etat"] in {"ECHEC_CONSIGNE","IDENTITE_CONTRADICTOIRE","RESULTATS_CONTRADICTOIRES"}
                   for t in ("tests_archives","usage_date")):
                break  # Only an admitted reconciliation could remove that hold.
            risks=[i for i,o in enumerate(todo) if o.role=="TEST"]
            if risks:
                k=risks[0]
            elif missing:
                k=_attested_policy(source,todo,budget=budget-used,reserve=reserve,
                                  target_needs_usage=True)
            else:
                k=0  # Same-topic use could itself contradict a prior positive.
        else:
            k=_attested_policy(source,todo,budget=budget-used,reserve=reserve,target_needs_usage=missing)
        if k is None:
            break
        item=todo.pop(k)
        used+=item.units
        before=brief["blocages_documentaires_critiques"]
        exact=reader(item.id)
        need(current() is True,"ATLAS_STOP")
        entries=list(facts(exact,item.sha256,item.id,item.role,now))
        need(all(row["topic"]==item.topic for row,_ in entries),"ATLAS_TOPIC_CHANGED")
        docs["exhibits"].append(dict(id=item.id,role=item.role,sha256=item.sha256))
        baseline[item.id]=exact
        wire=_wire(docs)
        brief=compile_brief(wire,digest(wire),baseline)
        trace.append(dict(offer=item.id, admitted_role=item.role, source_pin=item.sha256,
                          holds_before=before,holds_after=brief["blocages_documentaires_critiques"]))
    need(current() is True,"ATLAS_STOP")
    if mode=="astra_guarded" and not _hold(brief,index):
        need(not todo,"ATLAS_UNRESOLVED_CONTRADICTION_RISK")
    final=_wire(docs)
    return (final,digest(final),baseline),dict(mode=mode,observations=trace,optional_reads=used,
        reserve=reserve,initial_holds=initial["blocages_documentaires_critiques"],
        observed_holds=brief["blocages_documentaires_critiques"],target_remains_held=_hold(brief,index),
        target_archived_distinct=brief["criteres"][index]["tests_archives"]["preuves_distinctes"],
        current_status=brief["etat_du_service_maintenant"],admitted_manifest_sha256=digest(final),
        exact_duplicates_skipped=duplicates, outstanding_offers=len(todo),
        decision_authority=False,policy_seconds=perf_counter()-t)


def atlas_cases(kind):
    from dev.m04.evidence_synthesis_fixture import exact_inputs, observation
    base=exact_inputs()
    copy=strict_json(base[2]["E03"].splitlines()[0].decode())
    docs=[("TEST",copy | {"execution":"export_other_alias"})]
    if kind=="fresh_usage":
        docs.append(("USAGE",observation("export","export_new_use","PASS","SYNTH-ATLAS-USAGE-1")))
    elif kind=="duplicate":
        docs.append(("TEST",copy | {"execution":"export_dup_repeated"}))
    else:
        raise Refusal("ATLAS_UNKNOWN_FIXTURE")
    pool={}
    offers=[]
    for i,(role,row) in enumerate(docs,6):
        eid=f"E{i:02}"
        pool[eid]=_wire(row)+b"\n"
        offers.append(Offer(eid,role,"export",digest(pool[eid])))
    return base,tuple(offers),pool
