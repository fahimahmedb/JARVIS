from __future__ import annotations

from copy import deepcopy
import unittest

from evidence_contradiction_resolution import (
    BOUNDARIES,
    INTEGRATION_STATUS,
    SOURCE_REFS,
    reconcile_claims,
)


BASE_REVISION = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SOURCE_SHA = "a" * 64
OTHER_SOURCE_SHA = "b" * 64


def make_claim(claim_id="claim-a", **changes):
    claim = {
        "id": claim_id,
        "value": 8,
        "unit": "verified_tests",
        "source": "receipts/synthetic-primary.json",
        "source_sha256": SOURCE_SHA,
        "revision": BASE_REVISION,
        "observed_at": "2026-12-25T12:00:00Z",
        "permission": "DEV_CANDIDATE_ONLY",
        "status": "active",
    }
    claim.update(changes)
    return claim


def exact_criteria(**changes):
    criteria = {
        "unit": "verified_tests",
        "source": "receipts/synthetic-primary.json",
        "source_sha256": SOURCE_SHA,
        "revision": BASE_REVISION,
        "permission": "DEV_CANDIDATE_ONLY",
    }
    criteria.update(changes)
    return criteria


class EvidenceContradictionResolutionTests(unittest.TestCase):
    def test_nominal_exact_scope_and_explicit_latest_select_one(self):
        older = make_claim("older", value=7, observed_at="2026-12-25T11:00:00Z")
        current = make_claim("current", value=8, observed_at="2026-12-25T12:00:00Z")
        other_unit = make_claim(
            "other-unit", value=8, unit="declared_tests", observed_at="2026-12-25T13:00:00Z"
        )
        claims = [other_unit, older, current]
        original = deepcopy(claims)
        result = reconcile_claims(
            claims,
            exact_criteria(as_of="2026-12-25T12:30:00Z", selection="latest_observed"),
        )

        self.assertEqual(result["status"], "PRIMARY_SELECTED")
        self.assertEqual(result["primary"]["id"], "current")
        self.assertEqual(result["selection_basis"], "EXPLICIT_LATEST_WITHIN_IDENTICAL_SCOPE")
        self.assertIsNone(result["question"])
        self.assertEqual(result["counts"]["eligible"], 2)
        self.assertEqual(result["counts"]["alternatives"], 2)
        reasons = {item["claim"]["id"]: item["reason"] for item in result["alternatives"]}
        self.assertEqual(reasons["older"], "OLDER_THAN_SELECTED_OBSERVATION")
        self.assertEqual(reasons["other-unit"], "OUTSIDE_SUPPLIED_CRITERIA")
        self.assertEqual(claims, original, "reconciliation must not mutate caller evidence")

    def test_exact_source_revision_and_permission_isolate_primary(self):
        requested = make_claim("requested")
        other_revision = make_claim("other-revision", revision="f" * 40)
        other_permission = make_claim("other-permission", permission="READ_ONLY_DIFFERENT_SCOPE")
        result = reconcile_claims(
            [other_revision, other_permission, requested], exact_criteria()
        )

        self.assertEqual(result["primary"]["id"], "requested")
        self.assertEqual(result["counts"]["unique_active"], 3)
        self.assertEqual(result["counts"]["eligible"], 1)
        self.assertEqual(
            {item["claim"]["id"] for item in result["alternatives"]},
            {"other-revision", "other-permission"},
        )

    def test_conflicting_values_remain_alternatives_with_discriminating_question(self):
        first = make_claim("receipt-a", value=7)
        second = make_claim("receipt-b", value=8)
        result = reconcile_claims([first, second], exact_criteria())

        self.assertEqual(result["status"], "AMBIGUOUS")
        self.assertIsNone(result["primary"])
        self.assertIsNone(result["selection_basis"])
        self.assertEqual(result["unresolved_dimensions"], ["value"])
        self.assertEqual(len(result["alternatives"]), 2)
        self.assertTrue(
            all(item["reason"] == "UNRESOLVED_ALTERNATIVE" for item in result["alternatives"])
        )
        self.assertIn("value", result["question"])
        self.assertIn("receipt-a", result["question"])
        self.assertIn("receipt-b", result["question"])

    def test_latest_cannot_choose_across_different_sources(self):
        old_source = make_claim("old-source", observed_at="2026-12-25T11:00:00Z")
        new_other_source = make_claim(
            "new-other-source",
            source="receipts/other.json",
            source_sha256=OTHER_SOURCE_SHA,
            observed_at="2026-12-25T13:00:00Z",
        )
        result = reconcile_claims(
            [old_source, new_other_source], {"selection": "latest_observed"}
        )

        self.assertEqual(result["status"], "AMBIGUOUS")
        self.assertIsNone(result["primary"])
        self.assertIn("source", result["unresolved_dimensions"])
        self.assertIn("source_sha256", result["unresolved_dimensions"])

    def test_equal_latest_timestamps_do_not_break_tie_arbitrarily(self):
        first = make_claim("a", value=7)
        second = make_claim("b", value=8)
        result = reconcile_claims(
            [first, second], exact_criteria(selection="latest_observed")
        )

        self.assertEqual(result["status"], "AMBIGUOUS")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["unresolved_dimensions"], ["value"])

    def test_revoked_newer_claim_is_rejected_not_promoted(self):
        active = make_claim("active", value=7, observed_at="2026-12-25T11:00:00Z")
        revoked = make_claim(
            "revoked",
            value=99,
            observed_at="2026-12-25T13:00:00Z",
            status="revoked",
        )
        result = reconcile_claims(
            [revoked, active],
            exact_criteria(as_of="2026-12-25T14:00:00Z", selection="latest_observed"),
        )

        self.assertEqual(result["primary"]["id"], "active")
        self.assertEqual(result["counts"]["revoked"], 1)
        rejection = next(item for item in result["rejected"] if item["claim_id"] == "revoked")
        self.assertIn("REVOKED", rejection["reasons"])
        self.assertEqual(rejection["claim"]["value"], 99, "negative evidence is preserved")

    def test_only_revoked_evidence_yields_no_primary(self):
        result = reconcile_claims([make_claim(revoked=True)], exact_criteria())

        self.assertEqual(result["status"], "NO_ADMISSIBLE_CLAIM")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["counts"]["revoked"], 1)
        self.assertIn("Which active, valid primary receipt", result["question"])

    def test_duplicate_copies_are_not_counted_as_independent_support(self):
        first = make_claim("a-original")
        copy = make_claim("z-copy")
        result = reconcile_claims([copy, first], exact_criteria())

        self.assertEqual(result["primary"]["id"], "a-original")
        self.assertEqual(result["counts"]["supplied"], 2)
        self.assertEqual(result["counts"]["unique_active"], 1)
        self.assertEqual(result["counts"]["duplicate_submissions"], 1)
        duplicate = result["rejected"][0]
        self.assertEqual(duplicate["claim_id"], "z-copy")
        self.assertEqual(duplicate["duplicate_of"], "a-original")
        self.assertEqual(duplicate["reasons"], ["DUPLICATE_EVIDENCE"])

    def test_same_id_cannot_hide_a_different_claim(self):
        first = make_claim("same-id", value=7)
        conflicting = make_claim("same-id", value=8)
        result = reconcile_claims([first, conflicting], exact_criteria())

        self.assertEqual(result["status"], "AMBIGUOUS")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["counts"]["duplicate_submissions"], 0)
        self.assertEqual(result["counts"]["unique_active"], 2)
        self.assertEqual(result["unresolved_dimensions"], ["identity", "value"])
        self.assertEqual(
            {item["claim"]["value"] for item in result["alternatives"]}, {7, 8}
        )

    def test_false_decimal_precision_is_rejected_exactly(self):
        result = reconcile_claims(
            [make_claim(value="12.3400")],
            exact_criteria(max_decimal_places=2),
        )

        self.assertEqual(result["status"], "NO_ADMISSIBLE_CLAIM")
        self.assertEqual(result["counts"]["false_precision"], 1)
        self.assertIn("FALSE_PRECISION", result["rejected"][0]["reasons"])
        self.assertIsNone(result["primary"])

        accepted = reconcile_claims(
            [make_claim(value="12.34")], exact_criteria(max_decimal_places=2)
        )
        self.assertEqual(accepted["primary"]["value"], "12.34")

    def test_non_finite_number_is_invalid_not_a_numeric_result(self):
        result = reconcile_claims([make_claim(value=float("nan"))], exact_criteria())

        self.assertEqual(result["status"], "NO_ADMISSIBLE_CLAIM")
        self.assertIn("INVALID_VALUE", result["rejected"][0]["reasons"])
        self.assertIn("INVALID_JSON", result["rejected"][0]["reasons"])
        self.assertNotIn("claim", result["rejected"][0])

    def test_naive_or_excessively_precise_timing_is_rejected(self):
        naive = make_claim("naive", observed_at="2026-12-25T12:00:00")
        picoseconds = make_claim("picoseconds", observed_at="2026-12-25T12:00:00.1234567Z")
        result = reconcile_claims([naive, picoseconds], exact_criteria())

        self.assertEqual(result["status"], "NO_ADMISSIBLE_CLAIM")
        self.assertEqual(result["counts"]["unique_active"], 0)
        for rejection in result["rejected"]:
            self.assertIn("INVALID_OBSERVED_AT", rejection["reasons"])

    def test_as_of_excludes_future_claim_without_erasing_it(self):
        future = make_claim(observed_at="2026-12-25T12:00:01Z")
        result = reconcile_claims(
            [future], exact_criteria(as_of="2026-12-25T12:00:00Z")
        )

        self.assertEqual(result["status"], "NO_ADMISSIBLE_CLAIM")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["alternatives"][0]["claim"]["id"], "claim-a")
        self.assertEqual(result["alternatives"][0]["differences"], ["after_as_of"])
        self.assertIn("after_as_of", result["question"])

    def test_equivalent_timezone_timestamp_can_be_selected_exactly(self):
        utc = make_claim("utc", observed_at="2026-12-25T12:00:00Z")
        offset = make_claim(
            "offset", value=9, observed_at="2026-12-25T14:00:00+02:00"
        )
        result = reconcile_claims(
            [utc, offset],
            exact_criteria(observed_at="2026-12-25T14:00:00+02:00"),
        )

        self.assertEqual(result["status"], "AMBIGUOUS")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["unresolved_dimensions"], ["value"])
        self.assertNotIn("observed_at", result["unresolved_dimensions"])

    def test_permission_mismatch_is_not_an_implicit_grant(self):
        claim = make_claim(permission="PRODUCTION")
        result = reconcile_claims([claim], exact_criteria())

        self.assertEqual(result["status"], "NO_ADMISSIBLE_CLAIM")
        self.assertIsNone(result["primary"])
        self.assertEqual(result["alternatives"][0]["differences"], ["permission"])
        self.assertEqual(result["alternatives"][0]["claim"]["permission"], "PRODUCTION")

    def test_missing_provenance_fields_fail_closed(self):
        claim = make_claim()
        del claim["unit"]
        del claim["source"]
        del claim["revision"]
        result = reconcile_claims([claim], exact_criteria())

        self.assertIsNone(result["primary"])
        reasons = result["rejected"][0]["reasons"]
        self.assertIn("INVALID_UNIT", reasons)
        self.assertIn("INVALID_SOURCE", reasons)
        self.assertIn("INVALID_REVISION", reasons)

    def test_unknown_or_ambiguous_criteria_are_refused(self):
        with self.assertRaisesRegex(ValueError, "unsupported criteria: max_age"):
            reconcile_claims([], {"max_age": 60})
        with self.assertRaisesRegex(ValueError, "selection"):
            reconcile_claims([], {"selection": "majority"})
        with self.assertRaisesRegex(ValueError, "max_decimal_places"):
            reconcile_claims([], {"max_decimal_places": -1})

    def test_reordering_copies_does_not_change_result(self):
        claims = [
            make_claim("z-copy"),
            make_claim("a-original"),
            make_claim("other", value=9, source="receipts/other.json"),
        ]
        criteria = exact_criteria()
        forward = reconcile_claims(claims, criteria)
        backward = reconcile_claims(list(reversed(claims)), criteria)
        self.assertEqual(forward, backward)

    def test_scope_is_independent_and_distinct_from_b42_and_b56(self):
        self.assertEqual(INTEGRATION_STATUS, "UNKNOWN")
        self.assertIn("freshness", BOUNDARIES["B42"])
        self.assertIn("synthesis", BOUNDARIES["B56"])
        self.assertEqual(
            SOURCE_REFS,
            (
                "PRODUCT:F04",
                "PRODUCT:F05",
                "PRODUCT:F09",
                "PRODUCT:F16",
                "PRODUCT:F17",
                "INT:INT01",
                "INT:INT02",
            ),
        )
        result = reconcile_claims([make_claim(value=7), make_claim("other", value=9)])
        self.assertNotIn("synthesis", result)
        self.assertNotIn("fresh", result)
        self.assertEqual(len(result["alternatives"]), 2)


if __name__ == "__main__":
    unittest.main()
