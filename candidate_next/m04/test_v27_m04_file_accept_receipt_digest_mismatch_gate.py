"""Tests for v27_m04_file_accept_receipt_digest_mismatch_gate.

Covers: gate logic, pipeline integration, non-regression on allocation,
adversarial / boundary cases.  Zero skipped tests.
"""

import sys
import pathlib
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_file_accept_receipt_digest_mismatch_gate import (
    FileAcceptReceipt, AcceptResult, FileAcceptPipeline,
    compute_digest, validate_receipt_digest,
)
from civil_allocation_residual import PhaseInput, allocate_phases


PAYLOAD = b"invoice-2024-q1.csv\n"
GOOD = compute_digest(PAYLOAD)


class TestGatePure(unittest.TestCase):
    """Isolated gate unit tests."""

    def test_nominal_accept(self):
        r = validate_receipt_digest(FileAcceptReceipt("f", GOOD), PAYLOAD)
        self.assertTrue(r.accepted)
        self.assertEqual(r.reason, "ok")

    def test_digest_mismatch(self):
        r = validate_receipt_digest(FileAcceptReceipt("f", "a" * 64), PAYLOAD)
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, "digest_mismatch")

    def test_missing_digest_none(self):
        r = validate_receipt_digest(FileAcceptReceipt("f"), PAYLOAD)
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, "missing_digest")

    def test_empty_staged(self):
        r = validate_receipt_digest(FileAcceptReceipt("f", GOOD), b"")
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, "empty_staged_bytes")

    def test_truncated_staged(self):
        r = validate_receipt_digest(FileAcceptReceipt("f", GOOD), PAYLOAD[:3])
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, "digest_mismatch")

    def test_none_staged(self):
        r = validate_receipt_digest(FileAcceptReceipt("f", GOOD), None)
        self.assertFalse(r.accepted)


class TestPipelineIntegration(unittest.TestCase):
    """End-to-end pipeline integration."""

    def setUp(self):
        self.pipe = FileAcceptPipeline()

    def test_stage_and_accept(self):
        receipt = self.pipe.stage("doc1", PAYLOAD)
        result = self.pipe.accept(receipt)
        self.assertTrue(result.accepted)
        self.assertIn("doc1", self.pipe.committed_ids())
        self.assertEqual(self.pipe.payload_for("doc1"), PAYLOAD)

    def test_corrupted_rejected_not_committed(self):
        receipt = self.pipe.stage_corrupted("bad", PAYLOAD, "0" * 64)
        result = self.pipe.accept(receipt)
        self.assertFalse(result.accepted)
        self.assertNotIn("bad", self.pipe.committed_ids())
        self.assertIsNone(self.pipe.payload_for("bad"))

    def test_allocate_from_committed(self):
        self.pipe.stage("a", b"x")
        self.pipe.accept(self.pipe.stage("a", b"x"))  # re-accept ok
        phases = [PhaseInput("p1", Decimal("1"), "EUR", "2024-01-01"),
                  PhaseInput("p2", Decimal("2"), "EUR", "2024-01-01")]
        allocs, rem = self.pipe.allocate_from_committed(phases, 100)
        self.assertEqual(sum(a.allocated_units for a in allocs), 100)

    def test_allocate_rejects_when_no_committed(self):
        phases = [PhaseInput("p1", Decimal("1"), "EUR", "2024-01-01")]
        with self.assertRaises(RuntimeError):
            self.pipe.allocate_from_committed(phases, 10)

    def test_non_regression_allocation_matches_direct(self):
        """Gate does not alter allocation results vs direct call."""
        self.pipe.stage("f", b"data")
        self.pipe.accept(self.pipe.stage("f", b"data"))
        phases = [PhaseInput("a", Decimal("3"), "USD", "2024-06-01"),
                  PhaseInput("b", Decimal("7"), "USD", "2024-06-01")]
        from_pipe, _ = self.pipe.allocate_from_committed(phases, 1000)
        from_direct, _ = allocate_phases(1000, phases)
        self.assertEqual([(a.phase_id, a.allocated_units) for a in from_pipe],
                         [(a.phase_id, a.allocated_units) for a in from_direct])

    def test_mixed_accept_reject_only_good_committed(self):
        self.pipe.stage("good", PAYLOAD)
        self.pipe.accept(FileAcceptReceipt("good", GOOD))
        self.pipe.stage("bad", PAYLOAD)
        self.pipe.accept(FileAcceptReceipt("bad", "f" * 64))
        self.assertEqual(self.pipe.committed_ids(), ["good"])
        self.assertEqual(len(self.pipe.results), 2)


if __name__ == "__main__":
    unittest.main()
