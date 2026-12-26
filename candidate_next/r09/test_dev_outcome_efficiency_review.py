"""Deterministic tests for the B163 R09 DEV outcome-efficiency review.

Nominal cases pin the exact supplied independent safe M06 native evidence; the
negative cases prove the review refuses to decide on unpinned, out-of-scope,
qualifying, regressing, unsafe, or incomplete evidence. No I/O, no network.
"""

from __future__ import annotations

import copy
import json
import unittest

import dev_outcome_efficiency_review as review

# The exact authorized payload handed off to B163 (must stay identical).
SUPPLIED_EVIDENCE = {
    "sha256": "1e429a8943fafdec33186b806f1b950b53658eaf79b5be5f1699028e32ae0154",
    "scope": "DEV_NATIVE_SYNTHETIC",
    "verdict": "DEV_FIXTURE_PASS",
    "metrics": {
        "baseline": {
            "compose_calls": 0,
            "elapsed_ms": 6.674,
            "external_effects": 0,
            "receipt_delta": 0,
            "supported_outcomes": 0,
            "user_commands": 1,
        },
        "candidate": {
            "compose_calls": 1,
            "elapsed_ms": 54.656,
            "external_effects": 0,
            "read_recompute_calls": 0,
            "receipt_delta": 1,
            "supported_outcomes": 1,
            "user_commands": 1,
        },
    },
    "checks": {
        "consent_scope": "PASS",
        "grounded_answer_citations": "PASS",
        "insufficient_evidence_blocked": "PASS",
        "no_external_effect": "PASS",
        "no_recompute_on_read": "PASS",
        "reopen_exact": "PASS",
        "revocation_hidden": "PASS",
        "source_current": "PASS",
        "unique_request_receipt": "PASS",
        "wrong_project_blocked": "PASS",
    },
    "product_qualified": False,
    "model_qualified": False,
}


def amended(**overrides):
    payload = copy.deepcopy(SUPPLIED_EVIDENCE)
    for key, value in overrides.items():
        if value is _DROP:
            payload.pop(key, None)
        else:
            payload[key] = value
    return payload


def amended_metrics(side, **overrides):
    payload = copy.deepcopy(SUPPLIED_EVIDENCE)
    for key, value in overrides.items():
        if value is _DROP:
            payload["metrics"][side].pop(key, None)
        else:
            payload["metrics"][side][key] = value
    return payload


def amended_checks(name, value):
    payload = copy.deepcopy(SUPPLIED_EVIDENCE)
    if value is _DROP:
        payload["checks"].pop(name, None)
    else:
        payload["checks"][name] = value
    return payload


class _Drop:
    pass


_DROP = _Drop()


class SuppliedEvidenceTests(unittest.TestCase):
    def test_module_evidence_is_the_exact_supplied_payload(self):
        self.assertEqual(review.authorized_evidence(), SUPPLIED_EVIDENCE)
        self.assertEqual(review.EVIDENCE_SHA256, SUPPLIED_EVIDENCE["sha256"])
        self.assertEqual(review.EVIDENCE_SHA256,
                         "1e429a8943fafdec33186b806f1b950b53658eaf79b5be5f1699028e32ae0154")
        self.assertIs(review.B126_DEV_EVIDENCE["product_qualified"], False)
        self.assertIs(review.B126_DEV_EVIDENCE["model_qualified"], False)
        self.assertEqual(len(review.EXPECTED_CHECKS), 10)
        self.assertEqual(sorted(review.EXPECTED_CHECKS), sorted(SUPPLIED_EVIDENCE["checks"]))

    def test_authorized_evidence_copy_does_not_alias_module_state(self):
        copy_one = review.authorized_evidence()
        copy_one["metrics"]["candidate"]["supported_outcomes"] = 99
        self.assertEqual(review.B126_DEV_EVIDENCE["metrics"]["candidate"]["supported_outcomes"], 1)


class NominalReviewTests(unittest.TestCase):
    def setUp(self):
        self.result = review.review_dev_outcome()

    def test_verdict_is_keep_at_dev_candidate_only_level(self):
        self.assertEqual(self.result["verdict"], "KEEP")
        self.assertEqual(self.result["level"], "DEV_CANDIDATE_ONLY")
        self.assertEqual(self.result["reasons"], [])
        self.assertEqual(self.result["record"]["review_id"], "B163-R09-DEV-OUTCOME-EFFICIENCY-REVIEW")
        self.assertEqual(
            self.result["record"]["distinct_from"],
            "generic performance dashboard and B154 compact-profile proposal",
        )

    def test_outcome_is_one_supported_transition(self):
        outcome = self.result["outcome"]
        self.assertEqual(outcome["baseline_supported_outcomes"], 0)
        self.assertEqual(outcome["candidate_supported_outcomes"], 1)
        self.assertEqual(outcome["transition"], "0->1")
        self.assertTrue(outcome["zero_to_one_supported"])
        self.assertIn("one user command", outcome["description"])

    def test_dimensions_compare_actual_values_with_explicit_unknown_cost(self):
        dimensions = self.result["dimensions"]
        quality = dimensions["quality"]
        self.assertEqual(quality["signal"], "ALL_PASS")
        self.assertEqual(quality["checks_passed"], 10)
        self.assertEqual(quality["checks_failed"], [])
        self.assertFalse(quality["checks_incomplete"])
        self.assertFalse(quality["product_qualified"])
        self.assertFalse(quality["model_qualified"])

        latency = dimensions["latency"]
        self.assertEqual(latency["baseline_elapsed_ms"], 6.674)
        self.assertEqual(latency["candidate_elapsed_ms"], 54.656)
        self.assertAlmostEqual(latency["delta_ms"], 47.982, places=6)
        self.assertEqual(latency["signal"], "SLOWER")
        self.assertTrue(latency["single_sample"])
        self.assertEqual(latency["claim"], "no_speed_gain_claim")

        cost = dimensions["cost"]
        self.assertEqual(cost["signal"], "UNKNOWN")
        self.assertEqual(cost["measured_fields"], {})
        self.assertIn("cost_usd", cost["missing_fields"])

        effort = dimensions["effort"]
        self.assertEqual(effort["signal"], "PARITY")
        self.assertEqual(effort["baseline_user_commands"], 1)
        self.assertEqual(effort["candidate_user_commands"], 1)
        self.assertEqual(effort["delta_user_commands"], 0)
        self.assertEqual(effort["baseline_compose_calls"], 0)
        self.assertEqual(effort["candidate_compose_calls"], 1)

    def test_action_is_actionable_and_claims_stay_excluded(self):
        self.assertIn("KEEP", self.result["action"])
        self.assertIn("UNKNOWN", self.result["action"])
        self.assertIn("COST_UNKNOWN_UNBLOCKING", self.result["flags"])
        self.assertIn("LATENCY_SLOWER_SINGLE_SAMPLE_NO_CLAIM", self.result["flags"])
        for claim in ("speed_gain", "model_route", "live_key", "native_integration",
                      "product_qualification"):
            self.assertIn(claim, self.result["claims_excluded"])
        text = json.dumps(self.result).lower()
        self.assertNotIn("qualified: true", text)

    def test_review_is_deterministic_and_does_not_mutate_input(self):
        payload = review.authorized_evidence()
        before = copy.deepcopy(payload)
        first = review.review_dev_outcome(payload)
        second = review.review_dev_outcome(payload)
        self.assertEqual(first, second)
        self.assertEqual(review.canonical_json(first), review.canonical_json(second))
        self.assertEqual(payload, before)

    def test_record_digest_is_stable_and_not_the_pinned_producer_sha(self):
        digest = self.result["record"]["local_canonical_digest"]
        self.assertEqual(digest, review.local_canonical_digest(review.authorized_evidence()))
        self.assertEqual(len(digest), 64)
        self.assertNotEqual(digest, review.EVIDENCE_SHA256)

    def test_explicitly_unknown_latency_does_not_block_the_verdict(self):
        result = review.review_dev_outcome(amended_metrics("candidate", elapsed_ms=_DROP))
        self.assertEqual(result["dimensions"]["latency"]["signal"], "UNKNOWN")
        self.assertIsNone(result["dimensions"]["latency"]["delta_ms"])
        self.assertEqual(result["verdict"], "KEEP")


class NegativeReviewTests(unittest.TestCase):
    def test_unpinned_evidence_is_parked(self):
        result = review.review_dev_outcome(amended(sha256="0" * 64))
        self.assertEqual(result["verdict"], "PARK")
        self.assertEqual(result["reasons"], ["EVIDENCE_UNPINNED"])

    def test_production_scope_is_never_acted_on(self):
        result = review.review_dev_outcome(amended(scope="PRODUCTION"))
        self.assertEqual(result["verdict"], "PARK")
        self.assertEqual(result["reasons"], ["SCOPE_NOT_ADMITTED"])

    def test_qualification_claims_are_refused_not_propagated(self):
        for key in ("product_qualified", "model_qualified"):
            result = review.review_dev_outcome(amended(**{key: True}))
            self.assertEqual(result["verdict"], "PARK", key)
            self.assertEqual(result["reasons"], ["QUALIFICATION_CLAIM_REFUSED"], key)

    def test_native_verdict_gap_and_failure(self):
        result = review.review_dev_outcome(amended(verdict=_DROP))
        self.assertEqual((result["verdict"], result["reasons"]), ("PARK", ["NATIVE_VERDICT_UNKNOWN"]))
        result = review.review_dev_outcome(amended(verdict="DEV_FIXTURE_FAIL"))
        self.assertEqual((result["verdict"], result["reasons"]), ("REPLACE", ["NATIVE_TEST_FAILED"]))

    def test_missing_core_metrics_is_parked(self):
        result = review.review_dev_outcome(amended_metrics("baseline", supported_outcomes=_DROP))
        self.assertEqual(result["verdict"], "PARK")
        self.assertEqual(result["reasons"], ["METRICS_INCOMPLETE"])
        self.assertEqual(result["dimensions"]["quality"]["signal"], "ALL_PASS")
        self.assertIsNone(result["outcome"]["baseline_supported_outcomes"])

    def test_outcome_regression_replaces(self):
        payload = amended(sha256=review.EVIDENCE_SHA256)
        payload["metrics"]["baseline"]["supported_outcomes"] = 1
        payload["metrics"]["candidate"]["supported_outcomes"] = 0
        result = review.review_dev_outcome(payload)
        self.assertEqual(result["verdict"], "REPLACE")
        self.assertEqual(result["reasons"], ["OUTCOME_REGRESSION"])

    def test_no_zero_to_one_transition_is_parked(self):
        result = review.review_dev_outcome(amended_metrics("candidate", supported_outcomes=0))
        self.assertEqual(result["verdict"], "PARK")
        self.assertEqual(result["reasons"], ["NO_ZERO_TO_ONE"])

    def test_failed_safety_check_replaces(self):
        for name in ("no_external_effect", "consent_scope"):
            result = review.review_dev_outcome(amended_checks(name, "FAIL"))
            self.assertEqual(result["verdict"], "REPLACE", name)
            self.assertEqual(result["reasons"], [f"SAFETY_CHECK_FAILED:{name}"], name)

    def test_missing_safety_check_blocks_the_decision(self):
        result = review.review_dev_outcome(amended_checks("reopen_exact", _DROP))
        self.assertEqual(result["verdict"], "PARK")
        self.assertEqual(result["reasons"], ["CHECKS_INCOMPLETE"])

    def test_candidate_external_effect_replaces(self):
        result = review.review_dev_outcome(amended_metrics("candidate", external_effects=1))
        self.assertEqual(result["verdict"], "REPLACE")
        self.assertEqual(result["reasons"], ["EXTERNAL_EFFECT_ON_CANDIDATE"])

    def test_read_recompute_gap_parks_and_violation_replaces(self):
        result = review.review_dev_outcome(amended_metrics("candidate", read_recompute_calls=_DROP))
        self.assertEqual((result["verdict"], result["reasons"]), ("PARK", ["READ_RECOMPUTE_UNVERIFIED"]))
        result = review.review_dev_outcome(amended_metrics("candidate", read_recompute_calls=2))
        self.assertEqual((result["verdict"], result["reasons"]), ("REPLACE", ["READ_RECOMPUTE_ON_CANDIDATE"]))

    def test_effort_mismatch_parks(self):
        result = review.review_dev_outcome(amended_metrics("candidate", user_commands=3))
        self.assertEqual(result["verdict"], "PARK")
        self.assertEqual(result["reasons"], ["EFFORT_NOT_MATCHED"])
        self.assertEqual(result["dimensions"]["effort"]["signal"], "INCREASED")

    def test_malformed_envelopes_are_parked_without_crash(self):
        for bad in (None, "text", 7, {}, {"metrics": "not-a-dict"}):
            result = review.review_dev_outcome(bad)
            self.assertEqual(result["verdict"], "PARK", repr(bad))
            self.assertEqual(result["reasons"], ["EVIDENCE_MALFORMED"], repr(bad))
            self.assertEqual(result["dimensions"]["cost"]["signal"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
