import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_grounding_provenance_caller_journey_gate import (
    gate_journey,
    caller_answer,
    compute_digest,
)

SHA = "a" * 64
CAND = "cand-1"


def _g():
    return {
        "candidate_id": CAND,
        "grounding_complete": True,
        "abstained": False,
        "manifest_sha256": "inv-hash",
        "answer": "42",
        "spans": [{"path": "pkg/mod.py", "sha256": SHA, "source_ref": "src-v1"}],
    }


def _p():
    return {
        "candidate_id": CAND,
        "manifest_sha256": "inv-hash",
        "entries": [{"path": "pkg/mod.py", "sha256": SHA, "source_ref": "src-v1"}],
    }


class TestJourneyGate(unittest.TestCase):
    def test_nominal_allows(self):
        r = gate_journey(CAND, _g(), _p())
        self.assertTrue(r["ready"])
        self.assertEqual(r["decision"], "ALLOW")
        self.assertEqual(r["reasons"], [])
        self.assertIsNotNone(r["provenance_digest"])

    def test_digest_deterministic(self):
        d = compute_digest("pkg/mod.py", SHA, "src-v1")
        self.assertEqual(d, compute_digest("pkg/mod.py", SHA, "src-v1"))

    def test_missing_provenance_entry_abstains(self):
        p = _p()
        p["entries"] = []
        r = gate_journey(CAND, _g(), p)
        self.assertFalse(r["ready"])
        self.assertIn("PROVENANCE_MISSING_FOR:pkg/mod.py", r["reasons"])

    def test_mismatched_digest_blocks(self):
        p = _p()
        p["entries"][0]["sha256"] = "b" * 64
        r = gate_journey(CAND, _g(), p)
        self.assertIn("PROVENANCE_DIGEST_MISMATCH:pkg/mod.py", r["reasons"])

    def test_missing_source_ref_blocks(self):
        p = _p()
        del p["entries"][0]["source_ref"]
        r = gate_journey(CAND, _g(), p)
        self.assertIn("PROVENANCE_SOURCE_REF_MISSING:pkg/mod.py", r["reasons"])

    def test_manifest_mismatch_blocks(self):
        p = _p()
        p["manifest_sha256"] = "other"
        r = gate_journey(CAND, _g(), p)
        self.assertIn("MANIFEST_HASH_MISMATCH", r["reasons"])

    def test_grounding_incomplete_blocks(self):
        g = _g()
        g["grounding_complete"] = False
        r = gate_journey(CAND, g, _p())
        self.assertIn("GROUNDING_INCOMPLETE", r["reasons"])

    def test_grounding_abstained_blocks(self):
        g = _g()
        g["abstained"] = True
        r = gate_journey(CAND, g, _p())
        self.assertIn("GROUNDING_ABSTAINED", r["reasons"])

    def test_no_spans_blocks(self):
        g = _g()
        g["spans"] = []
        r = gate_journey(CAND, g, _p())
        self.assertIn("GROUNDING_NO_SPANS", r["reasons"])

    def test_candidate_mismatch_blocks(self):
        p = _p()
        p["candidate_id"] = "other"
        r = gate_journey(CAND, _g(), p)
        self.assertIn("PROVENANCE_CANDIDATE_MISMATCH", r["reasons"])

    def test_source_ref_mismatch_blocks(self):
        p = _p()
        p["entries"][0]["source_ref"] = "src-v2"
        r = gate_journey(CAND, _g(), p)
        self.assertIn("PROVENANCE_SOURCE_MISMATCH:pkg/mod.py", r["reasons"])

    def test_both_manifest_absent_blocks(self):
        g = _g()
        p = _p()
        del g["manifest_sha256"]
        del p["manifest_sha256"]
        r = gate_journey(CAND, g, p)
        self.assertFalse(r["ready"])
        self.assertIn("MANIFEST_SHA256_ABSENT", r["reasons"])

    def test_grounding_manifest_absent_only_blocks(self):
        g = _g()
        del g["manifest_sha256"]
        r = gate_journey(CAND, g, _p())
        self.assertIn("GROUNDING_MANIFEST_SHA256_MISSING", r["reasons"])

    def test_provenance_manifest_absent_only_blocks(self):
        p = _p()
        del p["manifest_sha256"]
        r = gate_journey(CAND, _g(), p)
        self.assertIn("PROVENANCE_MANIFEST_SHA256_MISSING", r["reasons"])

    def test_span_sha256_none_blocks(self):
        g = _g()
        g["spans"][0]["sha256"] = None
        r = gate_journey(CAND, g, _p())
        self.assertIn("GROUNDING_SPAN_SHA256_MISSING:pkg/mod.py", r["reasons"])

    def test_entry_sha256_none_blocks(self):
        p = _p()
        p["entries"][0]["sha256"] = None
        r = gate_journey(CAND, _g(), p)
        self.assertIn("PROVENANCE_ENTRY_SHA256_MISSING:pkg/mod.py", r["reasons"])

    def test_both_sha256_none_not_treated_as_match(self):
        g = _g()
        p = _p()
        g["spans"][0]["sha256"] = None
        p["entries"][0]["sha256"] = None
        r = gate_journey(CAND, g, p)
        self.assertFalse(r["ready"])
        self.assertIn("GROUNDING_SPAN_SHA256_MISSING:pkg/mod.py", r["reasons"])


class TestCallerAnswer(unittest.TestCase):
    def test_caller_gets_answer_when_grounded(self):
        r = caller_answer(CAND, _g(), _p())
        self.assertFalse(r["abstained"])
        self.assertEqual(r["answer"], "42")
        self.assertIsNotNone(r["provenance_digest"])

    def test_caller_abstains_on_missing_provenance(self):
        p = _p()
        p["entries"] = []
        r = caller_answer(CAND, _g(), p)
        self.assertTrue(r["abstained"])
        self.assertIsNone(r["answer"])

    def test_caller_abstains_on_omitted_evidence(self):
        g = _g()
        g["grounding_complete"] = False
        r = caller_answer(CAND, g, _p())
        self.assertTrue(r["abstained"])

    def test_journey_integration_wiring(self):
        g = _g()
        p = _p()
        result = caller_answer(CAND, g, p)
        self.assertFalse(result["abstained"])
        self.assertEqual(result["provenance_digest"], gate_journey(CAND, g, p)["provenance_digest"])

    def test_caller_abstains_on_absent_manifest(self):
        g = _g()
        p = _p()
        del g["manifest_sha256"]
        del p["manifest_sha256"]
        r = caller_answer(CAND, g, p)
        self.assertTrue(r["abstained"])
        self.assertIn("MANIFEST_SHA256_ABSENT", r["reasons"])


if __name__ == "__main__":
    unittest.main()
