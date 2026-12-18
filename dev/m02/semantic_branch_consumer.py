"""Fiction-only semantic consistency step over controller-verified evidence.

Accept no facts from proposal text. A caller must first verify the signed
question/current readback and supply the typed observations it trusts. This
module does not parse a document, authenticate a receipt, replace a proposal,
admit work, or send an opinion. A passing result means compatibility with the
declared condition, requisites and observations only, never general truth.
"""
from dataclasses import dataclass
import re

from anchor_reference_protocol import review_reference_shape
from closed_evidence_gate import _identifier

_HEX = re.compile(r"[0-9a-f]{64}\Z")
_MAX_ROWS = 32


@dataclass(frozen=True)
class Scope:
    project: str
    task: str
    source_version: str
    request_sha256: str
    receipt_sha256: str
    authority_revision: int


@dataclass(frozen=True)
class Fact:
    reference: str
    scope: Scope
    condition: str
    property: str
    value: str | bool | None
    state: str
    evidence_sha256: str


@dataclass(frozen=True)
class Requirement:
    property: str
    equals: str | bool


def _hex(value):
    return type(value) is str and _HEX.fullmatch(value) is not None


def _scope(value):
    return (type(value) is Scope and _identifier(value.project) and _identifier(value.task)
            and _identifier(value.source_version) and _hex(value.request_sha256) and _hex(value.receipt_sha256)
            and type(value.authority_revision) is int and 0 <= value.authority_revision <= 2**31-1)


def _literal(value):
    return type(value) is bool or _identifier(value)


def _encoded(value):
    return type(value), value


def _fresh(current, scope):
    try:
        return callable(current) and current(scope) is True
    except (ValueError, KeyError, TypeError, OSError):
        return False


def _block(code):
    return {"status":"OPEN_PLAN_BLOCKED", "errors":[code], "plan":None,
            "compatibility_checked":False, "quality_scored":False, "authority_granted":False}


def _inputs(conditions, requirements, facts):
    return (type(conditions) is dict and 1 <= len(conditions) <= _MAX_ROWS
            and all(_identifier(c) and _identifier(p) for c,p in conditions.items())
            and type(requirements) is dict and 1 <= len(requirements) <= _MAX_ROWS
            and all(_identifier(a) and type(req) is Requirement and _identifier(req.property)
                    and _literal(req.equals) for a,req in requirements.items())
            and type(facts) is tuple and len(facts) <= _MAX_ROWS
            and all(type(f) is Fact and _identifier(f.reference) and _scope(f.scope)
                    and _identifier(f.condition) and _identifier(f.property) and _hex(f.evidence_sha256)
                    and type(f.state) is str and (f.state=="OBSERVED" and _literal(f.value) or
                         f.state=="UNKNOWN" and f.value is None) for f in facts)
            and len({f.reference for f in facts}) == len(facts))


def review_compatible_branch_plan(raw, *, packet, branch_policy, scope, conditions,
                                  requirements, facts, current):
    """Reuse the exact shape guard, then compare cited evidence to actions.

    scope is independently retained by the controller, not inferred from the
    model, the question wording, a reference or a count. conditions maps an
    admitted condition id to the name of the property the branch turns on.
    requirements maps an action id to a necessary observed property/value.
    facts are typed observations from that caller, not from model output.
    If anything is missing or conflicting, withhold the whole plan unchanged.
    """
    if not _scope(scope) or not _fresh(current,scope):
        return _block("NO_CURRENT_TRUSTED_SCOPE")
    previous = review_reference_shape(raw,packet=packet,policy=branch_policy)
    if previous["plan"] is None:
        return {**previous,"compatibility_checked":False}
    if not _inputs(conditions,requirements,facts):
        return _block("INVALID_TYPED_EVIDENCE_CONTRACT")
    # Reject ambiguous duplicates instead of collapsing or choosing one.
    indexed={f.reference:f for f in facts}
    for row in previous["plan"]["conditional_plan"]:
        condition=row["condition_id"]
        action=row["recommendation_id"]
        ref=row["evidence_refs"][1]
        property_name=conditions.get(condition)
        needed=requirements.get(action)
        if property_name is None or needed is None or needed.property != property_name:
            return _block("ACTION_OR_BRANCH_LACKS_APPLICABLE_REQUIREMENT")
        fact=indexed.get(ref)
        if fact is None or fact.scope != scope:
            return _block("CITATION_NOT_IN_CURRENT_RECEIPT_SCOPE")
        if fact.condition != condition or fact.property != property_name:
            return _block("CITATION_DOES_NOT_ANSWER_THIS_BRANCH_PROPERTY")
        if fact.state != "OBSERVED":
            return _block("CITATION_IS_NOT_AN_OBSERVED_FACT")
        plausible={_encoded(f.value) for f in facts if f.scope == scope and f.condition == condition
                   and f.property == property_name and f.state == "OBSERVED"}
        if len(plausible) > 1:
            return _block("CURRENT_EVIDENCE_CONFLICTS_ON_BRANCH_PROPERTY")
        if _encoded(fact.value) != _encoded(needed.equals):
            return _block("CITED_FACT_CONTRADICTS_ACTION")
    if not _fresh(current,scope):
        return _block("SCOPE_CHANGED_DURING_COMPATIBILITY_CHECK")
    return {"status":"BRANCH_ACTIONS_COMPATIBLE_WITH_VERIFIED_FACTS_DEV_ONLY",
            "errors":[], "plan":previous["plan"], "compatibility_checked":True,
            "quality_scored":False, "authority_granted":False}
