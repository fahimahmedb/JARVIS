"""M02 takes authenticated M04 evidence seriously before proposing any action."""
from dev.m04.authorized_decision_facts import SCHEMA, for_decision
from dev.m04.bound_tool_advice import active
from jarvis.core import Refusal, canonical
from jarvis.model import strict_json

_NO_MODEL = object()


def _none(reason):
    return {"status": reason, "advice": None, "authority_granted": False}


def _reference_for_packet(packet, tool):
    if packet is None:
        return None, "COUNTS_ONLY"
    if packet.get("schema") != SCHEMA or len(packet.get("tools", ())) != 1:
        return None, "FACTS_NOT_AVAILABLE"
    subject = packet["tools"][0]
    if subject["tool"] != tool or subject["observed_use"] != "NON_ETABLI":
        return None, "FACTS_NOT_AVAILABLE"
    archived = subject["archived_tests"]
    state = archived["state"]
    if state == "IDENTITE_CONTRADICTOIRE":
        # A conflicting identity is not evidence of two independent tests.
        return None, "ABSTAIN_VERIFY_OBSERVATION_IDENTITY"
    action = {
        "RESULTATS_CONTRADICTOIRES": "RECONCILE_SOURCE_TEST",
        "POSITIF_CONSIGNE": "VERIFY_REAL_PILOT_USE",
    }.get(state)
    if action is None or not archived["references"]:
        return None, "ABSTAIN_NEED_ARCHIVED_TEST_EVIDENCE"
    if state == "RESULTATS_CONTRADICTOIRES" and {r["constat"] for r in archived["references"]} != {"PASS", "FAIL"}:
        return None, "FACTS_NOT_AVAILABLE"
    return {"action": action, "tool": tool,
            "evidence": [r["ref"].copy() for r in archived["references"]],
            "usage": "NON_ETABLI"}, None


def after_authorized_readback(admitted, native_recheck, *, tool, may_release, proposal=_NO_MODEL):
    """Use M04's single authenticated reads of the same received facts.

    For a closed known case, the caller may explicitly ask for the no-model
    reference. When a proposal is supplied, do not auto-correct/substitute it;
    return nothing on a mismatch. A proposal is never authority/permission.
    """
    try:
        packet = for_decision(admitted, native_recheck, requested_tools=(tool,), may_release=may_release)
    except Refusal:
        return _none("FACTS_NOT_AVAILABLE")
    reference, blocked = _reference_for_packet(packet, tool)
    if blocked is not None:
        return _none(blocked)
    if proposal is not _NO_MODEL:
        try:
            if type(proposal) is not str or not (1 <= len(proposal.encode("utf-8")) <= 2048):
                return _none("PROPOSAL_MALFORMED")
            proposed = strict_json(proposal)
        except (ValueError, Refusal, TypeError, RecursionError, UnicodeError):
            return _none("PROPOSAL_MALFORMED")
        if type(proposed) is not dict or set(proposed) != set(reference):
            return _none("PROPOSAL_MALFORMED")
        if canonical(proposed) != canonical(reference):
            return _none("PROPOSAL_CONTRADICTS_VERIFIED_FACTS")
    if not active(may_release):
        return _none("NO_CURRENT_RELEASE")
    return {"status": "NON_AUTHORIZING_ADVICE", "advice": reference,
            "origin": "VERIFIED_NO_MODEL_RULE" if proposal is _NO_MODEL else "CHECKED_PROPOSAL",
            "authority_granted": False}


def after_deferred_calculation(basis, controller, view, fence, *, authority_revision,
                               signed_read, current_readback, checkpoint_dir, may_release,
                               tool, proposal):
    """Apply the opinion after a fresh readback fence, not during inference.

    This requires a proposal: there is no automatic fallback after a stale,
    refused or incorrect opinion. Neither an old resolver nor an old authority
    callback is carried across the long calculation.
    """
    # Local import lets existing consumers of the immediate path keep their
    # current M03 pin until they adopt the separate deferred contract.
    from jarvis.authorized_advice_readback import COUNT_ONLY, revalidate_advice_basis

    try:
        released = revalidate_advice_basis(
            basis, controller, view, fence, authority_revision=authority_revision,
            signed_read=signed_read, current_readback=current_readback, checkpoint_dir=checkpoint_dir,
            may_release=may_release,
        )
    except Refusal:
        return _none("READBACK_REFUSED")
    if released.status == COUNT_ONLY:
        return _none("COUNTS_ONLY")
    return after_authorized_readback(released, current_readback, tool=tool,
                                     may_release=may_release, proposal=proposal)
