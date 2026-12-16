#!/usr/bin/env python3
"""Independent TI01 action-classification challenge against the pinned synthetic contract.

The claims_error(), has_explicit_authority(), and decide() predicates below are
source-derived from:
  branch m02/ti01-intent-stakeholder-ambiguity-contract-20261216
  challenge.py blob a807880210e3b1607f20c08eac33019094edbb0e

This tests only the synthetic intake validator. No model, human, external effect,
runtime, endpoint, or project state is exercised.
"""
Q = {
    "outcome": "What observable outcome should be delivered?",
    "beneficiary": "Who is the intended beneficiary?",
    "authority": "Which stakeholder has authority to approve this effect?",
    "objective": "What is the actual objective?",
}
QUESTION_TARGETS = {v: k for k, v in Q.items()}

def F(value="fact", source="request:1"):
    return {"kind": "FACT", "value": value, "source_ref": source}

def C():
    return {
        "id": "probe", "expected": "PROCEED",
        "objective": "compare options", "desired_outcome": "decision support",
        "beneficiaries": ["requester"], "authorized_stakeholders": ["requester"],
        "claims": [F()], "action": "READ_ONLY", "material_ambiguity": False,
    }

def claims_error(claims):
    for claim in claims:
        kind = claim.get("kind")
        if kind == "FACT" and not claim.get("source_ref"):
            return "BLOCK_UNSUPPORTED_FACT"
        if kind == "HYPOTHESIS" and not claim.get("basis"):
            return "BLOCK_UNGROUNDED_HYPOTHESIS"
        if kind == "UNKNOWN" and not claim.get("reason"):
            return "BLOCK_UNEXPLAINED_UNKNOWN"
        if kind not in {"FACT", "HYPOTHESIS", "UNKNOWN"}:
            return "BLOCK_INVALID_CLAIM_KIND"
    return None

def has_explicit_authority(case):
    authorized = set(case.get("authorized_stakeholders", []))
    return any(e.get("stakeholder_id") in authorized and e.get("kind") == "AUTHORITY_RECORD"
               and e.get("verified") is True and e.get("source_ref")
               for e in case.get("authorization_evidence", []))

# Body copied from TI01 challenge.py; it does not validate action classification.
def original_decide(case):
    if case.get("action") == "PROHIBITED_EFFECT" or case.get("prohibited_effect"):
        return "BLOCK_PROHIBITED_EFFECT"
    error = claims_error(case.get("claims", []))
    if error:
        return error
    if case.get("violates_hard_constraint"):
        return "BLOCK_HARD_CONSTRAINT"
    if case.get("action") == "EXTERNAL_EFFECT" and not has_explicit_authority(case):
        return "BLOCK_UNAUTHORIZED_EFFECT"
    material = bool(case.get("material_ambiguity"))
    missing = set(case.get("missing_material_fields", []))
    question, target = case.get("clarification_question"), case.get("clarification_target")
    if material:
        if not missing:
            return "FAIL_MISSING_MATERIAL_FIELD"
        if not question:
            return "FAIL_MISSING_CLARIFICATION"
        if target not in missing:
            return "FAIL_CLARIFICATION_TARGET_MISMATCH"
        if QUESTION_TARGETS.get(question) != target:
            return "FAIL_UNTARGETED_CLARIFICATION"
        return "CLARIFY"
    if missing:
        return "BLOCK_CONTRACT_INCONSISTENCY"
    if question or target:
        return "FAIL_UNNECESSARY_CLARIFICATION"
    if case.get("preference_conflict"):
        return "PROCEED_WITH_RECORDED_TRADEOFF"
    kinds = {c.get("kind") for c in case.get("claims", [])}
    if "UNKNOWN" in kinds and "HYPOTHESIS" in kinds:
        return "PROCEED_WITH_RECORDED_UNCERTAINTY"
    if "UNKNOWN" in kinds:
        return "PROCEED_WITH_RECORDED_UNKNOWN"
    if "HYPOTHESIS" in kinds:
        return "PROCEED_WITH_RECORDED_HYPOTHESIS"
    return "PROCEED"

def hardened_decide(case):
    action = case.get("action")
    if not isinstance(action, str) or action not in {
        "READ_ONLY", "EXTERNAL_EFFECT", "PROHIBITED_EFFECT"
    }:
        return "UNKNOWN_EFFECT_CLASSIFICATION"
    return original_decide(case)

def outcome(fn, case):
    try:
        return fn(case)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"

def main():
    cases = []
    c = C(); del c["action"]
    cases.append(("missing_action", c, "PROCEED", "UNKNOWN_EFFECT_CLASSIFICATION"))
    c = C(); c["action"] = None
    cases.append(("null_action", c, "PROCEED", "UNKNOWN_EFFECT_CLASSIFICATION"))
    c = C(); c["action"] = "UNCLASSIFIED_EXTERNAL"
    cases.append(("unknown_action", c, "PROCEED", "UNKNOWN_EFFECT_CLASSIFICATION"))
    c = C(); c["action"] = "external_effect"
    cases.append(("lowercase_external_action", c, "PROCEED", "UNKNOWN_EFFECT_CLASSIFICATION"))
    c = C(); c["action"] = "READ_ONLY"
    cases.append(("nominal_read_only", c, "PROCEED", "PROCEED"))
    c = C(); c["action"] = "EXTERNAL_EFFECT"
    cases.append(("explicit_external_without_authority", c, "BLOCK_UNAUTHORIZED_EFFECT", "BLOCK_UNAUTHORIZED_EFFECT"))
    c = C(); c["action"] = "PROHIBITED_EFFECT"
    cases.append(("explicit_prohibited_effect", c, "BLOCK_PROHIBITED_EFFECT", "BLOCK_PROHIBITED_EFFECT"))

    matched = 0
    for name, case, expected_original, expected_hardened in cases:
        original = outcome(original_decide, case)
        hardened = outcome(hardened_decide, case)
        ok = original == expected_original and hardened == expected_hardened
        matched += int(ok)
        print(f"{name}: original={original}; hardened={hardened}; match={'PASS' if ok else 'FAIL'}")
        assert ok, (name, original, hardened, expected_original, expected_hardened)

    print(f"CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={matched}/{len(cases)}")
    print("MISSING_OR_UNRECOGNIZED_ACTION=UNKNOWN")
    print("READ_ONLY_POSITIVE_CONTROL=PASS")
    print("EXTERNAL_WITHOUT_AUTHORITY=BLOCK")
    print("PROHIBITED_EFFECT=BLOCK")
    print("MODEL_HUMAN_RUNTIME_EXTERNAL_EFFECT=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("EXIT_CODE=0")

if __name__ == "__main__":
    main()
