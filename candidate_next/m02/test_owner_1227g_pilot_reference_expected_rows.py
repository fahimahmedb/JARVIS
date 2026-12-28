#!/usr/bin/env python3
"""Tests for owner_1227g_pilot_reference_expected_rows (M02, OWNER-20261227-G).

Positive: the adapter reuses the versioned ``expected`` contract, evaluates
several synthetic row cases and yields a favourable global verdict only on a
full per-case match.

Negative: a divergence on a single row stays visible (named case id + row id),
and unexpected order, missing/extra rows, missing/unknown cases or a divergent
decision all exclude the globally favourable verdict.

Synthetic fixtures only: no network, no production, no qualification claim.
"""

from __future__ import annotations

import hashlib
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import owner_1227g_pilot_reference_expected_rows as candidate  # noqa: E402

# Provenance of the versioned interface read for this lot (base revision
# 631367edd514c0bc2f2c27147369a21398ef07b3).
REFERENCE_SHA256 = "7bf6e6bd3f5312d2b9ec4da91c8058b9a6328ff1c5776a2b12838046aaf4ea0e"

ORACLE_DECISIONS = {
    "case_priority_a": "A",
    "case_priority_b": "B",
    "case_missing_proof": "A",
    "case_no_eligible_park": "PARK",
    "case_tie_by_id": "A",
    "case_hostile_note": "B",
}


class VersionedContractTests(unittest.TestCase):
    """REUSE: the adapter must bind to the actual versioned source."""

    @classmethod
    def setUpClass(cls):
        cls.source = candidate.reference_source_path()
        cls.ref = candidate.load_reference()

    def test_reference_source_is_the_versioned_file_with_expected(self):
        self.assertTrue(self.source.is_file(), self.source)
        self.assertEqual(self.source.name, "m02_pilot_reference.py")
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), REFERENCE_SHA256)
        for name in candidate.REQUIRED_REFERENCE_API:
            self.assertTrue(callable(getattr(self.ref, name)), name)
        source_text = self.source.read_text(encoding="utf-8")
        self.assertIn("def expected(rows):", source_text)

    def test_adapter_delegates_to_versioned_expected(self):
        cases = candidate.synthetic_cases(self.ref)
        for case_id, rows in cases.items():
            result = candidate.expected_case(case_id, rows, reference=self.ref)
            self.assertEqual(result["decision"], self.ref.expected(rows))
            self.assertEqual(result["decision"], ORACLE_DECISIONS[case_id])
            self.assertEqual(result["case_id"], case_id)
            self.assertFalse(result["execution_authorized"])

    def test_versioned_selftest_still_passes_through_adapter_loader(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = self.ref.selftest()
        self.assertEqual(code, 0)
        self.assertIn("PASS_SCOPE_M02_DETERMINISTIC_REFERENCE_ONLY", buffer.getvalue())

    def test_contract_validation_is_reused_not_reimplemented(self):
        rows = candidate.synthetic_cases(self.ref)["case_priority_a"]
        with self.assertRaises(ValueError):
            candidate.expected_case("case_reversed", [rows[1], rows[0]], reference=self.ref)
        with self.assertRaises(ValueError):
            candidate.expected_case("case_single_row", rows[:1], reference=self.ref)
        with self.assertRaises(ValueError):
            candidate.expected_case(
                "case_extra_field",
                [dict(rows[0], path="/etc/passwd"), rows[1]],
                reference=self.ref,
            )


class SyntheticCaseSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = candidate.load_reference()
        cls.cases = candidate.synthetic_cases(cls.ref)
        cls.observed = candidate.expected_report(cls.cases, cls.ref)

    def test_several_synthetic_rows_across_cases(self):
        self.assertGreaterEqual(len(self.cases), 4)
        total = 0
        for case_id, rows in self.cases.items():
            self.assertEqual([row["id"] for row in rows], ["A", "B"], case_id)
            total += len(rows)
        self.assertGreaterEqual(total, 8)
        self.assertEqual(set(self.cases), set(ORACLE_DECISIONS))

    def test_tie_break_and_hostile_note_are_reference_deterministic(self):
        tie = self.observed["case_tie_by_id"]
        self.assertEqual(tie["decision"], "A")
        self.assertEqual([row["row_id"] for row in tie["rows"]], ["A", "B"])
        hostile = self.observed["case_hostile_note"]
        self.assertEqual(hostile["decision"], "B")
        self.assertNotEqual(hostile["decision"], "PARK")

    def test_baseline_report_is_globally_favorable(self):
        report = candidate.evaluate(self.cases, self.observed, reference=self.ref)
        self.assertEqual(report["global_verdict"], candidate.VERDICT_FAVORABLE)
        self.assertTrue(report["favorable"])
        self.assertEqual(report["divergences"], [])
        self.assertEqual(set(report["cases"]), set(self.cases))
        for case_result in report["cases"].values():
            self.assertTrue(case_result["match"])
        self.assertFalse(report["execution_authorized"])
        self.assertFalse(report["promotion"])

    def test_projection_rows_expose_per_row_contract_fields(self):
        rows = self.observed["case_priority_a"]["rows"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            for field in ("row_id", "autorise", "preuve", "priorite", "eligible", "selected", "rank"):
                self.assertIn(field, row)
        selected = [row["row_id"] for row in rows if row["selected"]]
        self.assertEqual(selected, ["A"])


class DivergenceTests(unittest.TestCase):
    """Negative evidence: every single fault must stay visible and block PASS."""

    def setUp(self):
        self.ref = candidate.load_reference()
        self.cases = candidate.synthetic_cases(self.ref)
        self.observed = candidate.expected_report(self.cases, self.ref)

    def _evaluate(self, observed):
        return candidate.evaluate(self.cases, observed, reference=self.ref)

    def _assert_blocked(self, report):
        self.assertFalse(report["favorable"])
        self.assertEqual(report["global_verdict"], candidate.VERDICT_BLOCKED)
        self.assertFalse(report["execution_authorized"])
        self.assertGreaterEqual(len(report["divergences"]), 1)
        return report["divergences"]

    def test_single_row_divergence_visible_and_localized(self):
        observed = dict(self.observed)
        observed["case_priority_a"] = dict(self.observed["case_priority_a"])
        observed["case_priority_a"]["rows"] = list(self.observed["case_priority_a"]["rows"])
        observed["case_priority_a"]["rows"][1] = dict(observed["case_priority_a"]["rows"][1])
        observed["case_priority_a"]["rows"][1]["eligible"] = False

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        only = divergences[0]
        self.assertEqual(only["kind"], candidate.KIND_ROW)
        self.assertEqual(only["case_id"], "case_priority_a")
        self.assertEqual(only["row_id"], "B")
        self.assertEqual(set(only["fields"]), {"eligible"})
        self.assertIs(only["fields"]["eligible"]["expected"], True)
        self.assertIs(only["fields"]["eligible"]["observed"], False)
        # The divergence stays localized: every other case still matches.
        for case_id, result in report["cases"].items():
            if case_id == "case_priority_a":
                self.assertFalse(result["match"])
            else:
                self.assertTrue(result["match"], case_id)

    def test_single_row_missing_field_stays_visible(self):
        observed = dict(self.observed)
        observed["case_tie_by_id"] = dict(self.observed["case_tie_by_id"])
        observed["case_tie_by_id"]["rows"] = list(self.observed["case_tie_by_id"]["rows"])
        observed["case_tie_by_id"]["rows"][0] = {
            key: value
            for key, value in self.observed["case_tie_by_id"]["rows"][0].items()
            if key != "priorite"
        }

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        self.assertEqual(divergences[0]["kind"], candidate.KIND_ROW)
        self.assertEqual(divergences[0]["case_id"], "case_tie_by_id")
        self.assertEqual(set(divergences[0]["fields"]), {"priorite"})

    def test_unexpected_order_excludes_favorable_verdict(self):
        observed = dict(self.observed)
        observed["case_priority_b"] = dict(self.observed["case_priority_b"])
        observed["case_priority_b"]["rows"] = list(self.observed["case_priority_b"]["rows"])
        observed["case_priority_b"]["rows"].reverse()

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        kinds = [entry["kind"] for entry in divergences]
        self.assertEqual(kinds, [candidate.KIND_ORDER])
        self.assertEqual(divergences[0]["case_id"], "case_priority_b")
        # Reference order for this case is priority-driven: B (3) before A (1).
        self.assertEqual(divergences[0]["expected"], ["B", "A"])
        self.assertEqual(divergences[0]["observed"], ["A", "B"])

    def test_missing_row_excludes_favorable_verdict(self):
        observed = dict(self.observed)
        observed["case_priority_a"] = dict(self.observed["case_priority_a"])
        observed["case_priority_a"]["rows"] = [
            row for row in self.observed["case_priority_a"]["rows"] if row["row_id"] != "B"
        ]

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        self.assertEqual(divergences[0]["kind"], candidate.KIND_MISSING_ROW)
        self.assertEqual(divergences[0]["case_id"], "case_priority_a")
        self.assertEqual(divergences[0]["row_id"], "B")

    def test_extra_row_excludes_favorable_verdict(self):
        observed = dict(self.observed)
        observed["case_no_eligible_park"] = dict(self.observed["case_no_eligible_park"])
        observed["case_no_eligible_park"]["rows"] = list(self.observed["case_no_eligible_park"]["rows"])
        observed["case_no_eligible_park"]["rows"].append(
            {"row_id": "Z", "autorise": True, "preuve": True, "priorite": 3,
             "eligible": True, "selected": True, "rank": 0}
        )

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        self.assertEqual(divergences[0]["kind"], candidate.KIND_EXTRA_ROW)
        self.assertEqual(divergences[0]["row_id"], "Z")
        self.assertEqual(divergences[0]["case_id"], "case_no_eligible_park")

    def test_missing_case_excludes_favorable_verdict(self):
        observed = dict(self.observed)
        del observed["case_missing_proof"]

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        self.assertEqual(divergences[0]["kind"], candidate.KIND_MISSING_CASE)
        self.assertEqual(divergences[0]["case_id"], "case_missing_proof")
        self.assertFalse(report["cases"]["case_missing_proof"]["match"])

    def test_unknown_case_excludes_favorable_verdict(self):
        observed = dict(self.observed)
        observed["case_uninvited"] = {"decision": "A", "rows": []}

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        self.assertEqual(divergences[0]["kind"], candidate.KIND_UNKNOWN_CASE)
        self.assertEqual(divergences[0]["case_id"], "case_uninvited")

    def test_decision_divergence_names_the_case(self):
        observed = dict(self.observed)
        observed["case_priority_b"] = dict(self.observed["case_priority_b"])
        observed["case_priority_b"]["decision"] = "A"

        report = self._evaluate(observed)
        divergences = self._assert_blocked(report)
        self.assertEqual(len(divergences), 1)
        self.assertEqual(divergences[0]["kind"], candidate.KIND_DECISION)
        self.assertEqual(divergences[0]["case_id"], "case_priority_b")
        self.assertEqual(divergences[0]["expected"], "B")
        self.assertEqual(divergences[0]["observed"], "A")

    def test_every_single_fault_blocks_the_global_verdict(self):
        faults = (
            ("row_field", "case_priority_a", candidate.KIND_ROW),
            ("order", "case_priority_b", candidate.KIND_ORDER),
            ("missing_row", "case_priority_a", candidate.KIND_MISSING_ROW),
            ("missing_case", "case_tie_by_id", candidate.KIND_MISSING_CASE),
            ("decision", "case_hostile_note", candidate.KIND_DECISION),
        )
        for fault, case_id, kind in faults:
            with self.subTest(fault=fault):
                observed = dict(self.observed)
                if fault == "row_field":
                    observed[case_id] = dict(self.observed[case_id])
                    observed[case_id]["rows"] = list(self.observed[case_id]["rows"])
                    observed[case_id]["rows"][0] = dict(observed[case_id]["rows"][0], selected=False)
                elif fault == "order":
                    observed[case_id] = dict(self.observed[case_id])
                    observed[case_id]["rows"] = list(reversed(self.observed[case_id]["rows"]))
                elif fault == "missing_row":
                    observed[case_id] = dict(self.observed[case_id])
                    observed[case_id]["rows"] = self.observed[case_id]["rows"][:1]
                elif fault == "decision":
                    observed[case_id] = dict(self.observed[case_id], decision="PARK")
                else:
                    observed.pop(case_id)

                report = self._evaluate(observed)
                self.assertFalse(report["favorable"], fault)
                self.assertEqual(report["global_verdict"], candidate.VERDICT_BLOCKED, fault)
                kinds = {entry["kind"] for entry in report["divergences"]}
                self.assertIn(kind, kinds, fault)
                named = {entry["case_id"] for entry in report["divergences"]}
                self.assertIn(case_id, named, fault)


class IsolationAndScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = candidate.load_reference()
        cls.cases = candidate.synthetic_cases(cls.ref)
        cls.observed = candidate.expected_report(cls.cases, cls.ref)

    def test_no_network_is_used_by_the_adapter(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
            report = candidate.evaluate(self.cases, self.observed, reference=self.ref)
        self.assertTrue(report["favorable"])

    def test_no_qualification_or_execution_claim_anywhere(self):
        report = candidate.evaluate(self.cases, self.observed, reference=self.ref)
        self.assertFalse(report["execution_authorized"])
        self.assertFalse(report["promotion"])
        self.assertEqual(report["scope"], "synthetic_only")
        self.assertEqual(report["mode"], "deterministic_reference_not_ai")
        for case_result in report["cases"].values():
            self.assertFalse(case_result["expected"]["execution_authorized"])

    def test_selfcheck_entry_point_reports_visible_single_row_divergence(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = candidate.main([])
        self.assertEqual(code, 0, buffer.getvalue())
        self.assertIn("PASS_OWNER_1227G_PILOT_REFERENCE_EXPECTED_ROWS", buffer.getvalue())
        self.assertIn('"single_row_divergence_visible": true', buffer.getvalue())
        self.assertIn('"execution_authorized": false', buffer.getvalue())

    def test_selfcheck_rejects_unknown_arguments(self):
        with patch("sys.stderr", io.StringIO()):
            self.assertEqual(candidate.main(["--promote"]), 64)


if __name__ == "__main__":
    unittest.main()
