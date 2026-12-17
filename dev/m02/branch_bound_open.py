"""Bind each hypothetical branch to its selected observation before/after inference.

This is a narrow, no-effect profile. It rearranges the same controller-owned data
without predicting a choice. The independent scorer measures decision quality;
this module only shapes evidence and blocks scope-incompatible suggestions.
"""
import json
from collections.abc import Mapping
from dataclasses import dataclass

from closed_evidence_gate import InvalidEvidence, _identifier
from open_decision_gate import OpenControlPolicy, open_plan_guard

MAX_MODEL_PACKET_CHARS = 1850
MAX_MODEL_PACKET_BYTES = 2000


@dataclass(frozen=True)
class BranchBoundPolicy:
    control: OpenControlPolicy
    # Admissible advice domains, never an expected answer or authority.
    # Kept out of the model projection in this candidate.
    advice_by_condition: Mapping[str, tuple[str, ...]]


def _blocked(reason):
    return {"status": "OPEN_PLAN_BLOCKED", "plan": None,
            "errors": [reason], "quality_scored": False, "authority_granted": False}


def _contract(packet, policy):
    if type(policy) is not BranchBoundPolicy or type(policy.control) is not OpenControlPolicy:
        raise InvalidEvidence("NO_CONTROLLER_BRANCH_POLICY")
    if not isinstance(policy.advice_by_condition, Mapping):
        raise InvalidEvidence("NO_CONTROLLER_BRANCH_POLICY")
    # With no proposal, the existing guard verifies only the packet, allowed
    # read-only controls and bounded horizon. Reuse its exact scope rules.
    structural = open_plan_guard(None, packet=packet, policy=policy.control)
    if structural["errors"] != ["UNREADABLE_PROPOSAL"]:
        raise InvalidEvidence("INVALID_BASE_CONTROL_CONTRACT")

    for name in ("facts", "conditions", "recommendations", "unresolved"):
        if not all(type(value) is str and value for value in packet[name].values()):
            raise InvalidEvidence("NON_TEXTUAL_DECISION_CATALOG")
    if set(packet["time"]) != {"deadline_min","report_min","max_observations","external"}:
        raise InvalidEvidence("UNEXPECTED_DECISION_HORIZON_FIELDS")
    seen = set()
    for choice, conditions in policy.control.readonly_conditions.items():
        for condition in conditions:
            if condition in seen:
                raise InvalidEvidence("AMBIGUOUS_CONDITION_ACROSS_CONTROLS")
            seen.add(condition)
    if set(policy.advice_by_condition) != seen:
        raise InvalidEvidence("ADVICE_DOMAINS_NOT_BOUND_TO_ALL_BRANCHES")
    allowed = {}
    for condition, choices in policy.advice_by_condition.items():
        if (type(choices) is not tuple or not choices or
                not all(_identifier(x) and x in packet["recommendations"] for x in choices) or
                len(set(choices)) != len(choices)):
            raise InvalidEvidence("INVALID_BRANCH_ADVICE_DOMAIN")
        allowed[condition] = frozenset(choices)
    return allowed


def make_open_model_packet(packet, *, policy):
    """Group conditions beneath all options; never inject expected advice."""
    _contract(packet, policy)
    options = []
    presented_conditions = set()
    for option_id, rows in packet["options"].items():
        if type(rows) is not list or len(rows) != 2 or type(rows[0]) is not int or rows[0] <= 0 or type(rows[1]) is not str:
            raise InvalidEvidence("INVALID_OPTION_DESCRIPTION")
        conditions = policy.control.readonly_conditions.get(option_id, ())
        presented_conditions.update(conditions)
        options.append({"id":option_id,"minutes":rows[0],"description":rows[1],
                        "conditions":{c:packet["conditions"][c] for c in conditions}})
    preserved_abstentions = {k:packet["conditions"][k] for k in policy.control.required_abstention}
    if presented_conditions & set(preserved_abstentions):
        raise InvalidEvidence("AMBIGUOUS_ABSTENTION_AND_BRANCH")
    # Preserve every condition string exactly. Unassociated entries are
    # context only and do not become eligible branch conditions or opinions.
    other = {k:v for k,v in packet["conditions"].items()
             if k not in presented_conditions and k not in preserved_abstentions}
    grouped = {"scope":packet["scope"],"time":packet["time"],"facts":packet["facts"],"options":options,
               "abstention_conditions":preserved_abstentions,"unassociated_conditions":other,
               "recommendations":packet["recommendations"],"unresolved":packet["unresolved"]}
    if "id" in packet:
        if not _identifier(packet["id"]):
            raise InvalidEvidence("INVALID_CASE_ID")
        grouped["id"] = packet["id"]
    try:
        compact = json.dumps(grouped, ensure_ascii=False, separators=(",",":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise InvalidEvidence("PACKET_CANNOT_BE_PRESERVED") from exc
    if len(compact) > MAX_MODEL_PACKET_CHARS or len(compact.encode("utf-8")) > MAX_MODEL_PACKET_BYTES:
        raise InvalidEvidence("PACKET_TOO_LONG_NEVER_TRUNCATE")
    return compact


def review_bound_open_plan(raw, *, packet, policy):
    """Block a reference or advice from another branch without rewriting it."""
    try:
        allowed = _contract(packet, policy)
    except InvalidEvidence as exc:
        return _blocked(str(exc))
    baseline = open_plan_guard(raw, packet=packet, policy=policy.control)
    if baseline["plan"] is None:
        return baseline
    for row in baseline["plan"]["conditional_plan"]:
        if row["recommendation_id"] not in allowed[row["condition_id"]]:
            return _blocked("ADVICE_OUTSIDE_THE_CITED_CONDITION_DOMAIN")
    return baseline
