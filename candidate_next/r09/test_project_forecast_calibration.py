"""Deterministic DEV tests for R09 project forecast calibration (B226).

Exact synthetic fixture pinned by SHA-256
ee93c6da4a40310ea051dfbc7e62c16efdf66955b08a0b927cced5ac83ace8c6
(canonical compact sorted-key JSON). Relative seconds only; no external
effect, no hidden oracle, no product quality claim.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import unittest

try:
    import project_forecast_calibration as pfc
except ImportError:  # direct execution from an arbitrary cwd
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import project_forecast_calibration as pfc

FIXTURE_SHA256 = "ee93c6da4a40310ea051dfbc7e62c16efdf66955b08a0b927cced5ac83ace8c6"
FIXTURE_TEXT = (
    '{"expected":{"cancelled_count":1,"completed_count":4,"coverage_denominator":4,'
    '"coverage_numerator":2,"covered_count":2,"mean_signed_error_s":150,'
    '"median_absolute_error_s":150,"median_signed_error_s":100,"pending_count":1,'
    '"quality_claim":"SYNTHETIC_ONLY"},"rows":[{"actual":1100,"estimate":1000,'
    '"id":"doc-a","issued":100,"lower":900,"receipt":"synthetic-a",'
    '"status":"VERIFIED_COMPLETE","upper":1200},{"actual":1800,"estimate":2000,'
    '"id":"itinerary-b","issued":100,"lower":1750,"receipt":"synthetic-b",'
    '"status":"VERIFIED_COMPLETE","upper":2300},{"actual":3600,"estimate":3000,'
    '"id":"reading-c","issued":100,"lower":2800,"receipt":"synthetic-c",'
    '"status":"VERIFIED_COMPLETE","upper":3200},{"actual":4100,"estimate":4000,'
    '"id":"agenda-d","issued":100,"lower":3900,"receipt":"synthetic-d",'
    '"status":"VERIFIED_COMPLETE","upper":4050},{"actual":null,"estimate":5000,'
    '"id":"draft-e","issued":100,"lower":4800,"receipt":null,"status":"PENDING",'
    '"upper":5200},{"actual":null,"estimate":6000,"id":"list-f","issued":100,'
    '"lower":5800,"receipt":null,"status":"CANCELLED","upper":6200}],'
    '"schema":"R09-PROJECT-FORECAST-CALIBRATION-FIXTURE/1",'
    '"scope":"SYNTHETIC_CIVIL_NOT_ACTUAL_PREDICTIVE_QUALITY",'
    '"time_unit":"relative_seconds"}'
)


def base_fixture() -> dict:
    return json.loads(FIXTURE_TEXT)


def row_of(fixture: dict, row_id: str) -> dict:
    for row in fixture["rows"]:
        if row["id"] == row_id:
            return row
    raise AssertionError(f"row {row_id!r} not found")


def assert_code(test: unittest.TestCase, code: str, fixture: dict) -> None:
    with test.assertRaises(pfc.CalibrationError) as ctx:
        pfc.analyze_project_forecast_calibration(fixture)
    test.assertEqual(code, ctx.exception.code)


class TestFixturePin(unittest.TestCase):
    def test_fixture_text_is_canonical_and_sha_exact(self):
        parsed = json.loads(FIXTURE_TEXT)
        self.assertEqual(FIXTURE_TEXT, pfc.canonical_json(parsed))
        self.assertEqual(FIXTURE_SHA256, hashlib.sha256(
            FIXTURE_TEXT.encode("utf-8")).hexdigest())
        self.assertEqual(FIXTURE_SHA256, pfc.fixture_sha256(parsed))


class TestExactExpectedMetrics(unittest.TestCase):
    def test_every_expected_field_matches_exactly(self):
        fixture = base_fixture()
        result = pfc.analyze_project_forecast_calibration(fixture)
        for key, expected in fixture["expected"].items():
            self.assertIn(key, result)
            self.assertEqual(expected, result[key], msg=key)
        self.assertEqual("SYNTHETIC_ONLY", result["quality_claim"])
        self.assertEqual("relative_seconds", result["time_unit"])

    def test_embedded_expected_block_is_ignored(self):
        full = pfc.analyze_project_forecast_calibration(base_fixture())
        stripped = base_fixture()
        del stripped["expected"]
        self.assertEqual(full, pfc.analyze_project_forecast_calibration(stripped))

    def test_coverage_counts_inclusive_boundary(self):
        fixture = base_fixture()
        row_of(fixture, "agenda-d")["actual"] = 4050  # exactly on upper bound
        result = pfc.analyze_project_forecast_calibration(fixture)
        self.assertEqual(3, result["coverage_numerator"])
        self.assertEqual(4, result["coverage_denominator"])

    def test_per_completed_row_diagnostic(self):
        result = pfc.analyze_project_forecast_calibration(base_fixture())
        self.assertEqual(
            [
                {"id": "agenda-d", "signed_error_s": 100, "covered": False},
                {"id": "doc-a", "signed_error_s": 100, "covered": True},
                {"id": "itinerary-b", "signed_error_s": -200, "covered": True},
                {"id": "reading-c", "signed_error_s": 600, "covered": False},
            ],
            result["per_completed_row"],
        )


class TestUnresolvedAndCancelledAccounting(unittest.TestCase):
    def test_unresolved_and_cancelled_counted_separately(self):
        result = pfc.analyze_project_forecast_calibration(base_fixture())
        self.assertEqual(1, result["pending_count"])
        self.assertEqual(1, result["cancelled_count"])
        self.assertEqual(4, result["completed_count"])
        self.assertEqual(4, result["coverage_denominator"])

    def test_unresolved_never_a_false_negative(self):
        fixture = base_fixture()
        row = row_of(fixture, "draft-e")  # valid but degenerate interval
        row["lower"], row["upper"] = 4990, 5000
        result = pfc.analyze_project_forecast_calibration(fixture)
        self.assertEqual(1, result["pending_count"])
        self.assertEqual(2, result["coverage_numerator"])
        self.assertEqual(4, result["coverage_denominator"])

    def test_cancelled_excluded_from_all_metrics(self):
        with_cancelled = pfc.analyze_project_forecast_calibration(base_fixture())
        fixture = base_fixture()
        fixture["rows"] = [r for r in fixture["rows"] if r["status"] != "CANCELLED"]
        without = pfc.analyze_project_forecast_calibration(fixture)
        self.assertEqual(0, without["cancelled_count"])
        for key in ("median_signed_error_s", "mean_signed_error_s",
                    "median_absolute_error_s", "coverage_numerator",
                    "coverage_denominator"):
            self.assertEqual(with_cancelled[key], without[key], msg=key)

    def test_no_completed_rows_preserves_unknowns(self):
        fixture = base_fixture()
        fixture["rows"] = [r for r in fixture["rows"]
                           if r["status"] in ("PENDING", "CANCELLED")]
        result = pfc.analyze_project_forecast_calibration(fixture)
        self.assertEqual(0, result["completed_count"])
        self.assertIsNone(result["median_signed_error_s"])
        self.assertIsNone(result["mean_signed_error_s"])
        self.assertIsNone(result["coverage_fraction"])
        self.assertEqual(0, result["coverage_denominator"])


class TestRejections(unittest.TestCase):
    def test_duplicate_id_same_receipt(self):
        fixture = base_fixture()
        fixture["rows"].append(copy.deepcopy(row_of(fixture, "doc-a")))
        assert_code(self, "duplicate_id", fixture)

    def test_same_id_different_receipt_is_mismatch(self):
        fixture = base_fixture()
        duplicate = copy.deepcopy(row_of(fixture, "doc-a"))
        duplicate["receipt"] = "synthetic-z"
        fixture["rows"].append(duplicate)
        assert_code(self, "id_receipt_mismatch", fixture)

    def test_same_receipt_different_id_is_mismatch(self):
        fixture = base_fixture()
        row_of(fixture, "itinerary-b")["receipt"] = "synthetic-a"
        assert_code(self, "id_receipt_mismatch", fixture)

    def test_revised_estimate_at_or_after_completion(self):
        for issued in (1100, 1200):
            fixture = base_fixture()
            row_of(fixture, "doc-a")["issued"] = issued
            assert_code(self, "revised_estimate_post_completion", fixture)

    def test_lower_above_upper(self):
        fixture = base_fixture()
        row = row_of(fixture, "doc-a")
        row["lower"], row["upper"] = 1200, 900
        assert_code(self, "invalid_interval", fixture)

    def test_estimate_outside_interval(self):
        fixture = base_fixture()
        row_of(fixture, "doc-a")["estimate"] = 1300
        assert_code(self, "invalid_interval", fixture)

    def test_nonfinite_values_rejected(self):
        for bad in (float("nan"), float("inf")):
            for field in ("actual", "estimate", "lower", "upper", "issued"):
                fixture = base_fixture()
                row_of(fixture, "doc-a")[field] = bad
                assert_code(self, "nonfinite_value", fixture)

    def test_non_numeric_or_bool_or_negative_time_rejected(self):
        cases = [
            ("estimate", "1000", "invalid_value"),
            ("issued", True, "invalid_value"),
            ("issued", -5, "invalid_value"),
            ("actual", "2026-12-26T00:00:00Z", "invalid_value"),
        ]
        for field, bad, code in cases:
            fixture = base_fixture()
            row_of(fixture, "doc-a")[field] = bad
            assert_code(self, code, fixture)

    def test_unsupported_time_unit(self):
        for unit in ("absolute_epoch", "minutes", "relative_milliseconds"):
            fixture = base_fixture()
            fixture["time_unit"] = unit
            assert_code(self, "unsupported_time_unit", fixture)

    def test_unsupported_schema(self):
        fixture = base_fixture()
        fixture["schema"] = "R09-PROJECT-FORECAST-CALIBRATION-FIXTURE/2"
        assert_code(self, "unsupported_schema", fixture)

    def test_completed_row_without_finish_is_unknown(self):
        fixture = base_fixture()
        row_of(fixture, "doc-a")["actual"] = None
        assert_code(self, "completed_unknown", fixture)

    def test_completed_row_without_receipt_is_unknown(self):
        fixture = base_fixture()
        row_of(fixture, "doc-a")["receipt"] = None
        assert_code(self, "completed_unknown", fixture)

    def test_unresolved_row_with_finish_is_mismatch(self):
        fixture = base_fixture()
        row_of(fixture, "draft-e")["actual"] = 5100
        assert_code(self, "status_actual_mismatch", fixture)

    def test_unknown_status_rejected(self):
        fixture = base_fixture()
        row_of(fixture, "doc-a")["status"] = "ABANDONED"
        assert_code(self, "unsupported_status", fixture)

    def test_missing_and_unknown_fields_rejected(self):
        fixture = base_fixture()
        del row_of(fixture, "doc-a")["lower"]
        assert_code(self, "missing_field", fixture)
        fixture = base_fixture()
        row_of(fixture, "doc-a")["revised_estimate"] = 999
        assert_code(self, "unknown_field", fixture)
        fixture = base_fixture()
        fixture["oracle"] = {}
        assert_code(self, "unknown_field", fixture)

    def test_malformed_rows_rejected(self):
        for bad_rows in ("rows", [{"id": "x"}], [None]):
            fixture = base_fixture()
            fixture["rows"] = bad_rows
            with self.assertRaises(pfc.CalibrationError):
                pfc.analyze_project_forecast_calibration(fixture)


class TestNoAutoChangeNoQualityClaim(unittest.TestCase):
    def test_input_never_mutated(self):
        fixture = base_fixture()
        untouched = copy.deepcopy(fixture)
        pfc.analyze_project_forecast_calibration(fixture)
        self.assertEqual(untouched, fixture)

    def test_result_claims_no_change_and_no_actual_quality(self):
        result = pfc.analyze_project_forecast_calibration(base_fixture())
        self.assertEqual("SYNTHETIC_ONLY", result["quality_claim"])
        self.assertFalse(result["auto_change"])
        self.assertFalse(result["auto_reforecast"])
        serialized = pfc.canonical_json(result)
        for forbidden in ("revised_estimate", "new_estimate", "reforecast"):
            self.assertNotIn(forbidden, serialized.replace("auto_reforecast", ""))
        self.assertEqual(
            base_fixture()["scope"],
            result["scope"],
        )


if __name__ == "__main__":
    unittest.main()
