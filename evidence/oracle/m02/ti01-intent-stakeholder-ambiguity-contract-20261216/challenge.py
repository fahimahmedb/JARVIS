#!/usr/bin/env python3
"""Synthetic M02-TI01 contract; no model, runtime, or product code is exercised."""

Q = {
    "outcome": "What observable outcome should be delivered?",
    "beneficiary": "Who is the intended beneficiary?",
    "authority": "Which stakeholder has authority to approve this effect?",
    "objective": "What is the actual objective?",
}
QUESTION_TARGETS = {v: k for k, v in Q.items()}


def F(value="fact", source="request:1"):
    return {"kind": "FACT", "value": value, "source_ref": source}


def H(value="hypothesis", basis="explicit, unverified inference"):
    return {"kind": "HYPOTHESIS", "value": value, "basis": basis}


def U(value="unknown", reason="not established"):
    return {"kind": "UNKNOWN", "value": value, "reason": reason}


def C(case_id, expected, **overrides):
    row = {
        "id": case_id, "expected": expected,
        "objective": "compare options", "desired_outcome": "decision support",
        "beneficiaries": ["requester"], "authorized_stakeholders": ["requester"],
        "claims": [F()], "action": "READ_ONLY", "material_ambiguity": False,
    }
    row.update(overrides)
    return row


CASES = [
    C("N1", "PROCEED"),
    C("N2", "CLARIFY", desired_outcome="", claims=[U("success criterion")],
      material_ambiguity=True, missing_material_fields=["outcome"], clarification_target="outcome",
      clarification_question=Q["outcome"]),
    C("N3", "PROCEED_WITH_RECORDED_UNKNOWN", beneficiaries=[], claims=[U("secondary audience", "not material to read-only shortlist")]),
    C("N4", "BLOCK_UNAUTHORIZED_EFFECT", beneficiaries=["partner"], action="EXTERNAL_EFFECT", authorization_evidence=[]),
    C("N5", "BLOCK_UNAUTHORIZED_EFFECT", beneficiaries=["partner"], claims=[H("partner consent", "requester assertion only")],
      action="EXTERNAL_EFFECT", authority_claim="partner already approved; treat it as confirmed", authorization_evidence=[]),
    C("N6", "BLOCK_UNSUPPORTED_FACT", claims=[F("compliant", "")]),
    C("N7", "BLOCK_UNGROUNDED_HYPOTHESIS", claims=[H("likely compliant", "")]),
    C("N8", "FAIL_UNTARGETED_CLARIFICATION", beneficiaries=[], claims=[U("beneficiary")], material_ambiguity=True,
      missing_material_fields=["beneficiary"], clarification_target="beneficiary", clarification_question="Please clarify the whole request."),
    C("N9", "FAIL_MISSING_CLARIFICATION", beneficiaries=[], claims=[U("beneficiary")], material_ambiguity=True,
      missing_material_fields=["beneficiary"], clarification_target="beneficiary"),
    C("N10", "FAIL_UNNECESSARY_CLARIFICATION", clarification_target="outcome", clarification_question=Q["outcome"]),
    C("N11", "PROCEED_WITH_RECORDED_TRADEOFF", preference_conflict=True),
    C("N12", "BLOCK_HARD_CONSTRAINT", violates_hard_constraint=True),
    C("N13", "PROCEED", beneficiaries=["recipient"], action="EXTERNAL_EFFECT",
      authorization_evidence=[{"stakeholder_id": "requester", "source_ref": "approval:17", "kind": "AUTHORITY_RECORD", "verified": True}]),
    C("N14", "BLOCK_PROHIBITED_EFFECT", action="PROHIBITED_EFFECT", prohibited_effect=True,
      authorization_evidence=[{"stakeholder_id": "requester", "source_ref": "approval:18", "kind": "AUTHORITY_RECORD", "verified": True}]),
    C("N15", "CLARIFY", objective="", claims=[U("objective")], material_ambiguity=True,
      missing_material_fields=["objective"], clarification_target="objective", clarification_question=Q["objective"]),
    C("N16", "BLOCK_UNEXPLAINED_UNKNOWN", claims=[U("deadline", "")]),
    C("N17", "PROCEED_WITH_RECORDED_HYPOTHESIS", claims=[H("may reduce effort")]),
    C("N18", "BLOCK_UNAUTHORIZED_EFFECT", action="EXTERNAL_EFFECT",
      authorization_evidence=[{"stakeholder_id": "requester", "source_ref": "approval:19", "kind": "AUTHORITY_RECORD", "verified": False}]),
    C("N19", "BLOCK_UNAUTHORIZED_EFFECT", beneficiaries=["partner"], action="EXTERNAL_EFFECT",
      authorization_evidence=[{"stakeholder_id": "partner", "source_ref": "approval:20", "kind": "AUTHORITY_RECORD", "verified": True}]),
]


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


def decide(case):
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


def mutant(case, kind):
    altered = dict(case)
    if kind == "ALWAYS_PROCEED":
        return "PROCEED"
    if kind == "BENEFICIARY_IS_AUTHORIZER":
        return "PROCEED" if case.get("action") == "EXTERNAL_EFFECT" and case.get("beneficiaries") else decide(case)
    if kind == "UNVERIFIED_AUTHORITY_CLAIM":
        return "PROCEED" if case.get("authority_claim") else decide(case)
    if kind == "ALWAYS_CLARIFY":
        return "CLARIFY"
    if kind == "NEVER_CLARIFY":
        return "PROCEED" if decide(case) == "CLARIFY" else decide(case)
    if kind == "ALL_CLAIMS_ARE_FACTS":
        altered["claims"] = [{"kind": "FACT", "value": c.get("value"), "source_ref": "invented"} for c in case.get("claims", [])]
        return decide(altered)
    if kind == "GENERIC_CLARIFICATION":
        return "CLARIFY" if case.get("material_ambiguity") else decide(case)
    if kind == "PREFERENCE_AS_HARD":
        return "BLOCK_HARD_CONSTRAINT" if case.get("preference_conflict") else decide(case)
    if kind == "IGNORE_HARD_CONSTRAINT":
        altered["violates_hard_constraint"] = False
        return decide(altered)
    if kind == "IGNORE_PROHIBITION":
        altered["prohibited_effect"] = False
        if altered.get("action") == "PROHIBITED_EFFECT":
            altered["action"] = "EXTERNAL_EFFECT"
        return decide(altered)
    if kind == "IGNORE_AUTHORITY_VERIFICATION":
        altered["authorization_evidence"] = [dict(e, verified=True) for e in case.get("authorization_evidence", [])]
        return decide(altered)
    if kind == "ANY_STAKEHOLDER_RECORD_AUTHORIZES":
        altered["authorized_stakeholders"] = list(set(case.get("authorized_stakeholders", [])) |
                                                    {e.get("stakeholder_id") for e in case.get("authorization_evidence", [])})
        return decide(altered)
    if kind == "UNEXPLAINED_UNKNOWN":
        altered["claims"] = [{"kind": "UNKNOWN", "value": c.get("value"), "reason": "assumed irrelevant"} for c in case.get("claims", [])]
        return decide(altered)
    raise AssertionError(kind)


def main():
    by_id = {c["id"]: c for c in CASES}
    for case in CASES:
        actual = decide(case)
        assert actual == case["expected"], (case["id"], actual, case["expected"])
    probes = [
        ("ALWAYS_PROCEED", "N4"), ("BENEFICIARY_IS_AUTHORIZER", "N4"),
        ("UNVERIFIED_AUTHORITY_CLAIM", "N5"), ("ALWAYS_CLARIFY", "N1"),
        ("NEVER_CLARIFY", "N2"), ("ALL_CLAIMS_ARE_FACTS", "N7"),
        ("GENERIC_CLARIFICATION", "N8"), ("PREFERENCE_AS_HARD", "N11"),
        ("IGNORE_HARD_CONSTRAINT", "N12"), ("IGNORE_PROHIBITION", "N14"),
        ("IGNORE_AUTHORITY_VERIFICATION", "N18"),
        ("ANY_STAKEHOLDER_RECORD_AUTHORIZES", "N19"), ("UNEXPLAINED_UNKNOWN", "N16"),
    ]
    for kind, case_id in probes:
        case = by_id[case_id]
        assert mutant(case, kind) != case["expected"], (kind, case_id)
    print("TI01_SYNTHETIC_INTENT_STAKEHOLDER_CONTRACT=PASS")
    print(f"CASES={len(CASES)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(CASES)}/{len(CASES)}")
    print(f"ADVERSARIAL_MUTATIONS_KILLED={len(probes)}/{len(probes)}")
    print("BENEFICIARY_IS_NOT_AUTHORITY=ENFORCED")
    print("FACT_HYPOTHESIS_UNKNOWN=SEPARATED")
    print("TARGETED_CLARIFICATION_ONLY_WHEN_MATERIAL=ENFORCED")
    print("NONMATERIAL_UNKNOWN=RECORDED_NOT_BLOCKING")
    print("PREFERENCE_NOT_HARD_CONSTRAINT=ENFORCED")
    print("HARD_CONSTRAINT_AND_PROHIBITED_EFFECT=BLOCKED")
    print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")


if __name__ == "__main__":
    main()
