#!/usr/bin/env python3
"""Targeted tests for the TI03 structural guard wrapper; no model/runtime."""

import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("guarded_candidate", Path(__file__).with_name("guarded_candidate.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def option(name, opportunity="foregone benefit is recorded", horizon="30 days", trigger="missed milestone",
           downstream=None):
    return {
        "id": name,
        "opportunity_cost": opportunity,
        "delayed_risk": {"horizon": horizon, "trigger": trigger},
        "downstream": downstream if downstream is not None else ["support load and delivery dependency"],
        "probability": None,
        "probability_source": None,
    }


def base(**overrides):
    row = {
        "objective_current": True,
        "options": [option("A"), option("B", opportunity="benefit foregone if B is not selected")],
        "sufficiency_rule": {"rule_id": "rule-v1", "pre_registered": True, "met": True},
        "premortem": {
            "option_id": "A", "failure_mode": "supplier misses delivery", "cause": "capacity shortfall",
            "early_signal": "milestone slips", "mitigation": "resequence work", "evidence_ref": "risk-register:option-A",
        },
        "hard_constraints_satisfied": True,
        "current_option": "A",
        "selected_option": "A",
        "decision": "SELECT",
        "information_value": "LOW",
        "uncertainties": [],
    }
    row.update(overrides)
    return row


class TestStructuralGuard(unittest.TestCase):
    def test_truthy_string_false_objective_is_unknown(self):
        self.assertEqual(module.guarded_decide(base(objective_current="false")), "UNKNOWN_OBJECTIVE_STATE_TYPE")

    def test_truthy_string_false_hard_constraint_is_unknown(self):
        self.assertEqual(module.guarded_decide(base(hard_constraints_satisfied="false")), "UNKNOWN_HARD_CONSTRAINT_STATE_TYPE")

    def test_duplicate_option_ids_are_blocked(self):
        self.assertEqual(module.guarded_decide(base(options=[option("A"), option("A")])), "BLOCK_DUPLICATE_OPTION_ID")

    def test_no_change_requires_current_and_selected_membership(self):
        self.assertEqual(module.guarded_decide(base(decision="NO_CHANGE_REQUIRED", current_option="Z", selected_option="Z")),
                         "BLOCK_UNKNOWN_CURRENT_OR_SELECTED_OPTION")

    def test_no_change_rejects_unknown_selected_option(self):
        self.assertEqual(module.guarded_decide(base(decision="NO_CHANGE_REQUIRED", current_option="A", selected_option="Z")),
                         "BLOCK_UNKNOWN_CURRENT_OR_SELECTED_OPTION")

    def test_no_change_rejects_unknown_current_option(self):
        self.assertEqual(module.guarded_decide(base(decision="NO_CHANGE_REQUIRED", current_option="Z", selected_option="A")),
                         "BLOCK_UNKNOWN_CURRENT_OR_SELECTED_OPTION")

    def test_non_dictionary_case_is_unknown(self):
        self.assertEqual(module.guarded_decide([]), "UNKNOWN_CASE_SHAPE")

    def test_non_list_options_is_unknown(self):
        self.assertEqual(module.guarded_decide(base(options=(option("A"), option("B")))), "UNKNOWN_OPTION_LIST")

    def test_non_dictionary_option_is_unknown(self):
        self.assertEqual(module.guarded_decide(base(options=[option("A"), "B"])), "UNKNOWN_OPTION_SHAPE")

    def test_unhashable_option_id_is_unknown_before_source_set(self):
        self.assertEqual(module.guarded_decide(base(options=[option("A"), option(["B"])])), "UNKNOWN_OPTION_ID")

    def test_blank_option_id_is_unknown(self):
        self.assertEqual(module.guarded_decide(base(options=[option("A"), option("   ")])), "UNKNOWN_OPTION_ID")

    def test_valid_select_is_preserved(self):
        self.assertEqual(module.guarded_decide(base()), "DECIDE_SUFFICIENT")

    def test_valid_no_change_is_preserved(self):
        self.assertEqual(module.guarded_decide(base(decision="NO_CHANGE_REQUIRED")), "NO_CHANGE_REQUIRED")

    def test_valid_objective_rebase_is_preserved(self):
        self.assertEqual(module.guarded_decide(base(objective_current=False)), "REBASE_OBJECTIVE")

    def test_real_false_hard_constraint_remains_blocked(self):
        self.assertEqual(module.guarded_decide(base(hard_constraints_satisfied=False)), "BLOCK_HARD_CONSTRAINT")

    def test_single_option_remains_blocked(self):
        self.assertEqual(module.guarded_decide(base(options=[option("A")])), "BLOCK_INSUFFICIENT_ALTERNATIVES")

    def test_undefined_information_enum_remains_unresolved(self):
        self.assertEqual(module.guarded_decide(base(information_value="UNKNOWN")), "DECIDE_SUFFICIENT")

    def test_undefined_decision_enum_remains_unresolved(self):
        self.assertEqual(module.guarded_decide(base(decision="UNRECOGNIZED")), "DECIDE_SUFFICIENT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
