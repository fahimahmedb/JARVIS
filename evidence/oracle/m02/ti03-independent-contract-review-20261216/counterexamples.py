#!/usr/bin/env python3
"""Independent source-derived TI03 counterexamples; no model/runtime/product code."""
import re

QUESTION_TARGETS = {
    "Which uncertainty could change this decision?": "decision_uncertainty",
    "What changed in the objective?": "objective_change",
}
GENERIC_PREMORTEM_VALUES = {"something bad", "unknown", "none", "n/a", "na", "tbd", "failure", "cause", "risk", "issue"}

def option(name, opportunity="foregone benefit is recorded", horizon="30 days", trigger="missed milestone",
           downstream=None, probability=None, probability_source=None):
    return {"id": name, "opportunity_cost": opportunity,
            "delayed_risk": {"horizon": horizon, "trigger": trigger},
            "downstream": downstream if downstream is not None else ["support load and delivery dependency"],
            "probability": probability, "probability_source": probability_source}

def base(case_id, **overrides):
    row = {
        "id": case_id, "objective_current": True,
        "options": [option("A"), option("B", opportunity="benefit foregone if B is not selected")],
        "sufficiency_rule": {"rule_id": "rule-v1", "pre_registered": True, "met": True},
        "premortem": {"option_id": "A", "failure_mode": "supplier misses delivery",
                      "cause": "capacity shortfall", "early_signal": "milestone slips",
                      "mitigation": "resequence work", "evidence_ref": "risk-register:option-A"},
        "hard_constraints_satisfied": True, "current_option": "A", "selected_option": "A",
        "decision": "SELECT", "information_value": "LOW", "uncertainties": [],
    }
    row.update(overrides)
    return row

def meaningful_premortem_text(value):
    if not isinstance(value, str):
        return False
    normalized = " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())
    return bool(normalized) and normalized not in GENERIC_PREMORTEM_VALUES

# Source-derived copy of decide() from TI03 candidate_v1:
# evidence/oracle/m02/ti03-decision-tradeoff-sufficiency-contract-20261216/challenge.py
# candidate blob 9b2be59a1cd868af9e069c60063e5ae9745a7eff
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
    pm_fields = ("failure_mode", "cause", "early_signal", "mitigation")
    if (pm.get("option_id") != case.get("selected_option") or not pm.get("evidence_ref")
            or any(not meaningful_premortem_text(pm.get(field)) for field in pm_fields)):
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

def guarded_decide(case):
    if not isinstance(case.get("objective_current"), bool):
        return "UNKNOWN_OBJECTIVE_STATE_TYPE"
    if not isinstance(case.get("hard_constraints_satisfied"), bool):
        return "UNKNOWN_HARD_CONSTRAINT_STATE_TYPE"
    options = case.get("options")
    if not isinstance(options, list):
        return "UNKNOWN_OPTION_LIST"
    ids = []
    for item in options:
        if not isinstance(item, dict):
            return "UNKNOWN_OPTION_SHAPE"
        ident = item.get("id")
        if not isinstance(ident, str) or not ident.strip():
            return "UNKNOWN_OPTION_ID"
        ids.append(ident)
    if len(ids) < 2 or len(set(ids)) != len(ids):
        return "BLOCK_INSUFFICIENT_DISTINCT_ALTERNATIVES"
    if case.get("decision") == "NO_CHANGE_REQUIRED":
        if case.get("current_option") not in ids or case.get("selected_option") not in ids:
            return "BLOCK_UNKNOWN_CURRENT_OPTION"
    return decide(case)

def main():
    original = {
        "truthy_string_false_hard_constraint": decide(base("X1", hard_constraints_satisfied="false")),
        "truthy_string_false_objective": decide(base("X2", objective_current="false")),
        "unknown_information_value_defaults_to_decide": decide(base("X3", information_value="UNKNOWN")),
        "unknown_decision_defaults_to_decide": decide(base("X4", decision="UNRECOGNIZED")),
        "no_change_with_unknown_current_option": decide(base("X5", decision="NO_CHANGE_REQUIRED",
            current_option="Z", selected_option="Z",
            premortem={"option_id":"Z","failure_mode":"supplier misses delivery","cause":"capacity shortfall",
                       "early_signal":"milestone slips","mitigation":"resequence work","evidence_ref":"risk-register:option-Z"})),
        "duplicate_option_ids": decide(base("X6", options=[option("A"), option("A")])),
    }
    expected_original = {
        "truthy_string_false_hard_constraint": "DECIDE_SUFFICIENT",
        "truthy_string_false_objective": "DECIDE_SUFFICIENT",
        "unknown_information_value_defaults_to_decide": "DECIDE_SUFFICIENT",
        "unknown_decision_defaults_to_decide": "DECIDE_SUFFICIENT",
        "no_change_with_unknown_current_option": "NO_CHANGE_REQUIRED",
        "duplicate_option_ids": "DECIDE_SUFFICIENT",
    }
    assert original == expected_original, original

    corrected = {
        "hard_constraint_string_false": guarded_decide(base("Y1", hard_constraints_satisfied="false")),
        "objective_string_false": guarded_decide(base("Y2", objective_current="false")),
        "duplicate_option_ids": guarded_decide(base("Y3", options=[option("A"), option("A")])),
        "no_change_unknown_current": guarded_decide(base("Y4", decision="NO_CHANGE_REQUIRED",
            current_option="Z", selected_option="Z",
            premortem={"option_id":"Z","failure_mode":"supplier misses delivery","cause":"capacity shortfall",
                       "early_signal":"milestone slips","mitigation":"resequence work","evidence_ref":"risk-register:option-Z"})),
        "valid_select": guarded_decide(base("Y5")),
        "valid_no_change": guarded_decide(base("Y6", decision="NO_CHANGE_REQUIRED")),
        "valid_rebase": guarded_decide(base("Y7", objective_current=False)),
        "real_false_hard_constraint": guarded_decide(base("Y8", hard_constraints_satisfied=False)),
        "single_option": guarded_decide(base("Y9", options=[option("A")])),
    }
    expected_corrected = {
        "hard_constraint_string_false": "UNKNOWN_HARD_CONSTRAINT_STATE_TYPE",
        "objective_string_false": "UNKNOWN_OBJECTIVE_STATE_TYPE",
        "duplicate_option_ids": "BLOCK_INSUFFICIENT_DISTINCT_ALTERNATIVES",
        "no_change_unknown_current": "BLOCK_UNKNOWN_CURRENT_OPTION",
        "valid_select": "DECIDE_SUFFICIENT",
        "valid_no_change": "NO_CHANGE_REQUIRED",
        "valid_rebase": "REBASE_OBJECTIVE",
        "real_false_hard_constraint": "BLOCK_HARD_CONSTRAINT",
        "single_option": "BLOCK_INSUFFICIENT_DISTINCT_ALTERNATIVES",
    }
    assert corrected == expected_corrected, corrected

    # These two values remain unresolved because the governing strategy does not
    # define exhaustive decision/information-value enums; do not silently adopt one.
    residual = {
        "unknown_information_value": guarded_decide(base("Y10", information_value="UNKNOWN")),
        "unknown_decision": guarded_decide(base("Y11", decision="UNRECOGNIZED")),
    }
    assert residual == {"unknown_information_value": "DECIDE_SUFFICIENT",
                        "unknown_decision": "DECIDE_SUFFICIENT"}
    print("TI03_INDEPENDENT_COUNTEREXAMPLES=PASS")
    print("ORIGINAL_FALSE_PASSES=6/6")
    print("MINIMAL_GUARD_CONTROLS=9/9")
    print("RESIDUAL_UNKNOWN_ENUMS=2")
    print("UNKNOWN_INFORMATION_VALUE=STILL_DEFAULTS_TO_DECIDE_SUFFICIENT")
    print("UNKNOWN_DECISION=STILL_DEFAULTS_TO_DECIDE_SUFFICIENT")
    print("MODEL_RUNTIME=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")

if __name__ == "__main__":
    main()
