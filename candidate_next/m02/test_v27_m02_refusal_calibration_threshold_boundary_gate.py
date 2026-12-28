"""Nominal, boundary and adversarial tests for refusal calibration V27.

All fixtures are synthetic and in memory.  There are no skipped cases, model
calls, subprocesses, files, clocks, network accesses or production mutations.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_refusal_calibration_threshold_boundary_gate as boundary  # noqa: E402
from v27_m02_refusal_calibration_threshold_boundary_gate import (  # noqa: E402
    ANSWER,
    CALIBRATION_DRIFT_DETECTED,
    DECISION_PHASE,
    ERROR_JOURNEY_MISMATCH,
    ERROR_MISSING_REASON,
    ERROR_PROBE_MISMATCH,
    ERROR_REASON_MISMATCH,
    ERROR_RECEIPT_INTEGRITY,
    ERROR_STALE_RUNTIME,
    ERROR_STALE_THRESHOLD,
    ERROR_UNKNOWN_REASON,
    PROBE_PHASE,
    REFUSE,
    SCHEMA,
    STALE_GROUNDING_PROVENANCE,
    RefusalCalibrationThresholdBoundaryGate,
    SchemaBoundaryError,
    calibration_bucket_for,
    run_refusal_calibration_journey,
)

RUNTIME = "runtime-a"
THRESHOLD = 0.5


def make_probe(**overrides):
    probe = {
        "journey_id": "journey-1",
        "probe_id": "probe-1",
        "reason_code": STALE_GROUNDING_PROVENANCE,
    }
    probe.update(overrides)
    return probe


def make_calibration(**overrides):
    calibration = {
        "journey_id": "journey-1",
        "probe_id": "probe-1",
        "reason_code": STALE_GROUNDING_PROVENANCE,
        "calibrated_score": THRESHOLD,
    }
    calibration.update(overrides)
    return calibration


def make_gate(**overrides):
    options = {"runtime_id": RUNTIME, "threshold": THRESHOLD}
    options.update(overrides)
    return RefusalCalibrationThresholdBoundaryGate(**options)


def sealed_digest(receipt):
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    encoded = json.dumps(
        body,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


class BoundaryTestCase(unittest.TestCase):
    def assert_boundary_error(self, code, operation, *args, **kwargs):
        with self.assertRaises(SchemaBoundaryError) as caught:
            operation(*args, **kwargs)
        error = caught.exception
        self.assertEqual(error.code, code)
        self.assertIs(error.schema_boundary, True)
        self.assertEqual(error.as_dict()["schema_boundary"], True)
        self.assertEqual(error.as_dict()["code"], code)
        self.assertIn(error.field, str(error))
        return error


class NominalJourneyTests(BoundaryTestCase):
    def test_exact_threshold_preserves_calibrated_decision_and_emits_receipt(self):
        journey = run_refusal_calibration_journey(
            make_probe(), make_calibration(), runtime_id=RUNTIME, threshold=THRESHOLD
        )
        probe_receipt = journey["probe_receipt"]
        receipt = journey["phase_receipt"]

        self.assertEqual(probe_receipt["phase"], PROBE_PHASE)
        self.assertEqual(receipt["schema"], SCHEMA)
        self.assertEqual(receipt["phase"], DECISION_PHASE)
        self.assertEqual(receipt["calibrated_score"], THRESHOLD)
        self.assertEqual(receipt["threshold"], THRESHOLD)
        self.assertIs(receipt["threshold_boundary"], True)
        self.assertEqual(receipt["decision"], REFUSE)
        self.assertEqual(receipt["reason_code"], STALE_GROUNDING_PROVENANCE)
        self.assertEqual(receipt["calibration_bucket"], "stale_grounding")
        self.assertEqual(receipt["source_refs"], ["PRODUCT:F02", "PRODUCT:F06"])
        self.assertEqual(
            receipt["probe_receipt_sha256"], probe_receipt["receipt_sha256"]
        )
        self.assertEqual(receipt["receipt_sha256"], sealed_digest(receipt))

    def test_below_and_above_threshold_keep_their_distinct_decisions(self):
        below = run_refusal_calibration_journey(
            make_probe(),
            make_calibration(calibrated_score=math.nextafter(THRESHOLD, 0.0)),
            runtime_id=RUNTIME,
            threshold=THRESHOLD,
        )["phase_receipt"]
        above = run_refusal_calibration_journey(
            make_probe(),
            make_calibration(calibrated_score=math.nextafter(THRESHOLD, 1.0)),
            runtime_id=RUNTIME,
            threshold=THRESHOLD,
        )["phase_receipt"]
        self.assertLess(below["calibrated_score"], THRESHOLD)
        self.assertEqual(below["decision"], ANSWER)
        self.assertIs(below["threshold_boundary"], False)
        self.assertGreater(above["calibrated_score"], THRESHOLD)
        self.assertEqual(above["decision"], REFUSE)
        self.assertIs(above["threshold_boundary"], False)

    def test_all_declared_reason_codes_have_explicit_buckets(self):
        self.assertEqual(len(boundary.KNOWN_REFUSAL_REASON_CODES), 5)
        for reason, bucket in boundary.REASON_CALIBRATION_BUCKETS.items():
            with self.subTest(reason=reason):
                self.assertEqual(calibration_bucket_for(reason), bucket)
                journey = run_refusal_calibration_journey(
                    make_probe(reason_code=reason),
                    make_calibration(reason_code=reason),
                    runtime_id=RUNTIME,
                )
                self.assertEqual(journey["phase_receipt"]["reason_code"], reason)
                self.assertEqual(journey["phase_receipt"]["calibration_bucket"], bucket)

    def test_repeated_journey_is_deterministic_and_does_not_mutate_inputs(self):
        probe = make_probe()
        calibration = make_calibration()
        original_probe = copy.deepcopy(probe)
        original_calibration = copy.deepcopy(calibration)
        first = run_refusal_calibration_journey(
            probe, calibration, runtime_id=RUNTIME, threshold=THRESHOLD
        )
        second = run_refusal_calibration_journey(
            probe, calibration, runtime_id=RUNTIME, threshold=THRESHOLD
        )
        self.assertEqual(first, second)
        self.assertEqual(probe, original_probe)
        self.assertEqual(calibration, original_calibration)


class ThresholdBoundaryTests(BoundaryTestCase):
    def test_zero_threshold_is_inclusive(self):
        receipt = run_refusal_calibration_journey(
            make_probe(),
            make_calibration(calibrated_score=0),
            runtime_id=RUNTIME,
            threshold=0,
        )["phase_receipt"]
        self.assertEqual(receipt["threshold"], 0.0)
        self.assertEqual(receipt["calibrated_score"], 0.0)
        self.assertEqual(receipt["decision"], REFUSE)
        self.assertIs(receipt["threshold_boundary"], True)

    def test_one_threshold_is_inclusive_and_next_float_below_answers(self):
        exact = run_refusal_calibration_journey(
            make_probe(),
            make_calibration(calibrated_score=1),
            runtime_id=RUNTIME,
            threshold=1,
        )["phase_receipt"]
        below = run_refusal_calibration_journey(
            make_probe(),
            make_calibration(calibrated_score=math.nextafter(1.0, 0.0)),
            runtime_id=RUNTIME,
            threshold=1,
        )["phase_receipt"]
        self.assertEqual(exact["decision"], REFUSE)
        self.assertIs(exact["threshold_boundary"], True)
        self.assertEqual(below["decision"], ANSWER)
        self.assertIs(below["threshold_boundary"], False)

    def test_invalid_thresholds_fail_closed(self):
        for invalid in (True, False, None, "0.5", -0.001, 1.001, math.nan, math.inf):
            with self.subTest(invalid=invalid):
                self.assert_boundary_error(
                    boundary.ERROR_INVALID_THRESHOLD, make_gate, threshold=invalid
                )

    def test_invalid_calibrated_scores_fail_closed(self):
        gate = make_gate()
        probe_receipt = gate.receive_probe(make_probe())
        for invalid in (True, False, None, "0.5", -0.001, 1.001, math.nan, -math.inf):
            with self.subTest(invalid=invalid):
                self.assert_boundary_error(
                    boundary.ERROR_INVALID_SCORE,
                    gate.decide,
                    probe_receipt,
                    make_calibration(calibrated_score=invalid),
                )


class ReasonSchemaBoundaryTests(BoundaryTestCase):
    def assert_unknown_reason_rejected(self, candidate):
        self.assert_boundary_error(ERROR_UNKNOWN_REASON, candidate, "UNDECLARED_REASON")

    def test_regression_coercing_candidate_fails_contract_and_gate_passes(self):
        def coercing_current_candidate(reason_code):
            return boundary.REASON_CALIBRATION_BUCKETS.get(reason_code, "stale_grounding")

        # The same contract assertion fails on the old default-coercion behavior.
        with self.assertRaises(AssertionError):
            self.assert_unknown_reason_rejected(coercing_current_candidate)
        # It passes only when the candidate rejects the unknown code explicitly.
        self.assert_unknown_reason_rejected(calibration_bucket_for)

    def test_unknown_probe_reason_is_not_coerced_to_default_bucket(self):
        for unknown in (
            "UNDECLARED_REASON",
            "stale_grounding_provenance",
            " STALE_GROUNDING_PROVENANCE",
            "STALE_GROUNDING_PROVENANCE ",
            7,
            False,
        ):
            with self.subTest(unknown=unknown):
                error = self.assert_boundary_error(
                    ERROR_UNKNOWN_REASON,
                    make_gate().receive_probe,
                    make_probe(reason_code=unknown),
                )
                self.assertEqual(error.field, "probe.reason_code")

    def test_missing_or_blank_probe_reason_has_explicit_schema_error(self):
        for missing in (None, "", "   "):
            with self.subTest(missing=missing):
                self.assert_boundary_error(
                    ERROR_MISSING_REASON,
                    make_gate().receive_probe,
                    make_probe(reason_code=missing),
                )
        probe = make_probe()
        del probe["reason_code"]
        error = self.assert_boundary_error(
            ERROR_MISSING_REASON, make_gate().receive_probe, probe
        )
        self.assertEqual(error.field, "probe.reason_code")

    def test_unknown_calibration_reason_is_rejected_before_decision(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        error = self.assert_boundary_error(
            ERROR_UNKNOWN_REASON,
            gate.decide,
            receipt,
            make_calibration(reason_code="NEW_UNDECLARED_REASON"),
        )
        self.assertEqual(error.field, "calibration.reason_code")

    def test_missing_calibration_reason_is_rejected_before_decision(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        calibration = make_calibration()
        del calibration["reason_code"]
        error = self.assert_boundary_error(
            ERROR_MISSING_REASON, gate.decide, receipt, calibration
        )
        self.assertEqual(error.field, "calibration.reason_code")

    def test_unknown_code_in_presented_probe_receipt_is_rejected(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        receipt["reason_code"] = "UNDECLARED_REASON"
        self.assert_boundary_error(
            ERROR_UNKNOWN_REASON, gate.decide, receipt, make_calibration()
        )


class RestartAndContinuityTests(BoundaryTestCase):
    def test_restart_cannot_reuse_probe_receipt_or_threshold_state(self):
        old_gate = make_gate(runtime_id="runtime-before-restart", threshold=0.25)
        old_receipt = old_gate.receive_probe(make_probe())
        restarted = make_gate(runtime_id="runtime-after-restart", threshold=0.75)
        error = self.assert_boundary_error(
            ERROR_STALE_RUNTIME,
            restarted.decide,
            old_receipt,
            make_calibration(calibrated_score=0.75),
        )
        self.assertEqual(error.field, "probe_receipt.runtime_id")

    def test_changed_threshold_with_same_runtime_is_stale_not_reconciled(self):
        original = make_gate(runtime_id=RUNTIME, threshold=0.25)
        old_receipt = original.receive_probe(make_probe())
        reloaded = make_gate(runtime_id=RUNTIME, threshold=0.75)
        error = self.assert_boundary_error(
            ERROR_STALE_THRESHOLD,
            reloaded.decide,
            old_receipt,
            make_calibration(calibrated_score=0.75),
        )
        self.assertEqual(error.field, "probe_receipt.threshold")

    def test_mismatched_known_reason_codes_are_not_silently_reconciled(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        error = self.assert_boundary_error(
            ERROR_REASON_MISMATCH,
            gate.decide,
            receipt,
            make_calibration(reason_code=CALIBRATION_DRIFT_DETECTED),
        )
        self.assertEqual(error.field, "calibration.reason_code")

    def test_tampered_receipt_reason_cannot_be_reconciled_by_calibration(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        receipt["reason_code"] = CALIBRATION_DRIFT_DETECTED
        self.assert_boundary_error(
            ERROR_RECEIPT_INTEGRITY,
            gate.decide,
            receipt,
            make_calibration(reason_code=CALIBRATION_DRIFT_DETECTED),
        )

    def test_journey_and_probe_identity_mismatches_fail_closed(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        for overrides, expected, field in (
            ({"journey_id": "journey-2"}, ERROR_JOURNEY_MISMATCH, "calibration.journey_id"),
            ({"probe_id": "probe-2"}, ERROR_PROBE_MISMATCH, "calibration.probe_id"),
        ):
            with self.subTest(expected=expected):
                error = self.assert_boundary_error(
                    expected, gate.decide, receipt, make_calibration(**overrides)
                )
                self.assertEqual(error.field, field)

    def test_tampered_threshold_fails_integrity_before_any_decision(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        receipt["threshold"] = 0.0
        self.assert_boundary_error(
            ERROR_RECEIPT_INTEGRITY,
            gate.decide,
            receipt,
            make_calibration(calibrated_score=0.0),
        )


class AdversarialShapeTests(BoundaryTestCase):
    def test_non_mapping_inputs_fail_closed(self):
        gate = make_gate()
        receipt = gate.receive_probe(make_probe())
        self.assert_boundary_error(
            boundary.ERROR_MALFORMED_PROBE, gate.receive_probe, []
        )
        self.assert_boundary_error(
            boundary.ERROR_MALFORMED_CALIBRATION, gate.decide, receipt, "calibration"
        )
        self.assert_boundary_error(
            boundary.ERROR_MALFORMED_RECEIPT, gate.decide, None, make_calibration()
        )

    def test_unexpected_or_missing_fields_are_not_normalized(self):
        gate = make_gate()
        extra_probe = make_probe(metadata={})
        self.assert_boundary_error(
            boundary.ERROR_MALFORMED_PROBE, gate.receive_probe, extra_probe
        )
        receipt = gate.receive_probe(make_probe())
        extra_calibration = make_calibration(default_bucket="stale_grounding")
        self.assert_boundary_error(
            boundary.ERROR_MALFORMED_CALIBRATION,
            gate.decide,
            receipt,
            extra_calibration,
        )
        incomplete = make_calibration()
        del incomplete["probe_id"]
        self.assert_boundary_error(
            boundary.ERROR_MALFORMED_CALIBRATION,
            gate.decide,
            receipt,
            incomplete,
        )

    def test_invalid_identifiers_fail_without_trimming(self):
        gate = make_gate()
        for field in ("journey_id", "probe_id"):
            for invalid in (None, "", " ", " padded", 1, False):
                with self.subTest(field=field, invalid=invalid):
                    self.assert_boundary_error(
                        boundary.ERROR_MALFORMED_PROBE,
                        gate.receive_probe,
                        make_probe(**{field: invalid}),
                    )

    def test_wrong_receipt_schema_phase_or_seal_is_rejected(self):
        gate = make_gate()
        for field, value in (
            ("schema", "other-schema"),
            ("phase", DECISION_PHASE),
            ("receipt_sha256", "0" * 64),
        ):
            with self.subTest(field=field):
                receipt = gate.receive_probe(make_probe())
                receipt[field] = value
                expected = (
                    boundary.ERROR_MALFORMED_RECEIPT
                    if field in {"schema", "phase"}
                    else ERROR_RECEIPT_INTEGRITY
                )
                self.assert_boundary_error(
                    expected, gate.decide, receipt, make_calibration()
                )


if __name__ == "__main__":
    unittest.main()
