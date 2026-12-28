import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m06_refusal_calibration_handoff import (
    HandoffResult,
    route_m02_refusal_to_m06,
)


def make_event(**overrides):
    event = {
        "repo": "JARVIS",
        "source": "M02",
        "target": "M06",
        "journey_id": "journey-1",
        "refusal_id": "refusal-1",
        "reason": "policy_limit",
        "calibration": {
            "repo": "JARVIS",
            "refusal_id": "refusal-1",
            "calibration_id": "cal-1",
            "score": 0.75,
            "calibrated_at": 1000.0,
        },
    }
    event.update(overrides)
    return event


class HandoffTests(unittest.TestCase):
    def test_nominal_preserves_refusal_and_calibration_and_records_journey(self):
        seen = []

        def ack(payload):
            seen.append(payload)
            return {"ack": "m06-ok"}

        result = route_m02_refusal_to_m06(make_event(), ack, now=1000.0)
        self.assertTrue(result.ok)
        self.assertIsNone(result.negative)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["reason"], "policy_limit")
        self.assertEqual(seen[0]["calibration_score"], 0.75)
        receipt = result.receipt
        self.assertEqual(receipt["reason"], "policy_limit")
        self.assertEqual(receipt["calibration_score"], 0.75)
        self.assertEqual(receipt["m06_ack"], {"ack": "m06-ok"})
        self.assertTrue(receipt["connected_user_journey"])
        self.assertEqual(receipt["connected_journey_receipts"], 1)

    def test_regression_legacy_drops_calibration_but_patched_path_preserves_it(self):
        event = make_event()

        def current_candidate(evt):
            return {"reason": evt["reason"], "calibration": None}

        legacy = current_candidate(event)
        self.assertIsNone(legacy["calibration"])
        patched = route_m02_refusal_to_m06(event, lambda p: "ack", now=1000.0)
        self.assertTrue(patched.ok)
        self.assertEqual(patched.receipt["reason"], event["reason"])
        self.assertEqual(patched.receipt["calibration_score"], 0.75)
        self.assertEqual(patched.receipt["m06_ack"], "ack")

    def test_boundary_scores_and_exact_max_age_are_accepted(self):
        for score in (0.0, 1.0):
            event = make_event()
            event["calibration"]["score"] = score
            result = route_m02_refusal_to_m06(event, lambda p: "ack", now=1300.0)
            self.assertTrue(result.ok)
            self.assertEqual(result.receipt["calibration_score"], score)

    def test_missing_calibration_is_refused_before_ack(self):
        calls = []
        event = make_event(calibration=None)
        result = route_m02_refusal_to_m06(event, lambda p: calls.append(p), now=1000.0)
        self.assertFalse(result.ok)
        self.assertIsNone(result.receipt)
        self.assertEqual(result.negative["code"], "missing_calibration")
        self.assertEqual(calls, [])

    def test_stale_calibration_is_refused_before_ack(self):
        calls = []
        result = route_m02_refusal_to_m06(
            make_event(), lambda p: calls.append(p), now=1300.1
        )
        self.assertFalse(result.ok)
        self.assertIsNone(result.receipt)
        self.assertEqual(result.negative["code"], "stale_calibration")
        self.assertEqual(calls, [])

    def test_cross_repo_is_rejected_with_explicit_negative_evidence(self):
        event = make_event(repo="OTHER")
        event["calibration"]["repo"] = "OTHER"
        result = route_m02_refusal_to_m06(event, lambda p: "ack", now=1000.0)
        self.assertIsInstance(result, HandoffResult)
        self.assertFalse(result.ok)
        self.assertIsNone(result.receipt)
        self.assertEqual(result.negative["code"], "cross_repo")

    def test_mismatched_refusal_and_calibration_identifiers_are_rejected(self):
        event = make_event()
        event["calibration"]["refusal_id"] = "refusal-2"
        calls = []
        result = route_m02_refusal_to_m06(event, lambda p: calls.append(p), now=1000.0)
        self.assertFalse(result.ok)
        self.assertIsNone(result.receipt)
        self.assertEqual(result.negative["code"], "refusal_calibration_mismatch")
        self.assertEqual(calls, [])

    def test_invalid_scores_are_rejected(self):
        for bad in (-0.01, 1.01, True, "high"):
            event = make_event()
            event["calibration"]["score"] = bad
            result = route_m02_refusal_to_m06(event, lambda p: "ack", now=1000.0)
            self.assertFalse(result.ok)
            self.assertIsNone(result.receipt)
            self.assertEqual(result.negative["code"], "invalid_calibration_score")

    def test_ack_failure_emits_no_success_receipt(self):
        def fail(payload):
            raise RuntimeError("m06 down")

        result = route_m02_refusal_to_m06(make_event(), fail, now=1000.0)
        self.assertFalse(result.ok)
        self.assertIsNone(result.receipt)
        self.assertEqual(result.negative["code"], "acknowledgement_failed")


if __name__ == "__main__":
    unittest.main()
