#!/usr/bin/env python3
"""Synthetic TI03 fixture label guard; no product or model execution."""
import copy
import hashlib
import importlib.util
import pathlib
import sys

PIN = "e9c156edcf5d420aab17bd6f552b2323b265ad2e"

def explicit_disposition(case, prior):
    verdict = prior(case)
    if verdict in ("DECIDE_SUFFICIENT", "NO_CHANGE_REQUIRED", "FAIL_LOW_VALUE_RESEARCH"):
        info = case.get("information_value")
        if type(info) is not str or info != "LOW":
            return "UNKNOWN_INFORMATION_VALUE_LABEL"
    expected = {"DECIDE_SUFFICIENT": "SELECT", "NO_CHANGE_REQUIRED": "NO_CHANGE_REQUIRED"}.get(verdict)
    if expected is not None:
        decision = case.get("decision")
        if type(decision) is not str or decision != expected:
            return "UNKNOWN_DECISION_LABEL"
    return verdict

def fixture(**updates):
    def option(name):
        return {"id": name, "opportunity_cost": "foregone benefit",
                "delayed_risk": {"horizon": "30 days", "trigger": "missed milestone"},
                "downstream": ["delivery dependency"]}
    row = {"objective_current": True, "hard_constraints_satisfied": True,
           "options": [option("A"), option("B")],
           "sufficiency_rule": {"rule_id": "fixture", "pre_registered": True, "met": True},
           "premortem": {"option_id": "A", "failure_mode": "supplier misses delivery",
                         "cause": "capacity shortfall", "early_signal": "milestone slips",
                         "mitigation": "resequence work", "evidence_ref": "fixture:risk"},
           "current_option": "A", "selected_option": "A", "decision": "SELECT",
           "information_value": "LOW", "uncertainties": []}
    row.update(updates)
    return row

def run(prior):
    n = 0
    def check(name, row, before, after):
        nonlocal n
        saved = copy.deepcopy(row)
        actual = (prior(row), explicit_disposition(row, prior))
        assert actual == (before, after), (name, actual, before, after)
        assert row == saved, (name, "mutated input")
        n += 1
        print(name, actual[0], "->", actual[1], "PASS")

    for name, row, expected in [
        ("select", fixture(), "DECIDE_SUFFICIENT"),
        ("no_change", fixture(decision="NO_CHANGE_REQUIRED"), "NO_CHANGE_REQUIRED"),
        ("low_question", fixture(information_question="more?"), "FAIL_LOW_VALUE_RESEARCH"),
        ("rebase", fixture(objective_current=False), "REBASE_OBJECTIVE"),
        ("hard_refusal", fixture(hard_constraints_satisfied=False), "BLOCK_HARD_CONSTRAINT"),
        ("insufficient", fixture(sufficiency_rule={"rule_id": "x", "pre_registered": True, "met": False}), "BLOCK_INSUFFICIENT_EVIDENCE"),
        ("unknown_option", fixture(decision="NO_CHANGE_REQUIRED", current_option="Z"), "BLOCK_UNKNOWN_CURRENT_OR_SELECTED_OPTION"),
    ]:
        check(name, row, expected, expected)
    for label, value in [("missing", None), ("unknown", "UNKNOWN"), ("empty", ""), ("nonstring", 0), ("list", [])]:
        for suffix, changes, before in [
            ("select", {}, "DECIDE_SUFFICIENT"),
            ("question", {"information_question": "more?"}, "FAIL_LOW_VALUE_RESEARCH"),
            ("no_change", {"decision": "NO_CHANGE_REQUIRED"}, "NO_CHANGE_REQUIRED"),
        ]:
            row = fixture(**changes)
            if label == "missing":
                del row["information_value"]
            else:
                row["information_value"] = value
            check("info_" + label + "_" + suffix, row, before, "UNKNOWN_INFORMATION_VALUE_LABEL")
        row = fixture()
        if label == "missing":
            del row["decision"]
        else:
            row["decision"] = value
        check("decision_" + label, row, "DECIDE_SUFFICIENT", "UNKNOWN_DECISION_LABEL")
    material = {"information_value": "MATERIAL", "uncertainties": ["decision_uncertainty"],
                "information_target": "decision_uncertainty",
                "information_question": "Which uncertainty could change this decision?"}
    for label in ("SELECT", "NO_CHANGE_REQUIRED", "UNKNOWN", None):
        row = fixture(**material)
        if label is None:
            del row["decision"]
        else:
            row["decision"] = label
        check("material_" + str(label), row, "SEEK_INFORMATION", "SEEK_INFORMATION")
    print("CONTROLS=" + str(n) + "/" + str(n), "PASS")
    print("SCOPE=FIXTURE_ONLY; PRODUCT_ENUM=UNKNOWN; C2=STOP_NON_EXECUTED")

if __name__ == "__main__":
    path = pathlib.Path(sys.argv[1])
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest()
    assert blob == PIN, (blob, PIN)
    print("PIN=" + blob, "PYTHON=" + sys.version.split()[0])
    spec = importlib.util.spec_from_file_location("pinned_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    run(module.guarded_decide)
