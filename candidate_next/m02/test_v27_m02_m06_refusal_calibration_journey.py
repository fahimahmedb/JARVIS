"""Acceptance tests for the M02 -> M06 refusal calibration user journey.

Nominal, boundary and adversarial cases for the four Controller acceptance
criteria:

* chat caller routes an M02 abstention through M06 calibration fixtures and
  returns a refusal decision with a recorded calibration id;
* the regression check compares refusal rate and calibration error with the
  current candidate and fails on measurable drift;
* a missing calibration fixture abstains and never emits a confident answer;
* malformed M02 verifier output is rejected before M06 calibration applies.

All fixtures are synthetic in-memory values: no network, model, wall clock,
secret, registry or production surface is used.  Run from the repository
root with the Controller's exact unittest discovery command:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_m02_m06_refusal_calibration_journey.py
"""

from __future__ import annotations

import copy
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m06_refusal_calibration_journey as mod  # noqa: E402


def valid_output(**overrides):
    """A structurally valid M02 abstention verifier payload."""
    payload = mod.make_verifier_output("m06-cal-a")
    payload.update(overrides)
    return payload


def output(calibration_id="m06-cal-a", **overrides):
    return mod.make_verifier_output(calibration_id, **overrides)


def fixture_b(calibration_id="m06-cal-b"):
    """A fixture whose calibration error is exactly 0.06."""
    return mod.CalibrationFixture(
        calibration_id=calibration_id,
        bins=(mod.CalibrationBin(confidence=0.50, count=10, outcome_rate=0.44),),
    )


def metrics(**overrides):
    kwargs = dict(
        total=4,
        refusals=2,
        abstained=1,
        rejected=1,
        answered=0,
        refusal_rate=0.5,
        calibration_error=0.05,
    )
    kwargs.update(overrides)
    return mod.SuiteMetrics(**kwargs)


# ---------------------------------------------------------------------------
# Nominal acceptance: abstention -> fixture -> refusal with calibration id
# ---------------------------------------------------------------------------


class TestNominalRefusalJourney(unittest.TestCase):
    def test_abstention_routes_through_fixture_to_refusal(self):
        decision = mod.route_chat_turn(
            output("m06-cal-a"), {"m06-cal-a": fixture_b("m06-cal-a")}
        )
        self.assertEqual(decision.decision, mod.REFUSAL)
        self.assertTrue(decision.refusal)
        self.assertEqual(decision.calibration_id, "m06-cal-a")
        self.assertTrue(decision.calibration_applied)
        self.assertIsNotNone(decision.calibration_error)
        self.assertEqual(decision.reasons, ())
        self.assertEqual(decision.route, mod.ROUTE_REFUSAL)
        self.assertEqual(decision.verifier_id, "m02-verifier-01")
        self.assertEqual(decision.requested_calibration_id, "m06-cal-a")

    def test_refusal_decision_records_calibrated_error(self):
        decision = mod.route_chat_turn(output("m06-cal-a"), mod.REGRESSION_FIXTURES)
        self.assertAlmostEqual(decision.calibration_error, 0.04, places=12)

    def test_second_fixture_is_selected_by_calibration_id(self):
        decision = mod.route_chat_turn(output("m06-cal-b"), mod.REGRESSION_FIXTURES)
        self.assertEqual(decision.decision, mod.REFUSAL)
        self.assertEqual(decision.calibration_id, "m06-cal-b")
        self.assertAlmostEqual(decision.calibration_error, 0.06, places=12)

    def test_refusal_never_emits_a_confident_answer(self):
        decision = mod.route_chat_turn(output("m06-cal-a"), mod.REGRESSION_FIXTURES)
        self.assertIsNone(decision.answer)
        self.assertIsNone(decision.confidence)

    def test_decision_carries_journey_schema(self):
        decision = mod.route_chat_turn(output("m06-cal-a"), mod.REGRESSION_FIXTURES)
        self.assertEqual(decision.schema, mod.DECISION_SCHEMA)
        self.assertEqual(decision.decision, mod.REFUSAL)
        self.assertIn(decision.decision, mod.DECISIONS)

    def test_fixture_may_be_a_plain_mapping_of_mappings(self):
        fixtures = {
            "m06-cal-a": {
                "calibration_id": "m06-cal-a",
                "bins": [{"confidence": 0.5, "count": 4, "outcome_rate": 0.4}],
            }
        }
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REFUSAL)
        self.assertAlmostEqual(decision.calibration_error, 0.1, places=12)

    def test_journey_is_deterministic(self):
        fixtures = dict(mod.REGRESSION_FIXTURES)
        payload = output("m06-cal-a")
        first = mod.route_chat_turn(copy.deepcopy(payload), fixtures)
        second = mod.route_chat_turn(copy.deepcopy(payload), fixtures)
        self.assertEqual(first, second)

    def test_journey_does_not_mutate_inputs(self):
        fixtures = {"m06-cal-a": fixture_b("m06-cal-a")}
        fixtures_before = copy.deepcopy(fixtures)
        payload = output("m06-cal-a")
        payload_before = copy.deepcopy(payload)
        mod.route_chat_turn(payload, fixtures)
        self.assertEqual(fixtures, fixtures_before)
        self.assertEqual(payload, payload_before)

    def test_non_abstention_returns_answer_without_calibration(self):
        payload = valid_output(abstain=False, confidence=0.93, answer="42")
        decision = mod.route_chat_turn(payload, {})
        self.assertEqual(decision.decision, mod.NO_REFUSAL)
        self.assertEqual(decision.answer, "42")
        self.assertEqual(decision.confidence, 0.93)
        self.assertFalse(decision.calibration_applied)
        self.assertIsNone(decision.calibration_id)
        self.assertEqual(decision.route, mod.ROUTE_NO_ABSTENTION)
        self.assertEqual(decision.reasons, (mod.REASON_NO_ABSTENTION,))

    def test_non_abstention_skips_fixture_lookup_entirely(self):
        payload = valid_output(abstain=False, confidence=1.0, answer="ok")
        decision = mod.route_chat_turn(payload, [])  # fixtures not even a map
        self.assertEqual(decision.decision, mod.NO_REFUSAL)
        self.assertEqual(decision.answer, "ok")

    def test_parse_returns_validated_verifier_output(self):
        parsed = mod.parse_verifier_output(output("m06-cal-a"))
        self.assertEqual(parsed.schema, mod.VERIFIER_SCHEMA)
        self.assertTrue(parsed.abstain)
        self.assertEqual(parsed.calibration_id, "m06-cal-a")
        self.assertIsNone(parsed.answer)
        with self.assertRaises(mod.VerifierOutputError) as ctx:
            mod.parse_verifier_output({"schema": "nope"})
        self.assertEqual(ctx.exception.reason, mod.REASON_MISSING_FIELD)

    def test_confidence_boundaries_are_accepted(self):
        for boundary in (0, 1, 0.0, 1.0):
            decision = mod.route_chat_turn(
                output(confidence=boundary), mod.REGRESSION_FIXTURES
            )
            self.assertEqual(decision.decision, mod.REFUSAL, boundary)


# ---------------------------------------------------------------------------
# Nominal acceptance: regression check against the current candidate
# ---------------------------------------------------------------------------


class TestRegressionAgainstCurrentCandidate(unittest.TestCase):
    def test_canonical_suite_matches_frozen_baseline(self):
        computed = mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS, mod.REGRESSION_FIXTURES
        )
        self.assertEqual(computed, mod.CURRENT_CANDIDATE_BASELINE)
        self.assertAlmostEqual(computed.refusal_rate, 0.5, places=12)
        self.assertAlmostEqual(computed.calibration_error, 0.05, places=12)
        self.assertEqual(computed.total, 4)
        self.assertEqual(computed.refusals, 2)
        self.assertEqual(computed.abstained, 1)
        self.assertEqual(computed.rejected, 1)

    def test_unchanged_candidate_passes_regression(self):
        computed = mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS, mod.REGRESSION_FIXTURES
        )
        report = mod.check_regression(computed)
        self.assertFalse(report.drift)
        self.assertEqual(report.refusal_rate_delta, 0.0)
        self.assertEqual(report.calibration_error_delta, 0.0)
        self.assertEqual(report.tolerance, mod.DRIFT_TOLERANCE)

    def test_refusal_rate_drift_fails_regression(self):
        drifted = metrics(refusal_rate=0.75, refusals=3)
        with self.assertRaises(mod.RegressionDrift) as ctx:
            mod.check_regression(drifted)
        self.assertEqual(ctx.exception.metric, "refusal_rate")
        self.assertEqual(ctx.exception.observed, 0.75)
        self.assertEqual(ctx.exception.expected, 0.5)
        self.assertAlmostEqual(ctx.exception.delta, 0.25, places=12)

    def test_calibration_error_drift_fails_regression(self):
        drifted = metrics(calibration_error=0.09)
        with self.assertRaises(mod.RegressionDrift) as ctx:
            mod.check_regression(drifted)
        self.assertEqual(ctx.exception.metric, "calibration_error")
        self.assertAlmostEqual(ctx.exception.delta, 0.04, places=12)

    def test_calibration_error_drift_from_rebuilt_suite(self):
        drifted_fixtures = dict(mod.REGRESSION_FIXTURES)
        drifted_fixtures["m06-cal-b"] = mod.CalibrationFixture(
            calibration_id="m06-cal-b",
            bins=(mod.CalibrationBin(confidence=0.5, count=10, outcome_rate=0.30),),
        )
        computed = mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS, drifted_fixtures
        )
        self.assertAlmostEqual(computed.calibration_error, 0.12, places=12)
        with self.assertRaises(mod.RegressionDrift) as ctx:
            mod.check_regression(computed)
        self.assertEqual(ctx.exception.metric, "calibration_error")

    def test_refusal_rate_drift_from_smaller_suite(self):
        # Dropping the rejected turn changes 2/4 to 2/3: measurable drift.
        smaller = mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS[:3], mod.REGRESSION_FIXTURES
        )
        self.assertAlmostEqual(smaller.refusal_rate, 2 / 3, places=12)
        with self.assertRaises(mod.RegressionDrift) as ctx:
            mod.check_regression(smaller)
        self.assertEqual(ctx.exception.metric, "refusal_rate")

    def test_sub_tolerance_change_is_not_drift(self):
        report = mod.check_regression(metrics(refusal_rate=0.5 + 5e-13))
        self.assertFalse(report.drift)
        self.assertLess(report.refusal_rate_delta, mod.DRIFT_TOLERANCE)

    def test_missing_calibration_error_drifts_against_baseline(self):
        suite = metrics(calibration_error=None)
        self.assertIsNone(suite.calibration_error)
        with self.assertRaises(mod.RegressionDrift) as ctx:
            mod.check_regression(suite)
        self.assertEqual(ctx.exception.metric, "calibration_error")
        self.assertTrue(math.isinf(ctx.exception.delta))

    def test_explicit_baseline_and_tolerance_arguments(self):
        report = mod.check_regression(
            metrics(refusal_rate=0.9), baseline=metrics(refusal_rate=0.9),
            tolerance=1e-6,
        )
        self.assertFalse(report.drift)
        with self.assertRaises(mod.RegressionDrift) as ctx:
            mod.check_regression(
                metrics(refusal_rate=0.9),
                baseline=metrics(refusal_rate=0.9, calibration_error=0.0),
                tolerance=1e-6,
            )
        self.assertEqual(ctx.exception.metric, "calibration_error")
        self.assertEqual(ctx.exception.tolerance, 1e-6)

    def test_empty_suite_drifts_from_baseline(self):
        suite = mod.evaluate_suite((), {})
        self.assertEqual(suite.total, 0)
        self.assertEqual(suite.refusal_rate, 0.0)
        with self.assertRaises(mod.RegressionDrift):
            mod.check_regression(suite)

    def test_both_missing_calibration_errors_do_not_drift(self):
        baseline = metrics(calibration_error=None)
        report = mod.check_regression(metrics(calibration_error=None), baseline)
        self.assertFalse(report.drift)
        self.assertIsNone(report.calibration_error_delta)


# ---------------------------------------------------------------------------
# Negative acceptance: missing fixture -> abstain, never a confident answer
# ---------------------------------------------------------------------------


class TestMissingFixtureAbstains(unittest.TestCase):
    def test_missing_fixture_abstains_without_calibration_id(self):
        decision = mod.route_chat_turn(output("m06-cal-zzz"), mod.REGRESSION_FIXTURES)
        self.assertEqual(decision.decision, mod.ABSTAIN)
        self.assertFalse(decision.refusal)
        self.assertIsNone(decision.calibration_id)
        self.assertFalse(decision.calibration_applied)
        self.assertIsNone(decision.calibration_error)
        self.assertEqual(decision.requested_calibration_id, "m06-cal-zzz")
        self.assertEqual(decision.route, mod.ROUTE_MISSING_FIXTURE)

    def test_missing_fixture_never_emits_confident_answer(self):
        decision = mod.route_chat_turn(output("m06-cal-zzz"), mod.REGRESSION_FIXTURES)
        self.assertIsNone(decision.answer)
        self.assertIsNone(decision.confidence)
        self.assertNotEqual(decision.decision, mod.REFUSAL)
        self.assertIn(mod.REASON_MISSING_CALIBRATION_FIXTURE, decision.reasons)
        self.assertIn("m06-cal-zzz", decision.reasons)

    def test_empty_fixture_map_abstains(self):
        decision = mod.route_chat_turn(output("m06-cal-a"), {})
        self.assertEqual(decision.decision, mod.ABSTAIN)
        self.assertIsNone(decision.answer)
        self.assertIsNone(decision.confidence)

    def test_fixture_map_without_requested_id_abstains(self):
        decision = mod.route_chat_turn(output("m06-cal-a"), {"m06-cal-b": fixture_b()})
        self.assertEqual(decision.decision, mod.ABSTAIN)
        self.assertEqual(decision.requested_calibration_id, "m06-cal-a")

    def test_missing_fixture_decision_still_records_verifier_identity(self):
        decision = mod.route_chat_turn(output("m06-cal-zzz"), mod.REGRESSION_FIXTURES)
        self.assertEqual(decision.verifier_id, "m02-verifier-01")
        self.assertEqual(decision.schema, mod.DECISION_SCHEMA)

    def test_missing_fixture_with_zero_confidence_still_abstains(self):
        decision = mod.route_chat_turn(
            output("m06-cal-zzz", confidence=0.0), mod.REGRESSION_FIXTURES
        )
        self.assertEqual(decision.decision, mod.ABSTAIN)
        self.assertIsNone(decision.answer)


# ---------------------------------------------------------------------------
# Negative acceptance: malformed M02 verifier output rejected before M06
# ---------------------------------------------------------------------------


class TestMalformedVerifierRejectedFirst(unittest.TestCase):
    def assert_rejected(self, payload, fixtures=None, reason=None):
        decision = mod.route_chat_turn(
            payload, mod.REGRESSION_FIXTURES if fixtures is None else fixtures
        )
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertTrue(decision.rejected)
        self.assertFalse(decision.calibration_applied)
        self.assertIsNone(decision.calibration_id)
        self.assertIsNone(decision.calibration_error)
        self.assertIsNone(decision.answer)
        self.assertIsNone(decision.confidence)
        self.assertFalse(decision.refusal)
        self.assertEqual(decision.route, mod.ROUTE_REJECT)
        if reason is not None:
            self.assertEqual(decision.reasons[0], reason)
        return decision

    def test_confidence_above_one_rejected_before_calibration(self):
        # A perfectly valid fixture exists for this id; it must not be applied.
        self.assert_rejected(
            output(confidence=1.5),
            reason=mod.REASON_CONFIDENCE_OUT_OF_RANGE,
        )

    def test_confidence_below_zero_rejected(self):
        self.assert_rejected(output(confidence=-0.1), reason=mod.REASON_CONFIDENCE_OUT_OF_RANGE)

    def test_confidence_bool_rejected(self):
        self.assert_rejected(output(confidence=True), reason=mod.REASON_TYPE_MISMATCH)

    def test_non_finite_confidence_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            self.assert_rejected(
                output(confidence=value), reason=mod.REASON_NON_FINITE_CONFIDENCE
            )

    def test_abstain_int_rejected(self):
        self.assert_rejected(output(abstain=1), reason=mod.REASON_TYPE_MISMATCH)
        self.assert_rejected(output(abstain=0), reason=mod.REASON_TYPE_MISMATCH)

    def test_wrong_schema_rejected(self):
        self.assert_rejected(
            output(schema="JARVIS-M02-ABSTENTION-VERIFIER/2"),
            reason=mod.REASON_SCHEMA_MISMATCH,
        )

    def test_missing_field_rejected(self):
        payload = output()
        del payload["calibration_id"]
        self.assert_rejected(payload, reason=mod.REASON_MISSING_FIELD)

    def test_unknown_field_rejected(self):
        self.assert_rejected(
            output(extra="surprise"), reason=mod.REASON_UNKNOWN_FIELD
        )

    def test_non_mapping_payload_rejected(self):
        for payload in (None, "verifier", 42, ["schema"], ("t",)):
            self.assert_rejected(payload, reason=mod.REASON_NOT_A_MAPPING)

    def test_non_string_mapping_key_rejected(self):
        payload = output()
        payload[1] = "x"
        self.assert_rejected(payload, reason=mod.REASON_UNKNOWN_FIELD)

    def test_abstain_with_answer_rejected(self):
        self.assert_rejected(
            output(answer="confident"), reason=mod.REASON_ABSTAIN_WITH_ANSWER
        )

    def test_non_abstention_without_answer_rejected(self):
        self.assert_rejected(
            valid_output(abstain=False, confidence=0.9),
            reason=mod.REASON_MISSING_ANSWER,
        )

    def test_invalid_calibration_id_rejected(self):
        self.assert_rejected(
            output(calibration_id="bad id!"), reason=mod.REASON_INVALID_IDENTIFIER
        )

    def test_numeric_calibration_id_rejected(self):
        self.assert_rejected(output(calibration_id=123), reason=mod.REASON_TYPE_MISMATCH)

    def test_empty_verifier_id_rejected(self):
        self.assert_rejected(output(verifier_id=""), reason=mod.REASON_EMPTY_VALUE)

    def test_oversized_reason_rejected(self):
        self.assert_rejected(
            output(reason="x" * 201), reason=mod.REASON_VALUE_TOO_LONG
        )

    def test_verification_runs_before_fixture_consultation(self):
        # The fixture map would explode if consulted; the verifier defect must
        # still win, proving calibration is applied only after validation.
        poisoned = {"m06-cal-a": {"bins": "not-a-list"}}
        decision = self.assert_rejected(
            output(confidence=1.5), fixtures=poisoned,
            reason=mod.REASON_CONFIDENCE_OUT_OF_RANGE,
        )
        self.assertNotEqual(decision.reasons[0], mod.REASON_MALFORMED_CALIBRATION_FIXTURE)

    def test_parse_raises_typed_error_with_reason(self):
        with self.assertRaises(mod.VerifierOutputError) as ctx:
            mod.parse_verifier_output(output(confidence=2.0))
        self.assertEqual(ctx.exception.reason, mod.REASON_CONFIDENCE_OUT_OF_RANGE)
        self.assertTrue(ctx.exception.detail)


# ---------------------------------------------------------------------------
# Boundary: malformed M06 fixtures also fail closed
# ---------------------------------------------------------------------------


class TestMalformedFixtureRejected(unittest.TestCase):
    def test_invalid_fixture_fails_closed_to_reject(self):
        fixtures = {"m06-cal-a": {"calibration_id": "m06-cal-a", "bins": []}}
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertFalse(decision.calibration_applied)
        self.assertIsNone(decision.calibration_id)
        self.assertIsNone(decision.answer)
        self.assertIsNone(decision.confidence)
        self.assertEqual(decision.reasons[0], mod.REASON_MALFORMED_CALIBRATION_FIXTURE)
        self.assertEqual(decision.route, mod.ROUTE_MALFORMED_FIXTURE)

    def test_fixture_key_mismatch_rejected(self):
        fixtures = {"m06-cal-a": fixture_b("m06-cal-b")}
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_FIXTURE_KEY_MISMATCH)

    def test_negative_bin_count_rejected(self):
        fixtures = {
            "m06-cal-a": {
                "calibration_id": "m06-cal-a",
                "bins": [{"confidence": 0.5, "count": -1, "outcome_rate": 0.5}],
            }
        }
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_MALFORMED_CALIBRATION_FIXTURE)

    def test_bool_bin_count_rejected(self):
        fixtures = {
            "m06-cal-a": {
                "calibration_id": "m06-cal-a",
                "bins": [{"confidence": 0.5, "count": True, "outcome_rate": 0.5}],
            }
        }
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_TYPE_MISMATCH)

    def test_out_of_range_outcome_rate_rejected(self):
        fixtures = {
            "m06-cal-a": {
                "calibration_id": "m06-cal-a",
                "bins": [{"confidence": 0.5, "count": 3, "outcome_rate": 1.5}],
            }
        }
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_MALFORMED_CALIBRATION_FIXTURE)

    def test_bin_missing_field_rejected(self):
        fixtures = {
            "m06-cal-a": {
                "calibration_id": "m06-cal-a",
                "bins": [{"confidence": 0.5, "count": 3}],
            }
        }
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_MISSING_FIELD)

    def test_bin_unknown_field_rejected(self):
        fixtures = {
            "m06-cal-a": {
                "calibration_id": "m06-cal-a",
                "bins": [
                    {
                        "confidence": 0.5,
                        "count": 3,
                        "outcome_rate": 0.4,
                        "bias": 1,
                    }
                ],
            }
        }
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_UNKNOWN_FIELD)

    def test_bins_not_a_sequence_rejected(self):
        fixtures = {"m06-cal-a": {"calibration_id": "m06-cal-a", "bins": "abc"}}
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_TYPE_MISMATCH)

    def test_too_many_bins_rejected(self):
        bins = [
            {"confidence": 0.1, "count": 1, "outcome_rate": 0.1}
            for _ in range(mod.MAX_BINS + 1)
        ]
        fixtures = {"m06-cal-a": {"calibration_id": "m06-cal-a", "bins": bins}}
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_MALFORMED_CALIBRATION_FIXTURE)

    def test_non_mapping_fixture_value_rejected(self):
        fixtures = {"m06-cal-a": "not-a-fixture"}
        decision = mod.route_chat_turn(output("m06-cal-a"), fixtures)
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_TYPE_MISMATCH)

    def test_fixture_map_not_a_mapping_rejected(self):
        decision = mod.route_chat_turn(output("m06-cal-a"), ["m06-cal-a"])
        self.assertEqual(decision.decision, mod.REJECT)
        self.assertEqual(decision.reasons[0], mod.REASON_FIXTURES_INVALID)

    def test_fixture_constructor_error_is_typed(self):
        with self.assertRaises(mod.FixtureError) as ctx:
            mod.coerce_fixture("m06-cal-a", {"calibration_id": "m06-cal-a", "bins": []})
        self.assertEqual(ctx.exception.reason, mod.REASON_MALFORMED_CALIBRATION_FIXTURE)

    def test_calibrated_error_is_count_weighted(self):
        fixture = mod.coerce_fixture(
            "m06-cal-a",
            {
                "calibration_id": "m06-cal-a",
                "bins": [
                    {"confidence": 0.9, "count": 3, "outcome_rate": 1.0},
                    {"confidence": 0.1, "count": 1, "outcome_rate": 0.1},
                ],
            },
        )
        # (3/4) * 0.1 + (1/4) * 0.0 = 0.075
        self.assertAlmostEqual(mod.calibration_error(fixture), 0.075, places=12)


# ---------------------------------------------------------------------------
# Suite-level behaviour
# ---------------------------------------------------------------------------


class TestSuiteEvaluation(unittest.TestCase):
    def test_suite_counts_each_decision_kind(self):
        suite = mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS, mod.REGRESSION_FIXTURES
        )
        self.assertEqual(suite.total, 4)
        self.assertEqual(suite.refusals, 2)
        self.assertEqual(suite.abstained, 1)
        self.assertEqual(suite.rejected, 1)
        self.assertEqual(suite.answered, 0)

    def test_suite_evaluation_is_deterministic(self):
        first = mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS, mod.REGRESSION_FIXTURES
        )
        second = mod.evaluate_suite(
            list(reversed(mod.REGRESSION_VERIFIER_OUTPUTS)), mod.REGRESSION_FIXTURES
        )
        self.assertEqual(first.refusal_rate, second.refusal_rate)
        self.assertEqual(first.calibration_error, second.calibration_error)

    def test_mean_calibration_error_uses_only_applied_fixtures(self):
        suite = mod.evaluate_suite(
            (output("m06-cal-a"), output("m06-cal-b"), output("m06-cal-missing")),
            mod.REGRESSION_FIXTURES,
        )
        self.assertAlmostEqual(suite.calibration_error, 0.05, places=12)
        self.assertEqual(suite.refusals, 2)
        self.assertEqual(suite.abstained, 1)

    def test_regression_report_is_hashable_frozen_value(self):
        report = mod.check_regression(mod.evaluate_suite(
            mod.REGRESSION_VERIFIER_OUTPUTS, mod.REGRESSION_FIXTURES
        ))
        self.assertEqual(report, mod.check_regression(
            mod.evaluate_suite(
                mod.REGRESSION_VERIFIER_OUTPUTS, mod.REGRESSION_FIXTURES
            )
        ))


if __name__ == "__main__":
    unittest.main()
