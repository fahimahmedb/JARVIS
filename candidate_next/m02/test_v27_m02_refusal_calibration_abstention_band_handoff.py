import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_refusal_calibration_abstention_band_handoff import (
    SCHEMA, consume_band_in_readback, emit_abstention_band,
    refuse_abstention, validate_band_for_readback,
)


class TestEmitBand(unittest.TestCase):
    def test_nominal(self):
        band = emit_abstention_band("alpha", 1, "abc", band_low=0.2, band_high=0.8)
        self.assertEqual(band["schema"], SCHEMA)
        self.assertTrue(band["qualified"])
        self.assertIsNone(band["refusal_reason"])
        self.assertEqual(len(band["handoff_digest"]), 64)

    def test_stable_digest(self):
        a = emit_abstention_band("x", 1, "b", band_low=0.1, band_high=0.9)
        b = emit_abstention_band("x", 1, "b", band_low=0.1, band_high=0.9)
        self.assertEqual(a["handoff_digest"], b["handoff_digest"])

    def test_boundary_zero(self):
        band = emit_abstention_band("f", 0, "z", band_low=0.0, band_high=0.0)
        self.assertEqual(band["band_low"], 0.0)

    def test_boundary_one(self):
        band = emit_abstention_band("f", 0, "z", band_low=1.0, band_high=1.0)
        self.assertEqual(band["band_high"], 1.0)

    def test_negative_low_out_of_range(self):
        with self.assertRaises(ValueError):
            emit_abstention_band("f", 0, "z", band_low=-0.1, band_high=0.5)

    def test_negative_high_out_of_range(self):
        with self.assertRaises(ValueError):
            emit_abstention_band("f", 0, "z", band_low=0.5, band_high=1.1)

    def test_negative_low_exceeds_high(self):
        with self.assertRaises(ValueError):
            emit_abstention_band("f", 0, "z", band_low=0.9, band_high=0.1)

    def test_negative_type_str(self):
        with self.assertRaises(ValueError):
            emit_abstention_band("f", 0, "z", band_low="0.2", band_high=0.8)

    def test_negative_type_int(self):
        with self.assertRaises(ValueError):
            emit_abstention_band("f", 0, "z", band_low=0, band_high=1)


class TestRefuse(unittest.TestCase):
    def test_refusal_not_qualified(self):
        band = refuse_abstention("k", 1, "a", band_low=0.5, band_high=0.5)
        self.assertFalse(band["qualified"])
        self.assertEqual(band["refusal_reason"], "CALIBRATION_UNQUALIFIED")

    def test_refusal_validates_bounds(self):
        with self.assertRaises(ValueError):
            refuse_abstention("k", 1, "a", band_low=-0.1, band_high=0.5)

    def test_refusal_validates_type(self):
        with self.assertRaises(ValueError):
            refuse_abstention("k", 1, "a", band_low="x", band_high=0.5)

    def test_refusal_reason_in_digest(self):
        a = refuse_abstention("k", 1, "a", band_low=0.5, band_high=0.5, reason="R1")
        b = refuse_abstention("k", 1, "a", band_low=0.5, band_high=0.5, reason="R2")
        self.assertNotEqual(a["handoff_digest"], b["handoff_digest"])


class TestValidateBand(unittest.TestCase):
    def test_positive(self):
        band = emit_abstention_band("g", 2, "xyz", band_low=0.3, band_high=0.7)
        result = validate_band_for_readback(band, band["handoff_digest"])
        self.assertTrue(result["positive"])

    def test_tampered_qualified_field(self):
        band = refuse_abstention("g", 2, "xyz", band_low=0.3, band_high=0.7)
        band["qualified"] = True
        result = validate_band_for_readback(band, band["handoff_digest"])
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INTEGRITY_MISMATCH")

    def test_tampered_refusal_reason(self):
        band = refuse_abstention("g", 2, "xyz", band_low=0.3, band_high=0.7, reason="X")
        band["refusal_reason"] = "Y"
        result = validate_band_for_readback(band, band["handoff_digest"])
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "INTEGRITY_MISMATCH")

    def test_unqualified_rejected(self):
        band = refuse_abstention("l", 1, "a", band_low=0.5, band_high=0.5)
        result = validate_band_for_readback(band, band["handoff_digest"])
        self.assertFalse(result["positive"])
        self.assertEqual(result["reason"], "BAND_UNQUALIFIED")

    def test_missing_band(self):
        result = validate_band_for_readback(None, "a" * 64)
        self.assertEqual(result["reason"], "BAND_MISSING")

    def test_out_of_range_in_band(self):
        band = emit_abstention_band("g", 2, "xyz", band_low=0.3, band_high=0.7)
        band["band_low"] = 1.5
        # digest won't match after tampering
        result = validate_band_for_readback(band, band["handoff_digest"])
        self.assertFalse(result["positive"])

    def test_digest_invalid(self):
        band = emit_abstention_band("j", 1, "a", band_low=0.1, band_high=0.9)
        result = validate_band_for_readback(band, "short")
        self.assertEqual(result["reason"], "DIGEST_INVALID")


class TestConsumeInReadback(unittest.TestCase):
    def test_accepted(self):
        band = emit_abstention_band("m", 3, "bld", band_low=0.2, band_high=0.8)
        out = consume_band_in_readback(band, band["handoff_digest"])
        self.assertEqual(out["status"], "ACCEPTED")
        self.assertIsNotNone(out["receipt"])
        self.assertTrue(out["receipt"]["qualified"])
        self.assertEqual(len(out["receipt"]["readback_digest"]), 64)

    def test_refused_missing(self):
        out = consume_band_in_readback(None, "a" * 64)
        self.assertEqual(out["status"], "REFUSED")
        self.assertIsNone(out["receipt"])

    def test_refused_unqualified(self):
        band = refuse_abstention("n", 1, "a", band_low=0.5, band_high=0.5)
        out = consume_band_in_readback(band, band["handoff_digest"])
        self.assertEqual(out["status"], "REFUSED")
        self.assertIsNone(out["receipt"])

    def test_regression_schema_drift_fails(self):
        band = emit_abstention_band("r", 1, "a", band_low=0.5, band_high=0.5)
        band["schema"] = "m02.refusal_calibration_abstention_band.v2"
        out = consume_band_in_readback(band, band["handoff_digest"])
        self.assertEqual(out["status"], "REFUSED")
        self.assertEqual(out["reason"], "SCHEMA_DRIFT")


if __name__ == "__main__":
    unittest.main()
