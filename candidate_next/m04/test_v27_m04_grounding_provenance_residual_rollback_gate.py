"""Tests for M04/F04 grounding provenance residual rollback gate."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_grounding_provenance_residual_rollback_gate import (
    GateVerdict, GroundingProvenanceResidualRollbackGate,
    ProvenanceReceipt, ResidualAllocation, PRODUCT_F04,
)


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = GroundingProvenanceResidualRollbackGate()
        self.receipt = ProvenanceReceipt.from_counts([2, 3, 5])
        self.gate.register_receipt("r1", self.receipt)

    def test_accept_valid_residuals(self):
        residuals = [ResidualAllocation("s1", 1), ResidualAllocation("s2", 2)]
        result = self.gate.evaluate("req1", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.ACCEPTED)
        self.assertEqual(len(result.accepted_residuals), 2)

    def test_empty_residuals_accepted(self):
        result = self.gate.evaluate("req2", "r1", [])
        self.assertEqual(result.verdict, GateVerdict.ACCEPTED)

    def test_product_f04_wrapper(self):
        residuals = [ResidualAllocation("s1", 3), ResidualAllocation("s2", 4)]
        result = PRODUCT_F04(self.gate, "req3", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.ACCEPTED)


class TestBoundary(unittest.TestCase):
    def test_non_monotonic_refused(self):
        gate = GroundingProvenanceResidualRollbackGate()
        gate.register_receipt("r1", ProvenanceReceipt.from_counts([10, 10, 10]))
        residuals = [ResidualAllocation("s1", 5), ResidualAllocation("s2", 2)]
        result = gate.evaluate("req1", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.REFUSED)
        self.assertEqual(result.reason, "non_monotonic_counts")

    def test_duplicated_counts_refused(self):
        gate = GroundingProvenanceResidualRollbackGate()
        gate.register_receipt("r1", ProvenanceReceipt.from_counts([10, 10, 10]))
        residuals = [ResidualAllocation("s1", 3), ResidualAllocation("s2", 3)]
        result = gate.evaluate("req1", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.REFUSED)
        self.assertEqual(result.reason, "duplicated_counts")

    def test_residual_exceeds_provenance(self):
        gate = GroundingProvenanceResidualRollbackGate()
        gate.register_receipt("r1", ProvenanceReceipt.from_counts([1, 1]))
        residuals = [ResidualAllocation("s1", 2), ResidualAllocation("s2", 3), ResidualAllocation("s3", 4)]
        result = gate.evaluate("req1", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.REFUSED)
        self.assertEqual(result.reason, "residual_count_exceeds_provenance")

    def test_total_exceeds_provenance(self):
        gate = GroundingProvenanceResidualRollbackGate()
        gate.register_receipt("r1", ProvenanceReceipt.from_counts([1, 2]))
        residuals = [ResidualAllocation("s1", 2), ResidualAllocation("s2", 3)]
        result = gate.evaluate("req1", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.REFUSED)
        self.assertEqual(result.reason, "unreconcilable_to_provenance")


class TestNegative(unittest.TestCase):
    def test_missing_receipt_fails_closed(self):
        gate = GroundingProvenanceResidualRollbackGate()
        residuals = [ResidualAllocation("s1", 1)]
        result = gate.evaluate("req1", "missing", residuals)
        self.assertEqual(result.verdict, GateVerdict.REFUSED)
        self.assertEqual(result.accepted_residuals, [])

    def test_empty_digest_fails_closed(self):
        gate = GroundingProvenanceResidualRollbackGate()
        receipt = ProvenanceReceipt(provenance_digest="", allocation_counts=(5,))
        gate.register_receipt("r1", receipt)
        residuals = [ResidualAllocation("s1", 1)]
        result = gate.evaluate("req1", "r1", residuals)
        self.assertEqual(result.verdict, GateVerdict.REFUSED)
        self.assertEqual(result.accepted_residuals, [])

    def test_idempotent_replay(self):
        gate = GroundingProvenanceResidualRollbackGate()
        gate.register_receipt("r1", ProvenanceReceipt.from_counts([10, 20]))
        residuals = [ResidualAllocation("s1", 1), ResidualAllocation("s2", 2)]
        r1 = gate.evaluate("req1", "r1", residuals)
        r2 = gate.evaluate("req1", "r1", residuals)
        self.assertIs(r1, r2)
        self.assertEqual(len(r1.accepted_residuals), 2)
        self.assertEqual(len(r2.accepted_residuals), 2)

    def test_idempotent_replay_refused(self):
        gate = GroundingProvenanceResidualRollbackGate()
        gate.register_receipt("r1", ProvenanceReceipt.from_counts([1, 1]))
        residuals = [ResidualAllocation("s1", 5), ResidualAllocation("s2", 3)]
        r1 = gate.evaluate("req1", "r1", residuals)
        r2 = gate.evaluate("req1", "r1", residuals)
        self.assertEqual(r1.verdict, GateVerdict.REFUSED)
        self.assertIs(r1, r2)
        self.assertEqual(r1.accepted_residuals, [])


if __name__ == "__main__":
    unittest.main()
