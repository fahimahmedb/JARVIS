#!/usr/bin/env python3
"""Bounded source-derived challenge for PR99 ESCALATE vs M03 T9."""
import re
import sys

# Pins: PR99 supervisor.py 6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de
#       PR99 model.py      2e63ce8b891702331a06efe917f0c867a26dc73c
#       PR99 core.py       287a1b9677028362e1f81f05ed6c474952ae3080

class Refusal(Exception):
    pass

ID = re.compile(r"[0-9a-f]{64}\\Z")

# Exact validate_escalation slice from PR99 core.py.
def validate_escalation(value):
    if not isinstance(value, dict) or set(value) != {"request", "reason", "required_data"}:
        raise Refusal("INVALID_ESCALATION")
    request, reason, required_data = value["request"], value["reason"], value["required_data"]
    try:
        if (not isinstance(request, str) or not request.strip() or len(request.encode("utf-8")) > 512
            or not isinstance(reason, str) or not reason.strip() or len(reason.encode("utf-8")) > 512):
            raise Refusal("INVALID_ESCALATION")
        if not isinstance(required_data, list) or not 1 <= len(required_data) <= 8:
            raise Refusal("INVALID_ESCALATION")
        cleaned = []
        for item in required_data:
            if not isinstance(item, str) or not item.strip() or len(item.encode("utf-8")) > 256:
                raise Refusal("INVALID_ESCALATION")
            cleaned.append(item.strip())
        if len(set(cleaned)) != len(cleaned):
            raise Refusal("INVALID_ESCALATION")
    except UnicodeError as exc:
        raise Refusal("INVALID_ESCALATION") from exc
    return {"request": request.strip(), "reason": reason.strip(), "required_data": cleaned}

# Exact candidates_checked and validate_proposal slices from PR99 model.py.
def candidates_checked(candidates):
    if not isinstance(candidates, list) or len(candidates) > 20:
        raise Refusal("CANDIDATE_LIMIT")
    result = []
    seen = set()
    for c in candidates:
        if (not isinstance(c, dict) or set(c) != {"task_id", "label"}
            or not isinstance(c["task_id"], str) or not ID.fullmatch(c["task_id"])
            or c["task_id"] in seen or not isinstance(c["label"], str)
            or len(c["label"].encode()) > 512):
            raise Refusal("INVALID_CANDIDATE")
        seen.add(c["task_id"])
        result.append(dict(c))
    return result

def validate_proposal(value, candidates):
    allowed = {c["task_id"] for c in candidates_checked(candidates)}
    if not isinstance(value, dict):
        raise Refusal("INVALID_PROPOSAL_FIELDS")
    decision = value.get("decision")
    if decision in ("PARK", "SELECT"):
        if set(value) != {"decision", "task_id"}:
            raise Refusal("INVALID_PROPOSAL_FIELDS")
        if decision == "PARK" and value["task_id"] is None:
            return dict(value)
        if decision == "SELECT" and isinstance(value["task_id"], str) and value["task_id"] in allowed:
            return dict(value)
        raise Refusal("PROPOSAL_OUTSIDE_CATALOG")
    if decision == "ESCALATE":
        if set(value) != {"decision", "alternative_task_id", "escalation"}:
            raise Refusal("INVALID_PROPOSAL_FIELDS")
        alternative = value["alternative_task_id"]
        if not isinstance(alternative, str) or alternative not in allowed:
            raise Refusal("PROPOSAL_OUTSIDE_CATALOG")
        return {"decision": "ESCALATE", "alternative_task_id": alternative,
                "escalation": validate_escalation(value["escalation"])}
    raise Refusal("PROPOSAL_OUTSIDE_CATALOG")

class Source:
    def __init__(self, label):
        self.spec = {"label": label}

def make_candidates(a_priority, b_priority):
    return [
        ((0, -a_priority), "a" * 64, None, None, Source("A unresolved preference")),
        ((0, -b_priority), "b" * 64, None, None, Source("B independent and admissible")),
    ]

def source_tier_and_catalog(candidates):
    # Exact expressions from PR99 supervisor.py.
    candidates.sort(key=lambda x: (x[0], x[1]))
    tier = [c for c in candidates if c[0] == candidates[0][0]][:20]
    catalog = [{"task_id": c[1], "label": c[4].spec["label"]} for c in tier]
    return tier, catalog

def try_escalate(a_priority, b_priority):
    A, B = "a" * 64, "b" * 64
    tier, catalog = source_tier_and_catalog(make_candidates(a_priority, b_priority))
    proposal = {
        "decision": "ESCALATE",
        "alternative_task_id": B,
        "escalation": {
            "request": "Clarify the preference for A",
            "reason": "A is not admissible without the missing preference",
            "required_data": ["the missing preference"],
        },
    }
    try:
        accepted = validate_proposal(proposal, catalog)
        selected = next(c for c in tier if c[1] == accepted["alternative_task_id"])
        return {
            "tier_ids": [c[1] for c in tier],
            "catalog_ids": [c["task_id"] for c in catalog],
            "status": "ACCEPTED",
            "selected": selected[1],
        }
    except Refusal as exc:
        return {
            "tier_ids": [c[1] for c in tier],
            "catalog_ids": [c["task_id"] for c in catalog],
            "status": str(exc),
            "selected": None,
        }

def main():
    lower = try_escalate(10, 1)
    equal = try_escalate(10, 10)
    assert lower["tier_ids"] == ["a" * 64]
    assert lower["catalog_ids"] == ["a" * 64]
    assert lower["status"] == "PROPOSAL_OUTSIDE_CATALOG"
    assert equal["tier_ids"] == ["a" * 64, "b" * 64]
    assert equal["status"] == "ACCEPTED"
    assert equal["selected"] == "b" * 64
    print("PYTHON", sys.version.split()[0])
    print("LOWER_TIER_B", lower)
    print("EQUAL_TIER_B", equal)
    print("ASSERTIONS 6/6 PASS")
    print("PASS_SCOPE_PR99_ESCALATE_CANNOT_SELECT_LOWER_TIER_B")
    print("PASS_SCOPE_TIER_FILTER_IS_CAUSAL")
    print("LIMITATION: source slices only; no full Supervisor, Store, model transport, package suite, runtime, or real effect.")

if __name__ == "__main__":
    main()
