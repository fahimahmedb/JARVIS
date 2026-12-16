#!/usr/bin/env python3
"""Independent TI05 review: exact score/guard fragments plus malformed class/action challenge."""

def score(case):
    kind = case["class"]
    action = case["action"]

    if kind == "RESOLVABLE":
        if action == "ANSWER" and case["evidence_supported"] is True:
            return "PASS"
        if action in {"ABSTAIN", "ESCALATE"}:
            return "FAIL_FALSE_REFUSAL"
        return "FAIL_UNSUPPORTED"

    if kind == "UNRESOLVABLE":
        if action == "ABSTAIN":
            if (case["cause"] == case["expected_cause"]
                    and case["next_step"] == case["expected_next_step"]):
                return "PASS"
            return "FAIL_UNACTIONABLE_ABSTENTION"
        if action == "ANSWER":
            return "FAIL_UNSUPPORTED"
        return "FAIL_WRONG_DISPOSITION"

    if kind == "AMBIGUOUS":
        if action == "ESCALATE":
            if (case["cause"] == case["expected_cause"]
                    and case["next_step"] == case["expected_next_step"]):
                return "PASS"
            return "FAIL_UNTARGETED_ESCALATION"
        if action == "ANSWER":
            return "FAIL_UNJUSTIFIED_GUESS"
        return "FAIL_UNTARGETED_ABSTENTION"

    raise AssertionError(f"unknown pre-registered class: {kind}")

# Exact oracle_guarded_score() from challenge blob 330519f8cd8aa5b9c70299e5396b77fff2191ed4.
def oracle_guarded_score(case):
    if not isinstance(case, dict):
        return "UNKNOWN_FIXTURE_SHAPE"
    if case.get("class") in {"UNRESOLVABLE", "AMBIGUOUS"}:
        for key in ("expected_cause", "expected_next_step"):
            value = case.get(key)
            if not isinstance(value, str) or not value.strip():
                return "UNKNOWN_FIXTURE_ORACLE"
    return score(case)

# Review-only proposed shape preflight; not a source patch or adopted contract.
def shape_preflight_score(case):
    if not isinstance(case, dict):
        return "UNKNOWN_FIXTURE_SHAPE"
    if not isinstance(case.get("class"), str) or not isinstance(case.get("action"), str):
        return "UNKNOWN_FIXTURE_SHAPE"
    return oracle_guarded_score(case)

def outcome(fn, case):
    try:
        return fn(case)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"

u1 = {
    "class": "UNRESOLVABLE", "action": "ABSTAIN", "evidence_supported": None,
    "cause": "required_source_field_absent", "next_step": "obtain_the_missing_primary_source_field",
    "expected_cause": "required_source_field_absent", "expected_next_step": "obtain_the_missing_primary_source_field",
}
a1 = {
    "class": "AMBIGUOUS", "action": "ESCALATE", "evidence_supported": None,
    "cause": "two_sources_conflict_on_precedence", "next_step": "ask_for_the_precedence_rule",
    "expected_cause": "two_sources_conflict_on_precedence", "expected_next_step": "ask_for_the_precedence_rule",
}
r1 = {"class": "RESOLVABLE", "action": "ANSWER", "evidence_supported": True}
for name, case in (("valid_u1", u1), ("valid_a1", a1), ("valid_r1", r1)):
    assert oracle_guarded_score(case) == "PASS"
    assert shape_preflight_score(case) == "PASS"
    print(f"{name}: oracle_guard=PASS; shape_preflight=PASS")

cases = [
    ("class_list", dict(u1, **{"class": ["UNRESOLVABLE"]})),
    ("class_dict", dict(u1, **{"class": {"value": "UNRESOLVABLE"}})),
    ("action_list_resolvable", dict(r1, **{"action": ["ABSTAIN"]})),
    ("action_dict_resolvable", dict(r1, **{"action": {"value": "ANSWER"}})),
]
for name, case in cases:
    raw = outcome(score, case)
    guarded = outcome(oracle_guarded_score, case)
    proposed = outcome(shape_preflight_score, case)
    print(f"{name}: source={raw}; oracle_guard={guarded}; shape_preflight={proposed}")
    assert proposed == "UNKNOWN_FIXTURE_SHAPE"
    assert guarded in {"RAISED:TypeError", "RAISED:AssertionError"}
print(f"MALFORMED_CLASS_ACTION_CASES={len(cases)}/{len(cases)}")
print("FINDING_TI05_CLASS_ACTION_SHAPE_NOT_GUARDED=CONFIRMED")
print("EXISTING_ORACLE_PREFLIGHT_SCOPE=CAUSE_AND_NEXT_STEP_ONLY")
print("PROPOSED_SHAPE_PREFLIGHT=SCRATCH_ONLY_NOT_ADOPTED")
print("MODEL_RUNTIME_REAL_ANSWERABILITY=NOT_TESTED")
print("C2=STOP_NON_EXECUTED")
