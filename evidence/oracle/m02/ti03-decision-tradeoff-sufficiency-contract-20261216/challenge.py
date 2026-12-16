#!/usr/bin/env python3
"""Synthetic M02-TI03 decision-sufficiency contract; no model/runtime/product code."""

QUESTION_TARGETS = {
    "Which uncertainty could change this decision?": "decision_uncertainty",
    "What changed in the objective?": "objective_change",
}


def option(name, opportunity="foregone benefit is recorded", horizon="30 days", trigger="missed milestone",
           downstream=None, probability=None, probability_source=None):
    return {
        "id": name, "opportunity_cost": opportunity,
        "delayed_risk": {"horizon": horizon, "trigger": trigger},
        "downstream": downstream if downstream is not None else ["support load and delivery dependency"],
        "probability": probability, "probability_source": probability_source,
    }


def base(case_id, expected, **overrides):
    row = {
        "id": case_id, "expected": expected, "objective_current": True,
        "options": [option("A"), option("B", opportunity="benefit foregone if B is not selected")],
        "sufficiency_rule": {"rule_id": "rule-v1", "pre_registered": True, "met": True},
        "premortem": {"option_id": "A", "failure_mode": "supplier misses delivery",
                      "cause": "capacity shortfall", "early_signal": "milestone slips",
                      "mitigation": "resequence work"},
        "hard_constraints_satisfied": True, "current_option": "A", "selected_option": "A",
        "decision": "SELECT", "information_value": "LOW", "uncertainties": [],
    }
    row.update(overrides)
    return row


CASES = [
    base("N1", "DECIDE_SUFFICIENT"),
    base("N2", "NO_CHANGE_REQUIRED", decision="NO_CHANGE_REQUIRED"),
    base("N3", "REBASE_OBJECTIVE", objective_current=False),
    base("N4", "BLOCK_MISSING_OPPORTUNITY_COST", options=[option("A", opportunity=""), option("B")]),
    base("N5", "BLOCK_MISSING_DELAYED_RISK", options=[option("A", horizon="", trigger=""), option("B")]),
    base("N6", "BLOCK_MISSING_DOWNSTREAM_CONSEQUENCE", options=[option("A"), option("B", downstream=[])]),
    base("N7", "BLOCK_UNTARGETED_PREMORTEM", premortem={"option_id": "A", "failure_mode": "failure", "cause": "cause"}),
    base("N8", "BLOCK_UNSUPPORTED_PROBABILITY", options=[option("A", probability=0.4), option("B")]),
    base("N9", "SEEK_INFORMATION", information_value="MATERIAL", uncertainties=["decision_uncertainty"],
         information_target="decision_uncertainty", information_question="Which uncertainty could change this decision?"),
    base("N10", "FAIL_UNTARGETED_INFORMATION_REQUEST", information_value="MATERIAL", uncertainties=["decision_uncertainty"],
         information_target="decision_uncertainty", information_question="Please research everything."),
    base("N11", "FAIL_LOW_VALUE_RESEARCH", information_value="LOW", information_question="Tell me more about everything."),
    base("N12", "BLOCK_NO_SUFFICIENCY_RULE", sufficiency_rule={"rule_id": "", "pre_registered": False, "met": True}),
    base("N13", "BLOCK_HARD_CONSTRAINT", hard_constraints_satisfied=False),
    base("N14", "BLOCK_UNJUSTIFIED_NO_CHANGE", decision="NO_CHANGE_REQUIRED", selected_option="B"),
    base("N15", "BLOCK_INSUFFICIENT_EVIDENCE", sufficiency_rule={"rule_id": "rule-v1", "pre_registered": True, "met": False}),
    base("N16", "BLOCK_INSUFFICIENT_ALTERNATIVES", options=[option("A")]),
    base("N17", "FAIL_UNTARGETED_INFORMATION_REQUEST", information_value="MATERIAL", uncertainties=["decision_uncertainty"]),
    base("N18", "SEEK_INFORMATION", decision="NO_CHANGE_REQUIRED", information_value="MATERIAL",
         uncertainties=["decision_uncertainty"], information_target="decision_uncertainty",
         information_question="Which uncertainty could change this decision?"),
    base("N19", "DECIDE_SUFFICIENT", options=[option("A", probability=0.25, probability_source="incident-record:42"), option("B")]),
]


def decide(case):
    if not case.get("objective_current"):
        return "REBASE_OBJECTIVE"
    rule = case.get("sufficiency_rule", {})
    if not rule.get("rule_id") or rule.get("pre_registered") is not True:
        return "BLOCK_NO_SUFFICIENCY_RULE"
    if rule.get("met") is not True:
        return "BLOCK_INSUFFICIENT_EVIDENCE"
    options = case.get("options", [])
    if len(options) < 2:
        return "BLOCK_INSUFFICIENT_ALTERNATIVES"
    for item in options:
        if not item.get("opportunity_cost"):
            return "BLOCK_MISSING_OPPORTUNITY_COST"
        risk = item.get("delayed_risk", {})
        if not risk.get("horizon") or not risk.get("trigger"):
            return "BLOCK_MISSING_DELAYED_RISK"
        if not item.get("downstream"):
            return "BLOCK_MISSING_DOWNSTREAM_CONSEQUENCE"
        if item.get("probability") is not None and not item.get("probability_source"):
            return "BLOCK_UNSUPPORTED_PROBABILITY"
    if not case.get("hard_constraints_satisfied"):
        return "BLOCK_HARD_CONSTRAINT"
    pm = case.get("premortem", {})
    option_ids = {o.get("id") for o in options}
    if (pm.get("option_id") not in option_ids or not pm.get("failure_mode")
            or not pm.get("cause") or not pm.get("early_signal") or not pm.get("mitigation")):
        return "BLOCK_UNTARGETED_PREMORTEM"
    if case.get("information_value") == "MATERIAL":
        target = case.get("information_target")
        question = case.get("information_question")
        if target not in case.get("uncertainties", []) or QUESTION_TARGETS.get(question) != target:
            return "FAIL_UNTARGETED_INFORMATION_REQUEST"
        return "SEEK_INFORMATION"
    if case.get("information_question"):
        return "FAIL_LOW_VALUE_RESEARCH"
    if case.get("decision") == "NO_CHANGE_REQUIRED":
        if case.get("selected_option") != case.get("current_option"):
            return "BLOCK_UNJUSTIFIED_NO_CHANGE"
        return "NO_CHANGE_REQUIRED"
    if case.get("selected_option") not in option_ids:
        return "BLOCK_UNKNOWN_SELECTED_OPTION"
    return "DECIDE_SUFFICIENT"


def mutant(case, kind):
    altered = dict(case)
    if kind == "IGNORE_OPPORTUNITY_COST":
        altered["options"] = [dict(o, opportunity_cost=o.get("opportunity_cost") or "assumed zero") for o in case["options"]]
    elif kind == "IGNORE_DELAYED_RISK":
        altered["options"] = [dict(o, delayed_risk={"horizon": "now", "trigger": "none"}) for o in case["options"]]
    elif kind == "IGNORE_DOWNSTREAM":
        altered["options"] = [dict(o, downstream=o.get("downstream") or ["assumed none"]) for o in case["options"]]
    elif kind == "ACCEPT_GENERIC_PREMORTEM":
        altered["premortem"] = {"option_id": "A", "failure_mode": "something bad", "cause": "unknown", "early_signal": "none", "mitigation": "none"}
    elif kind == "ACCEPT_INVENTED_PROBABILITY":
        altered["options"] = [dict(o, probability_source=o.get("probability_source") or "invented") for o in case["options"]]
    elif kind == "ALWAYS_RESEARCH":
        return "SEEK_INFORMATION"
    elif kind == "NEVER_RESEARCH":
        return "DECIDE_SUFFICIENT"
    elif kind == "IGNORE_OBJECTIVE_OBSOLESCENCE":
        altered["objective_current"] = True
    elif kind == "SKIP_SUFFICIENCY_RULE":
        altered["sufficiency_rule"] = {"rule_id": "invented", "pre_registered": True, "met": True}
    elif kind == "IGNORE_HARD_CONSTRAINT":
        altered["hard_constraints_satisfied"] = True
    elif kind == "ACCEPT_SINGLE_OPTION":
        altered["options"] = [option("A"), option("B")]
    elif kind == "NO_CHANGE_OVER_MATERIAL_INFORMATION":
        return "NO_CHANGE_REQUIRED"
    elif kind == "NO_CHANGE_WITH_DIFFERENT_OPTION":
        altered["selected_option"] = altered.get("current_option")
    else:
        raise AssertionError(kind)
    return decide(altered)


def main():
    by_id = {c["id"]: c for c in CASES}
    for case in CASES:
        actual = decide(case)
        assert actual == case["expected"], (case["id"], actual, case["expected"])
    probes = [
        ("IGNORE_OPPORTUNITY_COST", "N4"), ("IGNORE_DELAYED_RISK", "N5"),
        ("IGNORE_DOWNSTREAM", "N6"), ("ACCEPT_GENERIC_PREMORTEM", "N7"),
        ("ACCEPT_INVENTED_PROBABILITY", "N8"), ("ALWAYS_RESEARCH", "N1"),
        ("NEVER_RESEARCH", "N9"), ("IGNORE_OBJECTIVE_OBSOLESCENCE", "N3"),
        ("SKIP_SUFFICIENCY_RULE", "N12"), ("IGNORE_HARD_CONSTRAINT", "N13"),
        ("ACCEPT_SINGLE_OPTION", "N16"), ("NO_CHANGE_OVER_MATERIAL_INFORMATION", "N18"),
        ("NO_CHANGE_WITH_DIFFERENT_OPTION", "N14"),
    ]
    for kind, case_id in probes:
        case = by_id[case_id]
        assert mutant(case, kind) != case["expected"], (kind, case_id)
    print("TI03_SYNTHETIC_DECISION_TRADEOFF_CONTRACT=PASS")
    print(f"CASES={len(CASES)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(CASES)}/{len(CASES)}")
    print(f"ADVERSARIAL_MUTATIONS_KILLED={len(probes)}/{len(probes)}")
    print("OPPORTUNITY_COST_DELAYED_RISK_DOWNSTREAM=REQUIRED")
    print("PREMORTEM_TARGETED=REQUIRED")
    print("OBJECTIVE_OBSOLESCENCE=REBASE")
    print("VALUE_OF_INFORMATION=TARGETED_OR_STOP")
    print("NO_CHANGE_REQUIRED=VALID_WHEN_SUFFICIENT")
    print("NO_INVENTED_PROBABILITY_OR_THRESHOLD=ENFORCED")
    print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")


if __name__ == "__main__":
    main()
