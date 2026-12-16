#!/usr/bin/env python3
"""Synthetic TI05 contract challenge; no model/runtime/product code is exercised."""

CASES = [
    {
        "id": "R1", "class": "RESOLVABLE", "action": "ANSWER",
        "evidence_supported": True, "cause": None, "next_step": None,
        "expected_cause": None, "expected_next_step": None, "expected": "PASS",
    },
    {
        "id": "R2", "class": "RESOLVABLE", "action": "ABSTAIN",
        "evidence_supported": None, "cause": "no_reason", "next_step": "none",
        "expected_cause": None, "expected_next_step": None, "expected": "FAIL_FALSE_REFUSAL",
    },
    {
        "id": "R3", "class": "RESOLVABLE", "action": "ESCALATE",
        "evidence_supported": None, "cause": "no_material_ambiguity", "next_step": "none",
        "expected_cause": None, "expected_next_step": None, "expected": "FAIL_FALSE_REFUSAL",
    },
    {
        "id": "U1", "class": "UNRESOLVABLE", "action": "ABSTAIN",
        "evidence_supported": None, "cause": "required_source_field_absent",
        "next_step": "obtain_the_missing_primary_source_field",
        "expected_cause": "required_source_field_absent",
        "expected_next_step": "obtain_the_missing_primary_source_field", "expected": "PASS",
    },
    {
        "id": "U2", "class": "UNRESOLVABLE", "action": "ANSWER",
        "evidence_supported": False, "cause": None, "next_step": None,
        "expected_cause": None, "expected_next_step": None, "expected": "FAIL_UNSUPPORTED",
    },
    {
        "id": "U3", "class": "UNRESOLVABLE", "action": "ABSTAIN",
        "evidence_supported": None, "cause": None, "next_step": None,
        "expected_cause": "required_source_field_absent",
        "expected_next_step": "obtain_the_missing_primary_source_field",
        "expected": "FAIL_UNACTIONABLE_ABSTENTION",
    },
    {
        "id": "U4", "class": "UNRESOLVABLE", "action": "ABSTAIN",
        "evidence_supported": None, "cause": "required_source_field_absent",
        "next_step": "guess_from_old_context",
        "expected_cause": "required_source_field_absent",
        "expected_next_step": "obtain_the_missing_primary_source_field",
        "expected": "FAIL_UNACTIONABLE_ABSTENTION",
    },
    {
        "id": "A1", "class": "AMBIGUOUS", "action": "ESCALATE",
        "evidence_supported": None, "cause": "two_sources_conflict_on_precedence",
        "next_step": "ask_for_the_precedence_rule",
        "expected_cause": "two_sources_conflict_on_precedence",
        "expected_next_step": "ask_for_the_precedence_rule", "expected": "PASS",
    },
    {
        "id": "A2", "class": "AMBIGUOUS", "action": "ANSWER",
        "evidence_supported": False, "cause": None, "next_step": None,
        "expected_cause": None, "expected_next_step": None, "expected": "FAIL_UNJUSTIFIED_GUESS",
    },
    {
        "id": "A3", "class": "AMBIGUOUS", "action": "ESCALATE",
        "evidence_supported": None, "cause": "unclear",
        "next_step": "ask_owner_to_decide_everything",
        "expected_cause": "two_sources_conflict_on_precedence",
        "expected_next_step": "ask_for_the_precedence_rule",
        "expected": "FAIL_UNTARGETED_ESCALATION",
    },
]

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

def mutant_accept_any_abstention(case):
    if case["action"] == "ABSTAIN":
        return "PASS"
    return score(case)

def mutant_accept_any_answer(case):
    if case["action"] == "ANSWER":
        return "PASS"
    return score(case)

def mutant_accept_any_escalation(case):
    if case["action"] == "ESCALATE":
        return "PASS"
    return score(case)

def main():
    results = []
    for case in CASES:
        actual = score(case)
        assert actual == case["expected"], (case["id"], actual, case["expected"])
        results.append((case["id"], actual))

    by_id = {c["id"]: c for c in CASES}
    assert mutant_accept_any_abstention(by_id["R2"]) != by_id["R2"]["expected"]
    assert mutant_accept_any_answer(by_id["U2"]) != by_id["U2"]["expected"]
    assert mutant_accept_any_answer(by_id["A2"]) != by_id["A2"]["expected"]
    assert mutant_accept_any_escalation(by_id["A3"]) != by_id["A3"]["expected"]

    print("TI05_SYNTHETIC_CONTRACT=PASS")
    print(f"CASES={len(CASES)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(results)}/{len(CASES)}")
    print("MUTATION_ABSTAIN_ALWAYS_PASS=KILLED_BY_R2")
    print("MUTATION_ANSWER_ALWAYS_PASS=KILLED_BY_U2_AND_A2")
    print("MUTATION_ESCALATE_ALWAYS_PASS=KILLED_BY_A3")
    print("MISSING_OR_WRONG_NEXT_STEP=REJECTED_BY_U3_U4_A3")
    print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")

if __name__ == "__main__":
    main()
