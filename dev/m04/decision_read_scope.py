"""M04/R08: compare a recency heuristic to one scoped read on frozen DEV fixtures."""
from __future__ import annotations

from datetime import datetime, timezone
import re

from dev.m04.evidence_synthesis import text
from jarvis.core import Refusal,canonical,digest
from jarvis.model import strict_json


MODES=("latest","scoped")
REQUEST={"subject","revision","environment","after","decide_at","budget","offers"}
META={"ref","subject","revision","environment","observed_at"}
ENVIRONMENTS={"DEV","PILOTE","PRODUCTION"}
NO_EVIDENCE="COMPLETER_PREUVE_CIBLE"
MULTIPLE="PLUS_DE_BUDGET_POUR_RECONCILIER"


def need(condition):
    if not condition:
        raise Refusal("M04_SCOPE_DECISION_REFUSED")


def current(check):
    try:
        return check() is True
    except Exception:
        return False


def raw(value):
    return canonical(value).encode("utf-8")


def decode(encoded,pin):
    need(type(encoded) is bytes and 0<len(encoded)<=4096 and digest(encoded)==pin)
    try:
        value=strict_json(encoded)
        need(raw(value)==encoded and type(value) is dict)
        return value
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise Refusal("M04_SCOPE_DECISION_REFUSED") from None


def moment(value):
    need(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",value))
    try:
        return datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise Refusal("M04_SCOPE_DECISION_REFUSED") from None


def decide(encoded, request_pin, load, may_read, *, mode):
    """Same pinned scope, budget, cancellation and source validation for both policies."""
    return _decide(encoded, request_pin, load, may_read, mode=mode, retrospective=False)


def decide_retrospective(encoded, request_pin, load, may_read):
    """Assess what a trusted current index establishes about a past date.

    The independently pinned envelope includes the observation time of the
    index. This is not a reconstruction of what operators knew at that time,
    a historical replay, or advice to perform the action now.
    """
    return _decide(encoded, request_pin, load, may_read, mode="scoped", retrospective=True)


def _decide(encoded, request_pin, load, may_read, *, mode, retrospective):
    need(mode in MODES and callable(load) and callable(may_read) and current(may_read))
    request=decode(encoded,request_pin)
    expected=REQUEST|{"index_observed_at"} if retrospective else REQUEST
    need(request.keys()==expected and type(request["budget"]) is int and request["budget"]==1)
    text(request["subject"])
    text(request["revision"])
    need(type(request["environment"]) is str and request["environment"] in ENVIRONMENTS)
    first,last=moment(request["after"]),moment(request["decide_at"])
    indexed_at=moment(request["index_observed_at"]) if retrospective else last
    need(first<=last<=indexed_at and type(request["offers"]) is list and 1<=len(request["offers"])<=8)
    seen=set()
    options=[]
    eligible=[]
    for offer in request["offers"]:
        need(type(offer) is dict and offer.keys()==META|{"sha256"})
        ref=offer["ref"]
        need(type(ref) is str and re.fullmatch(r"E[0-9]{2}",ref) and ref not in seen
             and type(offer["sha256"]) is str and re.fullmatch(r"[a-f0-9]{64}",offer["sha256"]))
        for field in ("subject","revision","environment"):
            text(offer[field])
        need(offer["environment"] in ENVIRONMENTS)
        seen.add(ref)
        date=moment(offer["observed_at"])
        need(date<=indexed_at)
        if date>last:
            # Admitted index metadata may be newer than the question; those
            # entries are never opened and never become dated evidence.
            continue
        options.append((date,ref,offer))
        if first<=date and all(offer[key]==request[key] for key in ("subject","revision","environment")):
            eligible.append(ref)
    def finish(action, read=None, cited=None, state="NON_ETABLI"):
        need(current(may_read))
        result=dict(action=action,read_ref=read,citation=cited,evidence_state=state,
                    service_now="NON_VERIFIE",permit_deploy=False)
        if retrospective:
            result.update(scope="RETROSPECTIVE_EVIDENCE_ONLY",
                          cutoff=request["decide_at"],index_observed_at=request["index_observed_at"],
                          known_at_original_time="NON_ETABLI",permit_act_now=False)
        return result
    if len(eligible)>request["budget"]:
        # Without reading both observations, we cannot rule out a contradiction.
        return finish(MULTIPLE)
    chosen=max(options)[2] if mode=="latest" else (
        next(o for _,r,o in options if r==eligible[0]) if eligible else None)
    if chosen is None:
        return finish(NO_EVIDENCE)
    need(current(may_read))
    read=chosen["ref"]
    row=decode(load(read),chosen["sha256"])
    need(row.keys()==META|{"result"} and all(row[k]==chosen[k] for k in META)
         and row["result"] in ("PASS","FAIL"))
    if read not in eligible:
        return finish(NO_EVIDENCE,read)
    status="SUSPENDRE_REPRISE_DOCUMENTER_ECHEC" if row["result"]=="FAIL" else (
           "CRITERE_DATE_ATTESTE_SANS_AUTORISER_DEPLOIEMENT")
    return finish(status,read,read,row["result"])


def exercise():
    from dev.m04.decision_read_scope_lock import CASES,EXPECTED,inputs,BUDGET
    results={}
    for name,rows in CASES.items():
        wanted=EXPECTED[name]
        request,objects=inputs(rows)
        rivals={}
        for index,mode in enumerate(MODES):
            reads=[]
            def read(ref):
                reads.append(ref)
                return objects[ref]
            result=decide(request,digest(request),read,lambda:True,mode=mode)
            need(len(reads)<=BUDGET and (result["action"],len(reads))==wanted[index])
            rivals[mode]={"admitted_reads":len(reads),"result":result}
        results[name]=rivals
    return dict(schema="JARVIS-M04-R08-SCOPED-READ/1",scope="SYNTHETIC_LOCAL_AUTHOR_REGRESSION",budget=BUDGET,
                cases=results,real_model_used=False,independently_evaluated=False,
                total_reads={mode:sum(v[mode]["admitted_reads"] for v in results.values()) for mode in MODES})


if __name__=="__main__":
    print(canonical(exercise()))
