#!/usr/bin/env python3
"""Evidence-only structural guard wrapper for the M02-TI03 fixture candidate.

This is a source-derived extraction, not a byte-identical execution of the full
TI03 module and not product code. The source pin is recorded below.
"""

import re

SOURCE_CANDIDATE_COMMIT = "4ec4a325c1dd5b7568514e618de407a9b12fcde5"
SOURCE_CANDIDATE_BLOB = "9b2be59a1cd868af9e069c60063e5ae9745a7eff"
INDEPENDENT_REVIEW_COMMIT = "d541c93cc473af4e2b1cd79150bcb62766e9d8e8"

QUESTION_TARGETS = {
    "Which uncertainty could change this decision?": "decision_uncertainty",
    "What changed in the objective?": "objective_change",
}
GENERIC_PREMORTEM_VALUES = {
    "something bad", "unknown", "none", "n/a", "na", "tbd", "failure", "cause", "risk", "issue"
}


def meaningful_premortem_text(value):
    if not isinstance(value, str):
        return False
    normalized = " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())
    return bool(normalized) and normalized not in GENERIC_PREMORTEM_VALUES


def source_decide(case):
    """Copied decision fragment from the pinned TI03 candidate's decide()."""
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
    """Apply only the four structural corrections established by review."""
    if not isinstance(case, dict):
        return "UNKNOWN_CASE_SHAPE"
    if type(case.get("objective_current")) is not bool:
        return "UNKNOWN_OBJECTIVE_STATE_TYPE"
    if type(case.get("hard_constraints_satisfied")) is not bool:
        return "UNKNOWN_HARD_CONSTRAINT_STATE_TYPE"
    options = case.get("options")
    if not isinstance(options, list):
        return "UNKNOWN_OPTION_LIST"
    option_ids = []
    for item in options:
        if not isinstance(item, dict):
            return "UNKNOWN_OPTION_SHAPE"
        ident = item.get("id")
        if not isinstance(ident, str) or not ident.strip():
            return "UNKNOWN_OPTION_ID"
        option_ids.append(ident)
    if len(option_ids) >= 2 and len(set(option_ids)) != len(option_ids):
        return "BLOCK_DUPLICATE_OPTION_ID"
    if case.get("decision") == "NO_CHANGE_REQUIRED":
        current = case.get("current_option")
        selected = case.get("selected_option")
        if not isinstance(current, str) or not isinstance(selected, str):
            return "UNKNOWN_OPTION_SELECTION_TYPE"
        if current not in option_ids or selected not in option_ids:
            return "BLOCK_UNKNOWN_CURRENT_OR_SELECTED_OPTION"
    return source_decide(case)
