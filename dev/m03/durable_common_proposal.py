"""Opt-in DEV: one possible proposal offer survives a controller crash.

Uses the existing native Store journal, not a second file/queue or a
document lease. The marker means possibly offered, never DONE or delivery.
Only the exact common marker pilot may use these functions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from dev.m03 import scoped_proposal_ipc as ipc
from dev.m03 import scoped_signed_question as q
from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

EVENT = "M03_COMMON_PROPOSAL_OFFER_RESERVED"
CHECKPOINT = "M03_COMMON_PROPOSAL_VERIFIED"
CHECKPOINT_SCHEMA = "JARVIS-M03-VERIFIED-PROPOSAL-CHECKPOINT-DEV/1"
SCHEMA = "JARVIS-M03-POSSIBLE-PROPOSAL-OFFER-DEV/1"


@dataclass(frozen=True, repr=False)
class FixtureWorkAllowance:
    """Logical fixture units, never an inferencing/host entitlement."""
    total: int
    verification_reserve: int
    mode: str


_ESTIMATES = {"DIRECT_FIXTURE":2, "PARALLEL_HYPOTHETICAL":4}


def assessed_fixture_allowance(allowance):
    """Fixed estimates for this closed fixture; no resource access."""
    if (type(allowance) is not FixtureWorkAllowance
            or type(allowance.total) is not int or type(allowance.verification_reserve) is not int
            or not 1<=allowance.verification_reserve<=allowance.total<=16
            or type(allowance.mode) is not str or allowance.mode not in _ESTIMATES):
        raise Refusal("M03_FIXTURE_ALLOWANCE_INVALID")
    estimate=_ESTIMATES[allowance.mode]
    if estimate>allowance.total-allowance.verification_reserve:
        return "PARK_RESERVE_PROTECTED",estimate
    if allowance.mode!="DIRECT_FIXTURE":
        return "PARK_MODE_NOT_QUALIFIED",estimate
    return "DIRECT_ADMISSIBLE",estimate


def _planned_terms(allowance):
    if allowance is None:
        return None
    status,estimate=assessed_fixture_allowance(allowance)
    return ((allowance.total,allowance.verification_reserve,allowance.mode,estimate)
            if status=="DIRECT_ADMISSIBLE" else False)


def _budget_record(terms):
    if terms is None:
        return None
    total,reserve,mode,estimate=terms
    return dict(total=total,verification_reserve=reserve,mode=mode,reserved_work=estimate)


def _budget_terms(raw):
    keys={"total","verification_reserve","mode","reserved_work"}
    if type(raw) is not dict or set(raw)!=keys:
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER")
    try:
        terms=_planned_terms(FixtureWorkAllowance(raw["total"],raw["verification_reserve"],raw["mode"]))
    except Refusal as exc:
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER") from exc
    if terms is False or type(raw["reserved_work"]) is not int or raw["reserved_work"]!=terms[-1]:
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER")
    return terms


@dataclass(frozen=True, repr=False)
class DurableOffer:
    _ticket: ipc.ProposalTicket
    _purpose: str
    _exchange: str
    _work_terms: tuple | None = None


def _purpose(controller,fence,readback):
    if (fence._scope_tx_cookie is None or not fence.db.in_transaction
            or controller.task_id!=q.PILOT_TASK or controller.request_sha256!=q.PILOT_REQUEST
            or readback.get("receipt_sha256")!=q.PILOT_RECEIPT):
        raise Refusal("M03_DURABLE_OFFER_NOT_AVAILABLE")
    return digest(canonical([SCHEMA,controller.project,controller.task_id,
                    q._admission_identity(controller,fence),q.PILOT_RECEIPT,"git.source"]).encode())


def _event_entry(fence,controller,purpose):
    rows=fence.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                          (controller.task_id,EVENT)).fetchall()
    if not rows:
        return None
    if len(rows)!=1:
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER")
    raw=rows[0][0]
    detail=strict_json(raw)
    keys={"schema","purpose_sha256","exchange_sha256"}
    if (type(detail) is not dict or set(detail) not in (keys,keys|{"logical_allowance"})
            or detail["schema"]!=SCHEMA or detail["purpose_sha256"]!=purpose
            or not q._hex(detail["exchange_sha256"],64) or canonical(detail)!=raw):
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER")
    if "logical_allowance" in detail:
        _budget_terms(detail["logical_allowance"])
    return detail


def _event(fence,controller,purpose):
    entry=_event_entry(fence,controller,purpose)
    return None if entry is None else entry["exchange_sha256"]


def _same_reservation(fence,controller,purpose,offer):
    entry=_event_entry(fence,controller,purpose)
    return (entry is not None and entry["exchange_sha256"]==offer._exchange
            and entry.get("logical_allowance")==_budget_record(offer._work_terms))


def committed_fixture_allowance(controller,fence,readback):
    """The committed engagement survives process exit; it is not measured cost."""
    entry=_event_entry(fence,controller,_purpose(controller,fence,readback))
    if entry is None or "logical_allowance" not in entry:
        return None
    budget=entry["logical_allowance"]
    return dict(**budget,remaining_unreserved=budget["total"]-budget["reserved_work"]-budget["verification_reserve"],
                possible_offer_only=True,actual_runtime_cost_measured=False)


def prepare(controller,view,fence,*,fixture_allowance=None,**context):
    terms=_planned_terms(fixture_allowance)
    if terms is False:
        return None  # no proposal payload or access to the advice path
    purpose=_purpose(controller,fence,context["current_readback"])
    if _event(fence,controller,purpose) is not None:
        return None
    ticket=ipc.prepare_worker_proposal(controller,view,fence,**context,common_marker_pilot=True)
    return None if ticket is None else DurableOffer(ticket,purpose,ticket._digest,terms)


def reserve(offer,controller,view,fence,**context):
    """Call under a fresh writer transaction. Does not output worker bytes."""
    if type(offer) is not DurableOffer:
        return False
    purpose=_purpose(controller,fence,context["current_readback"])
    if (purpose!=offer._purpose or _event(fence,controller,purpose) is not None
            or q.revalidate_signed_question_basis(offer._ticket._basis,controller,view,fence,
                   **context,common_marker_pilot=True) is None):
        return False
    # Recording before any byte is issued also covers power loss between
    # COMMIT and output: the next controller must not assume no effect.
    fields=dict(schema=SCHEMA,purpose_sha256=purpose,exchange_sha256=offer._exchange)
    if offer._work_terms is not None:
        allowance=_budget_record(offer._work_terms)
        if _budget_terms(allowance)!=offer._work_terms:
            raise Refusal("M03_FIXTURE_ALLOWANCE_INVALID")
        fields["logical_allowance"]=allowance
    fence.event(EVENT,controller.task_id,**fields)
    return True


def take_after_commit(offer,controller,view,fence,**context):
    """One local frame after durable commit and another current-right check."""
    if type(offer) is not DurableOffer or fence.db.in_transaction or view.db.in_transaction:
        return None
    with fence.tx():
        purpose=_purpose(controller,fence,context["current_readback"])
        if (purpose!=offer._purpose or not _same_reservation(fence,controller,purpose,offer)
                or q.revalidate_signed_question_basis(offer._ticket._basis,controller,view,fence,
                       **context,common_marker_pilot=True) is None):
            return None
        return offer._ticket.take_worker_request()


def finish(offer,controller,view,fence,*,worker_reply,checkpoint=False,**context):
    """Check once; optionally checkpoint the non-authorizing result, never deliver."""
    if type(offer) is not DurableOffer:
        return None
    purpose=_purpose(controller,fence,context["current_readback"])
    if purpose!=offer._purpose or not _same_reservation(fence,controller,purpose,offer):
        return None
    checked=ipc.finish_worker_proposal(offer._ticket,controller,view,fence,worker_reply=worker_reply,
                                       **context,common_marker_pilot=True)
    if checked is None or checkpoint is not True:
        return checked
    if fence.db.execute("SELECT 1 FROM events WHERE task_id=? AND kind=?",
                        (controller.task_id,CHECKPOINT)).fetchone() is not None:
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER")
    proposal=canonical(checked["advice"])
    if len(proposal.encode())>2048 or context["may_release"]() is not True:
        return None
    fence.event(CHECKPOINT,controller.task_id,schema=CHECKPOINT_SCHEMA,purpose_sha256=purpose,
                exchange_sha256=offer._exchange,question_sha256=digest(context["signed_question"]),
                signed_read_sha256=digest(context["signed_read"]),authority_revision=context["authority_revision"],
                proposal=proposal,proposal_sha256=digest(proposal.encode()))
    return checked


def _checkpoint(controller,fence,context):
    purpose=_purpose(controller,fence,context["current_readback"])
    exchange=_event(fence,controller,purpose)
    rows=fence.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                          (controller.task_id,CHECKPOINT)).fetchall()
    if not rows:
        return None
    if len(rows)!=1 or exchange is None:
        raise Refusal("M03_AMBIGUOUS_DURABLE_OFFER")
    raw=rows[0][0]
    row=strict_json(raw)
    expected=dict(schema=CHECKPOINT_SCHEMA,purpose_sha256=purpose,exchange_sha256=exchange,
                  question_sha256=digest(context["signed_question"]),signed_read_sha256=digest(context["signed_read"]),
                  authority_revision=context["authority_revision"])
    if (type(row) is not dict or set(row)!={*expected,"proposal","proposal_sha256"}
            or any(row[k]!=v for k,v in expected.items()) or type(row["proposal"]) is not str
            or not 1<=len(row["proposal"].encode())<=2048
            or digest(row["proposal"].encode())!=row["proposal_sha256"] or canonical(row)!=raw):
        return None
    return row


def recover_checked(controller,view,fence,**context):
    """Revalidate a checkpoint after restart, never repeat its computation.

    Keep both snapshots short. A saved result is non-authorizing evidence,
    not a delivery instruction; another recipient or a new STOP cannot
    revive it. The caller must still check its own final delivery right.
    """
    if view.db.in_transaction or fence.db.in_transaction:
        return None
    try:
        with fence.tx():
            old=_checkpoint(controller,fence,context)
            if old is None:
                return None
            fresh=q.capture_signed_question_basis(controller,view,fence,**context,common_marker_pilot=True)
            if fresh is None:
                return None
        with fence.tx():
            if _checkpoint(controller,fence,context)!=old:
                return None
            return q.check_deferred_scoped_proposal(fresh,controller,view,fence,**context,
                common_marker_pilot=True,proposal=old["proposal"])
    except (Refusal,ValueError,TypeError,RuntimeError,OSError):
        return None
