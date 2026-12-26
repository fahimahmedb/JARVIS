from __future__ import annotations

import copy
import json
import unittest
from fractions import Fraction

from decision_sensitivity import analyze_decision


def assumption(
    identifier,
    kind,
    alternative,
    value,
    unit,
    source="engineering",
    low=None,
    high=None,
):
    return {
        "id": identifier,
        "kind": kind,
        "alternative": alternative,
        "low": value if low is None else low,
        "nominal": value,
        "high": value if high is None else high,
        "unit": unit,
        "date": "2026-01-01",
        "source": source,
    }


def case():
    return {
        "as_of": "2026-01-01",
        "criterion": {
            "metric": "net_present_value",
            "currency": "EUR",
            "base_date": "2026-01-01",
            "horizon_years": 2,
        },
        "alternatives": [{"id": "repair"}, {"id": "replace"}],
        "sources": [
            {
                "id": "engineering",
                "status": "verified",
                "date": "2025-12-15",
                "valid_until": "2027-01-01",
            },
            {"id": "finance", "status": "active", "date": "2025-12-20"},
        ],
        "assumptions": [
            assumption("rate", "discount_rate", None, "0", "1/year", "finance"),
            assumption("repair.initial", "initial_cost", "repair", "100", "EUR"),
            assumption("repair.opex", "annual_cost", "repair", "10", "EUR/year"),
            assumption("repair.benefit", "annual_benefit", "repair", "50", "EUR/year"),
            assumption("replace.initial", "initial_cost", "replace", "130", "EUR"),
            assumption("replace.opex", "annual_cost", "replace", "5", "EUR/year"),
            assumption("replace.benefit", "annual_benefit", "replace", "100", "EUR/year"),
        ],
    }


def get_assumption(payload, identifier):
    return next(a for a in payload["assumptions"] if a["id"] == identifier)


def sensitivity_entry(result, identifier):
    return next(s for s in result["sensitivity"] if s["assumption_id"] == identifier)


class DecisionSensitivityTests(unittest.TestCase):
    def test_nominal_exact_arithmetic_and_robust_choice(self):
        result = analyze_decision(case())
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["nominal"]["values"], {"repair": "-20", "replace": "60"})
        self.assertEqual(result["nominal"]["leaders"], ["replace"])
        self.assertEqual(result["proposal"]["kind"], "PREFER_ALTERNATIVE")
        self.assertEqual(result["proposal"]["alternative_id"], "replace")
        self.assertEqual(result["proposal"]["minimum_margin"], {
            "against": "repair",
            "value": "80",
            "unit": "EUR",
        })
        self.assertEqual(result["pairwise"][0]["low"], "-80")

    def test_alternate_choice_and_exact_linear_breakpoint(self):
        payload = case()
        for identifier in ("repair.opex", "replace.opex"):
            get_assumption(payload, identifier).update(nominal="0", low="0", high="0")
        get_assumption(payload, "repair.benefit").update(nominal="60", low="60", high="60")
        get_assumption(payload, "replace.benefit").update(nominal="90", low="90", high="90")
        get_assumption(payload, "replace.initial").update(nominal="150", low="150", high="150")
        get_assumption(payload, "repair.initial").update(low="80", nominal="100", high="120")

        result = analyze_decision(payload)
        self.assertEqual(result["nominal"]["values"], {"repair": "20", "replace": "30"})
        self.assertEqual(result["proposal"]["kind"], "NO_ROBUST_WINNER")
        sensitivity = sensitivity_entry(result, "repair.initial")
        self.assertEqual(sensitivity["leaders_at_low"], ["repair"])
        self.assertEqual(sensitivity["leaders_at_high"], ["replace"])
        self.assertEqual(sensitivity["breakpoints"][0]["at"], "90")
        self.assertEqual(sensitivity["breakpoints"][0]["preferred_at_low"], ["repair"])
        self.assertEqual(sensitivity["breakpoints"][0]["preferred_at_high"], ["replace"])
        self.assertIn("repair.initial", result["proposal"]["question"])
        self.assertIn("90", result["proposal"]["question"])

    def test_pairwise_bounds_retain_shared_discount_correlation(self):
        payload = case()
        payload["criterion"]["horizon_years"] = 1
        get_assumption(payload, "rate").update(low="0", nominal="1/2", high="1")
        values = {
            "repair.initial": "100",
            "repair.opex": "0",
            "repair.benefit": "100",
            "replace.initial": "110",
            "replace.opex": "0",
            "replace.benefit": "105",
        }
        for identifier, value in values.items():
            get_assumption(payload, identifier).update(low=value, nominal=value, high=value)
        result = analyze_decision(payload)
        self.assertEqual(result["nominal"]["values"]["repair"], "-100/3")
        self.assertEqual(result["proposal"]["alternative_id"], "repair")
        self.assertEqual(result["pairwise"][0]["low"], "5")
        self.assertLess(
            Fraction(result["bounded_values"]["repair"]["low"]),
            Fraction(result["bounded_values"]["replace"]["high"]),
        )
        # Independent interval subtraction would overlap; the paired difference
        # remains strictly positive because both alternatives share the rate.
        self.assertEqual(result["pairwise"][0]["strictly_preferred_over_all_bounds"], "repair")

    def test_equivalent_annual_cost_minimizes(self):
        payload = case()
        payload["criterion"]["metric"] = "equivalent_annual_cost"
        for identifier in ("repair.opex", "replace.opex"):
            get_assumption(payload, identifier).update(nominal="0", low="0", high="0")
        get_assumption(payload, "repair.benefit").update(nominal="60", low="60", high="60")
        get_assumption(payload, "replace.benefit").update(nominal="90", low="90", high="90")
        get_assumption(payload, "replace.initial").update(nominal="140", low="140", high="140")
        result = analyze_decision(payload)
        self.assertEqual(result["nominal"]["values"], {"repair": "-10", "replace": "-20"})
        self.assertEqual(result["nominal"]["unit"], "EUR/year")
        self.assertEqual(result["proposal"]["alternative_id"], "replace")
        self.assertEqual(result["proposal"]["minimum_margin"]["value"], "10")

    def test_zero_nominal_does_not_erase_its_uncertain_bounds(self):
        payload = case()
        get_assumption(payload, "repair.initial").update(low="0", nominal="0", high="200")
        for identifier in ("repair.opex", "replace.opex"):
            get_assumption(payload, identifier).update(low="0", nominal="0", high="0")
        for identifier in ("repair.benefit", "replace.benefit"):
            get_assumption(payload, identifier).update(low="100", nominal="100", high="100")
        result = analyze_decision(payload)
        self.assertEqual(result["nominal"]["values"], {"repair": "200", "replace": "70"})
        self.assertEqual(result["bounded_values"]["repair"], {
            "low": "0",
            "high": "200",
            "unit": "EUR",
        })
        self.assertEqual(result["pairwise"][0]["low"], "-70")
        self.assertEqual(result["pairwise"][0]["high"], "130")
        self.assertEqual(result["proposal"]["kind"], "NO_ROBUST_WINNER")

    def test_unit_and_bounds_conflicts_are_not_ranked(self):
        wrong_unit = case()
        get_assumption(wrong_unit, "replace.initial")["unit"] = "USD"
        result = analyze_decision(wrong_unit)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "UNIT_CONFLICT")
        self.assertNotIn("nominal", result)

        bad_bounds = case()
        get_assumption(bad_bounds, "repair.opex").update(low="20", nominal="15", high="10")
        result = analyze_decision(bad_bounds)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "BOUNDS_CONFLICT")
        self.assertEqual(result["proposal"]["kind"], "NO_DECISION")

    def test_scaled_units_and_percent_rate_are_explicitly_normalized(self):
        payload = case()
        payload["criterion"]["horizon_years"] = 1
        get_assumption(payload, "rate").update(nominal="2", low="2", high="2", unit="%/year")
        for identifier in ("repair.initial", "replace.initial"):
            item = get_assumption(payload, identifier)
            item["unit"] = "kEUR"
        for identifier in ("repair.opex", "repair.benefit", "replace.opex", "replace.benefit"):
            get_assumption(payload, identifier)["unit"] = "kEUR/year"
        get_assumption(payload, "repair.initial").update(nominal="100", low="100", high="100")
        get_assumption(payload, "replace.initial").update(nominal="130", low="130", high="130")
        result = analyze_decision(payload)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["nominal"]["values"]["repair"], "-3100000/51")
        self.assertEqual(result["nominal"]["values"]["replace"], "-1880000/51")
        self.assertEqual(sensitivity_entry(result, "rate")["unit"], "1/year")
        self.assertEqual(sensitivity_entry(result, "rate")["nominal"], "0.02")

    def test_missing_assumption_asks_for_explicit_value_including_zero(self):
        payload = case()
        payload["assumptions"] = [
            a for a in payload["assumptions"] if a["id"] != "replace.benefit"
        ]
        result = analyze_decision(payload)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "MISSING_ASSUMPTION")
        self.assertIn("replace", result["proposal"]["question"])
        self.assertIn("annual_benefit", result["proposal"]["question"])
        self.assertIn("Explicit zero", result["proposal"]["question"])

    def test_revoked_source_invalidates_only_the_decision_not_the_evidence(self):
        payload = case()
        payload["sources"][0]["status"] = "revoked"
        original = copy.deepcopy(payload)
        result = analyze_decision(payload)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "SOURCE_REVOKED")
        self.assertIn("engineering", result["proposal"]["question"])
        self.assertNotIn("bounded_values", result)
        self.assertEqual(payload, original)

    def test_unknown_and_binary_float_are_not_silently_quantified(self):
        unknown = case()
        get_assumption(unknown, "repair.initial")["low"] = "unknown"
        result = analyze_decision(unknown)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "UNKNOWN_VALUE")

        false_precision = case()
        get_assumption(false_precision, "repair.initial")["nominal"] = 100.0
        result = analyze_decision(false_precision)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "FALSE_PRECISION")

    def test_date_conflict_and_stale_source_are_distinct(self):
        wrong_date = case()
        get_assumption(wrong_date, "repair.initial")["date"] = "2025-01-01"
        result = analyze_decision(wrong_date)
        self.assertEqual(result["issues"][0]["code"], "DATE_CONFLICT")

        stale = case()
        stale["as_of"] = "2027-01-02"
        result = analyze_decision(stale)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["issues"][0]["code"], "SOURCE_STALE")

    def test_exact_discount_breakpoint(self):
        payload = case()
        payload["criterion"]["horizon_years"] = 1
        get_assumption(payload, "rate").update(low="0", nominal="1/4", high="1")
        values = {
            "repair.initial": "90",
            "repair.opex": "0",
            "repair.benefit": "100",
            "replace.initial": "100",
            "replace.opex": "0",
            "replace.benefit": "115",
        }
        for identifier, value in values.items():
            get_assumption(payload, identifier).update(low=value, nominal=value, high=value)
        result = analyze_decision(payload)
        rate = sensitivity_entry(result, "rate")
        self.assertEqual(rate["leaders_at_low"], ["replace"])
        self.assertEqual(rate["leaders_at_high"], ["repair"])
        self.assertEqual(rate["breakpoints"][0]["kind"], "exact")
        self.assertEqual(rate["breakpoints"][0]["at"], "0.5")
        self.assertIn("0.5", result["proposal"]["question"])

    def test_non_terminating_discount_root_is_bracketed_not_fake_decimal(self):
        payload = case()
        get_assumption(payload, "rate").update(low="0", nominal="1/4", high="2")
        values = {
            "repair.initial": "90",
            "repair.opex": "0",
            "repair.benefit": "100",
            "replace.initial": "100",
            "replace.opex": "0",
            "replace.benefit": "115",
        }
        for identifier, value in values.items():
            get_assumption(payload, identifier).update(low=value, nominal=value, high=value)
        result = analyze_decision(payload)
        breakpoint = sensitivity_entry(result, "rate")["breakpoints"][0]
        self.assertEqual(breakpoint["kind"], "exact_sign_bracket")
        self.assertNotIn("at", breakpoint)
        self.assertEqual(len(breakpoint["between"]), 2)
        self.assertIn("No point estimate", breakpoint["note"])
        self.assertEqual(result["precision"]["probabilities"], "NOT_INFERRED")

    def test_trace_is_json_serializable_and_has_no_action_or_confidence(self):
        payload = case()
        original = copy.deepcopy(payload)
        result = analyze_decision(payload)
        encoded = json.dumps(result, sort_keys=True)
        self.assertEqual(payload, original)
        self.assertNotIn('"confidence":', encoded)
        self.assertNotIn("execute", result["proposal"]["kind"].lower())
        self.assertEqual(result["scope"], "LOCAL_CANDIDATE_ARITHMETIC_ONLY")
        self.assertEqual(result["decision_trace"][-1]["result"], "PREFER_ALTERNATIVE")
        self.assertTrue(any("no external action" in item for item in result["limitations"]))


if __name__ == "__main__":
    unittest.main()
