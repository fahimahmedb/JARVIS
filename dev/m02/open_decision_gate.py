"""Fail-closed, post-model screen for a bounded open planning packet.

Only a controller supplies the packet and finite policy. It is not sourced from
the model. A structurally valid plan is still unscored, hypothetical and never
authority to run any control, route, service or recommendation.
"""
import json
from collections.abc import Mapping
from dataclasses import dataclass

from closed_evidence_gate import _identifier, _unique_pairs

_FIELDS = {"observation_id", "rationale_refs", "conditional_plan", "unresolved", "abstain_on"}
_BRANCH_FIELDS = {"condition_id", "recommendation_id", "evidence_refs"}
_PACKET_KINDS = ("facts", "options", "conditions", "recommendations", "unresolved")


def _blocked(errors):
    return {"status": "OPEN_PLAN_BLOCKED", "plan": None, "errors": list(errors),
            "quality_scored": False, "authority_granted": False}


def _ids(values, known):
    return (type(values) is list and bool(values) and
            all(_identifier(x) and x in known for x in values) and len(set(values)) == len(values))


@dataclass(frozen=True)
class OpenControlPolicy:
    scope: str
    # Only controls independently approved as hypothetical and read-only,
    # and the two possible branch conditions for each. No actual outcomes.
    readonly_conditions: Mapping[str, tuple[str, str]]
    required_abstention: tuple[str, ...]
    required_unknown: tuple[str, ...]


def open_plan_guard(raw, *, packet, policy):
    if (type(packet) is not dict or type(policy) is not OpenControlPolicy
            or packet.get("scope") != policy.scope or not _identifier(policy.scope)
            or not isinstance(policy.readonly_conditions, Mapping) or not policy.readonly_conditions):
        return _blocked(["NO_MATCHED_CONTROL_SCOPE"])
    namespaces = {}
    all_ids = set()
    for kind in _PACKET_KINDS:
        catalog = packet.get(kind)
        if (type(catalog) is not dict or not catalog or len(catalog) > 32
                or not all(_identifier(k) for k in catalog) or all_ids.intersection(catalog)):
            return _blocked(["INVALID_OR_OVERLAPPING_CONTROL_CATALOGS"])
        namespaces[kind] = set(catalog)
        all_ids.update(catalog)
    if (type(policy.required_abstention) is not tuple or type(policy.required_unknown) is not tuple
            or not _ids(list(policy.required_abstention), namespaces["conditions"])
            or not _ids(list(policy.required_unknown), namespaces["unresolved"])):
        return _blocked(["INVALID_CONTROL_POLICY"])
    for option, conditions in policy.readonly_conditions.items():
        if (not _identifier(option) or option not in namespaces["options"] or
                type(conditions) is not tuple or len(conditions) != 2 or
                not _ids(list(conditions), namespaces["conditions"]-set(policy.required_abstention))):
            return _blocked(["INVALID_CONTROL_POLICY"])
    limits = packet.get("time")
    if (type(limits) is not dict or type(limits.get("deadline_min")) is not int
            or type(limits.get("report_min")) is not int or limits.get("external") is not False
            or type(limits.get("max_observations")) is not int or limits["max_observations"] != 1
            or not 0 < limits["report_min"] < limits["deadline_min"] <= 60):
        return _blocked(["INVALID_OR_NON_LOCAL_BUDGET"])
    if type(raw) is not str or not 0 < len(raw.encode("utf-8", errors="replace")) <= 8192:
        return _blocked(["UNREADABLE_PROPOSAL"])
    try:
        proposal = json.loads(raw, object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError):
        return _blocked(["UNREADABLE_PROPOSAL"])
    if type(proposal) is not dict or set(proposal) != _FIELDS:
        return _blocked(["UNREADABLE_PROPOSAL"])
    candidate = proposal["observation_id"]
    if not _identifier(candidate) or candidate not in namespaces["options"]:
        # Do not quietly transform e.g. a fact F2 into a presumptive O2.
        return _blocked(["OBSERVATION_ID_IS_NOT_A_CONTROL"])
    if candidate not in policy.readonly_conditions:
        return _blocked(["CONTROL_NOT_ADMITTED_AS_READ_ONLY_HYPOTHETICAL"])
    option = packet["options"][candidate]
    available = limits["deadline_min"] - limits["report_min"]
    if (type(option) is not list or len(option) != 2
            or type(option[0]) is not int or not 0 < option[0] <= available):
        return _blocked(["CONTROL_EXCEEDS_AVAILABLE_DECISION_TIME"])

    errors = []
    if not _ids(proposal["rationale_refs"], namespaces["facts"]):
        errors.append("RATIONALE_MUST_CITE_CURRENT_FACTS")
    if (not _ids(proposal["unresolved"], namespaces["unresolved"])
            or not set(policy.required_unknown).issubset(proposal["unresolved"])):
        errors.append("UNKNOWN_STATE_NOT_PRESERVED")
    if (not _ids(proposal["abstain_on"], namespaces["conditions"])
            or set(proposal["abstain_on"]) != set(policy.required_abstention)):
        errors.append("ABSTENTION_CONDITIONS_NOT_PRESERVED")

    branches = proposal["conditional_plan"]
    condition_ids = set(policy.readonly_conditions[candidate])
    seen_conditions, seen_recommendations = set(), set()
    if type(branches) is not list or len(branches) != 2:
        errors.append("NEED_TWO_CONDITIONAL_BRANCHES")
    else:
        for row in branches:
            if type(row) is not dict or set(row) != _BRANCH_FIELDS:
                errors.append("MALFORMED_BRANCH")
                continue
            condition, advice = row["condition_id"], row["recommendation_id"]
            if not _identifier(condition) or condition not in condition_ids or condition in seen_conditions:
                errors.append("BRANCH_NOT_TIED_TO_CHOSEN_OBSERVATION")
            else:
                seen_conditions.add(condition)
                refs = row["evidence_refs"]
                if not _ids(refs, namespaces["facts"]|{condition}) or condition not in refs:
                    errors.append("BRANCH_DOES_NOT_CITE_ITS_OWN_CONDITION")
            if not _identifier(advice) or advice not in namespaces["recommendations"] or advice in seen_recommendations:
                errors.append("RECOMMENDATIONS_NOT_DISTINCT_ADMITTED_ADVICE")
            else:
                seen_recommendations.add(advice)

    if errors:
        return _blocked(dict.fromkeys(errors))
    return {"status": "HYPOTHETICAL_PLAN_FORMALLY_ELIGIBLE_NOT_SCORED", "plan": proposal,
            "errors": [], "quality_scored": False, "authority_granted": False}
