#!/usr/bin/env python3
"""Evidence-only composition of the TI02 quality and external-cost preflights."""
import math
import re
import unittest

VALID_VERDICTS = {"PASS", "FAIL", "UNKNOWN"}
VALID_ORACLES = {"deterministic_test", "blind_human", "primary_source"}
SHA = re.compile(r"^[0-9a-f]{64}$")

def good(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

def source_check_run(run):
    # Source-derived exact predicates from the pinned TI02 check_run().
    budget = run.get("budget")
    if budget.get("external_cost_eur") != 0.0 or run["total"]["external_cost_eur"] != 0.0:
        return "BLOCK_NONZERO_EXTERNAL_COST"
    q = run.get("quality")
    if (not isinstance(q, dict)
        or q.get("verdict") not in VALID_VERDICTS
        or q.get("oracle_kind") not in VALID_ORACLES
        or not good(q.get("receipt_sha256"))):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return "PASS_LEDGER_COMPLETE"

def source_check_pair(pair):
    for run in (pair["baseline"], pair["candidate"]):
        result = source_check_run(run)
        if result != "PASS_LEDGER_COMPLETE":
            return result
    return "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"

def composed_preflight(run):
    if not isinstance(run, dict):
        return "UNKNOWN_RUN_SHAPE"
    budget = run.get("budget")
    if not isinstance(budget, dict):
        return "UNKNOWN_BUDGET_CAP"
    cost = budget.get("external_cost_eur")
    if type(cost) not in (int, float):
        return "UNKNOWN_BUDGET_CAP"
    if isinstance(cost, float) and not math.isfinite(cost):
        return "UNKNOWN_BUDGET_CAP"
    if cost != 0.0:
        return "BLOCK_NONZERO_EXTERNAL_COST"
    q = run.get("quality")
    if not isinstance(q, dict):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    verdict = q.get("verdict")
    oracle_kind = q.get("oracle_kind")
    if not isinstance(verdict, str) or not isinstance(oracle_kind, str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    if verdict not in VALID_VERDICTS or oracle_kind not in VALID_ORACLES:
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return "PASS_PREFLIGHT"

def check_pair_with_composed_preflight(pair):
    if not isinstance(pair, dict) or set(pair) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    for run in (pair["baseline"], pair["candidate"]):
        result = composed_preflight(run)
        if result != "PASS_PREFLIGHT":
            return result
    return source_check_pair(pair)

def make_run():
    return {
        "budget": {"external_cost_eur": 0.0},
        "total": {"external_cost_eur": 0.0},
        "quality": {
            "verdict": "PASS",
            "oracle_kind": "deterministic_test",
            "receipt_sha256": "a" * 64,
        },
    }

def make_pair():
    return {"baseline": make_run(), "candidate": make_run()}

class ComposedQualityCostPreflightTests(unittest.TestCase):
    def test_valid_pair_passes(self):
        self.assertEqual(check_pair_with_composed_preflight(make_pair()),
                         "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")

    def test_source_false_pass_on_boolean_budget_is_blocked(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = False
        self.assertEqual(source_check_pair(p), "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_true_boolean_budget_is_unknown(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = True
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_missing_budget_cost_is_unknown(self):
        p = make_pair()
        del p["candidate"]["budget"]["external_cost_eur"]
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_string_budget_cost_is_unknown(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = "0"
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_nan_budget_cost_is_unknown(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = float("nan")
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_infinite_budget_cost_is_unknown(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = float("inf")
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_numeric_nonzero_budget_preserves_block(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = 0.01
        self.assertEqual(check_pair_with_composed_preflight(p), "BLOCK_NONZERO_EXTERNAL_COST")

    def test_numeric_negative_budget_preserves_block(self):
        p = make_pair()
        p["candidate"]["budget"]["external_cost_eur"] = -0.01
        self.assertEqual(check_pair_with_composed_preflight(p), "BLOCK_NONZERO_EXTERNAL_COST")

    def test_unhashable_verdict_list_becomes_unknown(self):
        p = make_pair()
        p["candidate"]["quality"]["verdict"] = ["PASS"]
        with self.assertRaises(TypeError):
            source_check_pair(p)
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_unhashable_verdict_dict_becomes_unknown(self):
        p = make_pair()
        p["candidate"]["quality"]["verdict"] = {"value": "PASS"}
        with self.assertRaises(TypeError):
            source_check_pair(p)
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_unhashable_oracle_list_becomes_unknown(self):
        p = make_pair()
        p["candidate"]["quality"]["oracle_kind"] = ["deterministic_test"]
        with self.assertRaises(TypeError):
            source_check_pair(p)
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_unhashable_oracle_dict_becomes_unknown(self):
        p = make_pair()
        p["candidate"]["quality"]["oracle_kind"] = {"value": "deterministic_test"}
        with self.assertRaises(TypeError):
            source_check_pair(p)
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_unknown_verdict_string_is_unknown(self):
        p = make_pair()
        p["candidate"]["quality"]["verdict"] = "UNCLASSIFIED"
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_unknown_oracle_string_is_unknown(self):
        p = make_pair()
        p["candidate"]["quality"]["oracle_kind"] = "model_judge_only"
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_valid_verdicts_preserved(self):
        for verdict in VALID_VERDICTS:
            p = make_pair()
            p["candidate"]["quality"]["verdict"] = verdict
            self.assertEqual(check_pair_with_composed_preflight(p),
                             "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")

    def test_valid_oracle_kinds_preserved(self):
        for oracle in VALID_ORACLES:
            p = make_pair()
            p["candidate"]["quality"]["oracle_kind"] = oracle
            self.assertEqual(check_pair_with_composed_preflight(p),
                             "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")

    def test_bad_baseline_is_checked_too(self):
        p = make_pair()
        p["baseline"]["budget"]["external_cost_eur"] = False
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_bad_baseline_quality_is_checked_too(self):
        p = make_pair()
        p["baseline"]["quality"]["verdict"] = []
        self.assertEqual(check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_bad_pair_shape_is_unknown(self):
        self.assertEqual(check_pair_with_composed_preflight({"baseline": make_run()}),
                         "UNKNOWN_PAIR_SHAPE")

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ComposedQualityCostPreflightTests)
    result = unittest.TextTestRunner(stream=__import__("sys").stdout, verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
