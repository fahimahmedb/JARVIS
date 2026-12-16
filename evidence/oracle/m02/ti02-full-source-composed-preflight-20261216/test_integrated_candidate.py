#!/usr/bin/env python3
"""Tests for composing TI02 preflight with the exact full-source check_pair()."""
import hashlib
import importlib.util
import math
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("integrated_candidate", Path(__file__).with_name("integrated_candidate.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
source = module.source


def pair():
    return {"baseline": source.make_run("baseline"), "candidate": source.make_run("candidate")}


class TestFullSourceComposition(unittest.TestCase):
    def test_exact_source_module_path_is_loaded(self):
        self.assertEqual(Path(source.__file__).resolve(), Path(module.SOURCE_PATH).resolve())

    def test_exact_source_module_blob_matches_pin(self):
        data = Path(source.__file__).read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        self.assertEqual(blob, module.SOURCE_BLOB)

    def test_nominal_pair_passes_through_full_source(self):
        p = pair()
        self.assertEqual(source.check_pair(p), "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")
        self.assertEqual(module.check_pair_with_composed_preflight(p), "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")

    def test_boolean_budget_false_is_unknown_before_source(self):
        p = pair(); p["candidate"]["budget"]["external_cost_eur"] = False
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_unhashable_verdict_is_unknown_before_source(self):
        p = pair(); p["candidate"]["quality"]["verdict"] = ["PASS"]
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_unhashable_oracle_kind_is_unknown_before_source(self):
        p = pair(); p["candidate"]["quality"]["oracle_kind"] = {"value": "deterministic_test"}
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_nonzero_numeric_budget_cost_remains_blocked(self):
        p = pair(); p["candidate"]["budget"]["external_cost_eur"] = 0.01
        self.assertEqual(module.check_pair_with_composed_preflight(p), "BLOCK_NONZERO_EXTERNAL_COST")

    def test_full_source_rejects_missing_total_dictionary(self):
        p = pair(); p["candidate"]["total"] = None
        self.assertEqual(source.check_pair(p), "UNKNOWN_TOTAL_OR_BUDGET")
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_TOTAL_OR_BUDGET")

    def test_full_source_rejects_non_dictionary_total(self):
        p = pair(); p["candidate"]["total"] = []
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_TOTAL_OR_BUDGET")

    def test_full_source_rejects_boolean_total_external_cost(self):
        p = pair(); p["candidate"]["total"]["external_cost_eur"] = False
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_TOTAL_MEASURE")

    def test_full_source_rejects_nonfinite_total_external_cost(self):
        p = pair(); p["candidate"]["total"]["external_cost_eur"] = float("nan")
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_TOTAL_MEASURE")

    def test_full_source_rejects_missing_cost_component(self):
        p = pair(); del p["candidate"]["components"]["routing"]
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_COST_COMPONENTS_INCOMPLETE")

    def test_full_source_rejects_component_provenance_shape(self):
        p = pair(); p["candidate"]["components"]["routing"] = None
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_COMPONENT_PROVENANCE")

    def test_full_source_rejects_ledger_arithmetic_mismatch(self):
        p = pair(); p["candidate"]["total"]["tokens_in"] += 1
        self.assertEqual(module.check_pair_with_composed_preflight(p), "BLOCK_LEDGER_ARITHMETIC_MISMATCH")

    def test_full_source_rejects_bad_quality_receipt_hash(self):
        p = pair(); p["candidate"]["quality"]["receipt_sha256"] = "bad"
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

    def test_full_source_rejects_missing_budget_cap(self):
        p = pair(); del p["candidate"]["budget"]["cpu_ms"]
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_full_source_rejects_bad_baseline_total(self):
        p = pair(); p["baseline"]["total"] = None
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_TOTAL_OR_BUDGET")

    def test_full_source_rejects_bad_baseline_budget(self):
        p = pair(); p["baseline"]["budget"]["external_cost_eur"] = False
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_pair_shape_guard_is_preserved(self):
        self.assertEqual(module.check_pair_with_composed_preflight({"baseline": source.make_run("baseline")}),
                         "UNKNOWN_PAIR_SHAPE")

    def test_nonfinite_budget_cost_is_unknown(self):
        p = pair(); p["candidate"]["budget"]["external_cost_eur"] = float("inf")
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_BUDGET_CAP")

    def test_negative_budget_cost_remains_blocked(self):
        p = pair(); p["candidate"]["budget"]["external_cost_eur"] = -0.01
        self.assertEqual(module.check_pair_with_composed_preflight(p), "BLOCK_NONZERO_EXTERNAL_COST")

    def test_total_cost_component_mismatch_is_blocked(self):
        p = pair(); p["candidate"]["components"]["generation"]["external_cost_eur"] = 0.01
        self.assertEqual(module.check_pair_with_composed_preflight(p), "BLOCK_LEDGER_ARITHMETIC_MISMATCH")

    def test_missing_total_external_cost_is_unknown(self):
        p = pair(); del p["candidate"]["total"]["external_cost_eur"]
        self.assertEqual(module.check_pair_with_composed_preflight(p), "UNKNOWN_TOTAL_MEASURE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
