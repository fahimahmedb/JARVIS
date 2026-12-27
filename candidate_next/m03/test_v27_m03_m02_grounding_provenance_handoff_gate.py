import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_m02_grounding_provenance_handoff_gate import (
    GroundingProvenance, HandoffGate, HandoffResult, handoff, m03_orchestrate,
)


class TestHashIntegrity(unittest.TestCase):
    def test_stable(self):
        p = GroundingProvenance(source_refs=["a", "b"], revision="3", content="x")
        self.assertEqual(p.hash(), p.hash())

    def test_content_affects_hash(self):
        a = GroundingProvenance(source_refs=["a"], revision="1", content="foo")
        b = GroundingProvenance(source_refs=["a"], revision="1", content="bar")
        self.assertNotEqual(a.hash(), b.hash())

    def test_order_independent(self):
        self.assertEqual(
            GroundingProvenance(source_refs=["b", "a"], revision="1").hash(),
            GroundingProvenance(source_refs=["a", "b"], revision="1").hash(),
        )


class TestNominalHandoff(unittest.TestCase):
    def test_accepted_preserves_hash(self):
        prov = GroundingProvenance(source_refs=["doc1"], revision="5", content="x")
        gate = HandoffGate(expected_revision="5", current_revision=5)
        res = gate.process(prov)
        self.assertTrue(res.accepted)
        self.assertEqual(res.provenance_hash, prov.hash())

    def test_handoff_none_revision_not_stringified(self):
        res = handoff({"source_refs": ["s"], "revision": None}, "5", 5)
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "empty_provenance_revision")

    def test_m03_emits_on_valid(self):
        res = handoff({"source_refs": ["r"], "revision": "1", "content": "c"}, "1", 1)
        out = m03_orchestrate(res)
        self.assertEqual(out["status"], "emit")


class TestNegative(unittest.TestCase):
    def test_missing_source_refs(self):
        res = handoff({"revision": "1"}, "1", 1)
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "missing_source_refs")

    def test_revision_mismatch(self):
        res = handoff({"source_refs": ["a"], "revision": "1"}, "2", 2)
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "revision_mismatch")

    def test_negative_derivation(self):
        prov = GroundingProvenance(source_refs=["a"], revision="10")
        gate = HandoffGate(expected_revision="10", current_revision=5)
        res = gate.process(prov)
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "negative_derivation")
        self.assertEqual(len(gate.quarantine), 1)

    def test_negative_derivation_via_handoff(self):
        res = handoff({"source_refs": ["a"], "revision": "99"}, "99", 1)
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "negative_derivation")

    def test_stale_quarantined(self):
        res = handoff({"source_refs": ["a"], "revision": "1"}, "1", 10)
        self.assertEqual(res.reason, "stale_provenance")

    def test_m03_quarantines_negative(self):
        res = handoff({"source_refs": ["a"], "revision": "50"}, "50", 1)
        out = m03_orchestrate(res)
        self.assertEqual(out["status"], "quarantine")
        self.assertEqual(out["reason"], "negative_derivation")

    def test_invalid_revision(self):
        prov = GroundingProvenance(source_refs=["a"], revision="abc")
        gate = HandoffGate(expected_revision="abc", current_revision=5)
        self.assertEqual(gate.process(prov).reason, "invalid_revision")

    def test_empty_expected_quarantined(self):
        prov = GroundingProvenance(source_refs=["a"], revision="")
        gate = HandoffGate(expected_revision="", current_revision=5)
        res = gate.process(prov)
        self.assertEqual(res.reason, "empty_expected_revision")


class TestFreshnessBoundary(unittest.TestCase):
    def test_exact_threshold_fresh(self):
        res = handoff({"source_refs": ["a"], "revision": "3"}, "3", 8)
        self.assertTrue(res.accepted)

    def test_one_over_stale(self):
        res = handoff({"source_refs": ["a"], "revision": "2"}, "2", 8)
        self.assertFalse(res.accepted)

    def test_zero_delta_fresh(self):
        res = handoff({"source_refs": ["a"], "revision": "7"}, "7", 7)
        self.assertTrue(res.accepted)


if __name__ == "__main__":
    unittest.main()
