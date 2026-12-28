import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m02_m06_refusal_calibration_handoff_journey as journey

NOW = 1000000.0


class NominalJourneyTests(unittest.TestCase):
    def test_calibrated_handoff_ok(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW)
        report = journey.m06_handoff(receipt, now=NOW)
        self.assertEqual(report["verdict"], journey.VERDICT_HANDOFF_OK)
        self.assertEqual(report["reasons"], [])
        self.assertTrue(journey.is_handoff_ok(report))
        self.assertEqual(report["source_refs"], ["PRODUCT:F02", "PRODUCT:F06"])
        self.assertEqual(report["schema"], journey.SCHEMA)

    def test_receipt_has_hash(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW)
        self.assertIn("receipt_sha256", receipt)
        self.assertEqual(len(receipt["receipt_sha256"]), 64)

    def test_determinism(self):
        r1 = journey.m06_handoff(journey.calibrate_refusal(threshold=0.5, now=NOW), now=NOW)
        r2 = journey.m06_handoff(journey.calibrate_refusal(threshold=0.5, now=NOW), now=NOW)
        self.assertEqual(r1["verdict_sha256"], r2["verdict_sha256"])

    def test_drift_count_zero_nominal(self):
        reports = [journey.m06_handoff(journey.calibrate_refusal(threshold=0.5, now=NOW), now=NOW) for _ in range(5)]
        self.assertEqual(journey.drift_count(reports), 0)

    def test_export_json(self):
        import json
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW)
        report = journey.m06_handoff(receipt, now=NOW)
        parsed = json.loads(journey.export_json(report))
        self.assertEqual(parsed["verdict"], journey.VERDICT_HANDOFF_OK)


class BoundaryTests(unittest.TestCase):
    def test_age_exactly_at_max_is_ok(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW - 300.0)
        report = journey.m06_handoff(receipt, now=NOW, max_age_s=300.0)
        self.assertEqual(report["verdict"], journey.VERDICT_HANDOFF_OK)

    def test_age_beyond_max_stale(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW - 300.001)
        report = journey.m06_handoff(receipt, now=NOW, max_age_s=300.0)
        self.assertIn(journey.REASON_STALE_PROVENANCE, report["reasons"])


class NegativeTests(unittest.TestCase):
    def test_missing_receipt_rejected(self):
        report = journey.m06_handoff(None, now=NOW)
        self.assertEqual(report["verdict"], journey.VERDICT_REJECTED)
        self.assertIn(journey.REASON_MISSING_CALIBRATION, report["reasons"])

    def test_tampered_receipt_rejected(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW)
        receipt["threshold"] = 0.99
        report = journey.m06_handoff(receipt, now=NOW)
        self.assertIn(journey.REASON_INVALID_RECEIPT, report["reasons"])

    def test_stale_provenance_rejected(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW)
        old_prov = {"observed_at": NOW - 10000.0}
        report = journey.m06_handoff(receipt, provenance=old_prov, now=NOW)
        self.assertIn(journey.REASON_STALE_PROVENANCE, report["reasons"])
        self.assertEqual(report["verdict"], journey.VERDICT_REJECTED)

    def test_drift_detected(self):
        receipt = journey.calibrate_refusal(threshold=0.8, now=NOW)
        report = journey.m06_handoff(receipt, now=NOW, baseline_threshold=0.5)
        self.assertIn(journey.REASON_DRIFT_DETECTED, report["reasons"])
        self.assertGreater(journey.drift_count([report]), 0)

    def test_future_timestamp_rejected(self):
        receipt = journey.calibrate_refusal(threshold=0.5, now=NOW + 100.0)
        report = journey.m06_handoff(receipt, now=NOW)
        self.assertIn(journey.REASON_FUTURE_TIMESTAMP, report["reasons"])


if __name__ == "__main__":
    unittest.main()
