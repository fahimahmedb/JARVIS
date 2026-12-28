import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_candidate_evidence import (
    CandidateEvidenceError,
    StaleEvidenceError,
    UnsupportedInput,
    emit_candidate_evidence,
    exercise_candidate,
    qualify_candidate,
)


class M04CandidateEvidenceTests(unittest.TestCase):
    def test_nominal_path_emits_targeted_evidence_and_qualifies(self):
        calls = []

        def candidate_path():
            calls.append("executed")
            return 0.20

        result = exercise_candidate(
            "routine-caller", "journey-7", "F05", candidate_path,
            "candidate-a", "current-b", 0.25, 1000.0
        )
        self.assertEqual(calls, ["executed"])
        self.assertTrue(result["qualified"])
        self.assertTrue(result["targeted"])
        self.assertEqual(result["journey_id"], "journey-7")
        self.assertEqual(result["caller"], "routine-caller")
        self.assertAlmostEqual(result["regression"], -0.05)
        self.assertEqual(result["product"], "F05")

    def test_product_f06_is_supported(self):
        evidence = emit_candidate_evidence(
            "caller", "journey-9", "F06", "candidate-a", "current-b",
            0.50, 0.40, 100.0
        )
        result = qualify_candidate(evidence, "journey-9", 100.0)
        self.assertFalse(result["qualified"])
        self.assertAlmostEqual(result["regression"], 0.10)

    def test_missing_evidence_is_rejected(self):
        with self.assertRaises(CandidateEvidenceError):
            qualify_candidate(None, "journey-7", 100.0)

    def test_wrong_journey_is_rejected(self):
        evidence = emit_candidate_evidence(
            "caller", "journey-a", "F05", "candidate-a", "current-b",
            0.2, 0.2, 50.0
        )
        with self.assertRaises(CandidateEvidenceError):
            qualify_candidate(evidence, "journey-b", 50.0)

    def test_exact_max_age_boundary_is_accepted(self):
        evidence = emit_candidate_evidence(
            "caller", "journey-a", "F05", "candidate-a", "current-b",
            0.2, 0.2, 50.0, max_age=30.0
        )
        result = qualify_candidate(evidence, "journey-a", 80.0)
        self.assertTrue(result["qualified"])

    def test_stale_evidence_is_rejected(self):
        evidence = emit_candidate_evidence(
            "caller", "journey-a", "F05", "candidate-a", "current-b",
            0.2, 0.2, 50.0, max_age=30.0
        )
        with self.assertRaises(StaleEvidenceError):
            qualify_candidate(evidence, "journey-a", 80.0001)

    def test_future_evidence_timestamp_is_rejected(self):
        evidence = emit_candidate_evidence(
            "caller", "journey-a", "F05", "candidate-a", "current-b",
            0.2, 0.2, 50.0
        )
        with self.assertRaises(StaleEvidenceError):
            qualify_candidate(evidence, "journey-a", 49.0)

    def test_unsupported_product_fails_before_candidate_side_effect(self):
        calls = []

        def candidate_path():
            calls.append("should-not-run")
            return 0.2

        with self.assertRaises(UnsupportedInput):
            exercise_candidate(
                "caller", "journey-a", "M04", candidate_path,
                "candidate-a", "current-b", 0.2, 10.0
            )
        self.assertEqual(calls, [])

    def test_invalid_candidate_measurement_is_rejected(self):
        with self.assertRaises(UnsupportedInput):
            exercise_candidate(
                "caller", "journey-a", "F05", lambda: math.nan,
                "candidate-a", "current-b", 0.2, 10.0
            )

    def test_blank_caller_and_bool_metric_are_rejected_without_side_effects(self):
        calls = []
        with self.assertRaises(UnsupportedInput):
            exercise_candidate(
                " ", "journey-a", "F05", lambda: calls.append(1) or 0.2,
                "candidate-a", "current-b", 0.2, 10.0
            )
        with self.assertRaises(UnsupportedInput):
            exercise_candidate(
                "caller", "journey-a", "F05", lambda: calls.append(1) or 0.2,
                "candidate-a", "current-b", True, 10.0
            )
        self.assertEqual(calls, [])

    def test_non_callable_candidate_path_is_rejected(self):
        with self.assertRaises(UnsupportedInput):
            exercise_candidate(
                "caller", "journey-a", "F05", None,
                "candidate-a", "current-b", 0.2, 10.0
            )


if __name__ == "__main__":
    unittest.main()
