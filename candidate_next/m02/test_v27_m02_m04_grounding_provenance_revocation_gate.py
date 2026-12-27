import sys
import pathlib
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_grounding_provenance_revocation_gate import (
    GroundingProvenanceGate, RevocationRegistry, RevocationStatus,
    ProvenanceRecord, QuarantineReceipt
)


class TestNominalJourney(unittest.TestCase):
    def setUp(self):
        self.registry = RevocationRegistry()
        self.gate = GroundingProvenanceGate(self.registry)

    def test_m02_grounds_then_m04_emits(self):
        prov = self.gate.create_provenance("doc-1", "rev-abc", "Earth is round")
        result = self.gate.emit_groundable(prov)
        self.assertIsNotNone(result)
        self.assertIn("Earth is round", result)

    def test_revocation_invalidates_m04(self):
        prov = self.gate.create_provenance("doc-1", "rev-abc", "Earth is round")
        self.registry.revoke("doc-1", "rev-abc")
        self.assertIsNone(self.gate.emit_groundable(prov))

    def test_quarantine_receipt_on_revocation(self):
        prov = self.gate.create_provenance("doc-2", "rev-x", "claim")
        self.registry.revoke("doc-2", "rev-x")
        valid, receipt = self.gate.validate_for_m04(prov)
        self.assertFalse(valid)
        self.assertEqual(receipt.reason, "source_revoked")

    def test_revoked_citation_count_tracks_blocked_reuses(self):
        prov = self.gate.create_provenance("doc-3", "rev-1", "claim-a")
        self.registry.revoke("doc-3", "rev-1")
        for _ in range(3):
            self.gate.emit_groundable(prov)
        self.assertEqual(self.gate.revoked_citation_count(), 3)


class TestBoundary(unittest.TestCase):
    def setUp(self):
        self.registry = RevocationRegistry()
        self.gate = GroundingProvenanceGate(self.registry)

    def test_multi_revision_revocation_independent(self):
        self.registry.revoke("doc-a", "rev-1")
        self.registry.revoke("doc-a", "rev-2")
        self.assertEqual(self.registry.check("doc-a", "rev-1"), RevocationStatus.REVOKED)
        self.assertEqual(self.registry.check("doc-a", "rev-2"), RevocationStatus.REVOKED)
        self.assertEqual(self.registry.check("doc-a", "rev-3"), RevocationStatus.ACTIVE)

    def test_unknown_when_unregistered_source_strict(self):
        strict_reg = RevocationRegistry(require_known_sources=True)
        strict_reg.register_source("known-src")
        self.assertEqual(strict_reg.check("unknown-src", "r1"), RevocationStatus.UNKNOWN)
        self.assertEqual(strict_reg.check("known-src", "r1"), RevocationStatus.ACTIVE)

    def test_empty_revision_quarantined(self):
        prov = ProvenanceRecord(source_id="doc", revision="", claim="c", timestamp=1.0)
        valid, receipt = self.gate.validate_for_m04(prov)
        self.assertFalse(valid)
        self.assertEqual(receipt.reason, "missing_revision")

    def test_empty_claim_quarantined(self):
        prov = ProvenanceRecord(source_id="doc", revision="r", claim="", timestamp=1.0)
        valid, receipt = self.gate.validate_for_m04(prov)
        self.assertFalse(valid)
        self.assertEqual(receipt.reason, "missing_claim")


class TestAdversarial(unittest.TestCase):
    def setUp(self):
        self.registry = RevocationRegistry()
        self.gate = GroundingProvenanceGate(self.registry)

    def test_none_provenance_fails_closed(self):
        valid, receipt = self.gate.validate_for_m04(None)
        self.assertFalse(valid)
        self.assertIn("missing", receipt.reason)

    def test_unknown_status_blocks_emission(self):
        strict_reg = RevocationRegistry(require_known_sources=True)
        strict_gate = GroundingProvenanceGate(strict_reg)
        prov = strict_gate.create_provenance("ghost", "r1", "claim")
        self.assertIsNone(strict_gate.emit_groundable(prov))
        self.assertEqual(strict_gate.unverifiable_citation_count(), 1)

    def test_reuse_after_revocation_always_blocked(self):
        prov = self.gate.create_provenance("doc-x", "r1", "secret")
        self.registry.revoke("doc-x", "r1")
        for _ in range(5):
            self.assertIsNone(self.gate.emit_groundable(prov))


if __name__ == "__main__":
    unittest.main()
