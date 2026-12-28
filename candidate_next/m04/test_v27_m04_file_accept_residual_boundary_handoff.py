import sys
import pathlib
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from civil_allocation_residual import PhaseInput
from v27_m04_file_accept_residual_boundary_handoff import (
    perform_acceptance,
    replay_handoff,
    ResidualBoundaryReceipt,
    HandoffRecord,
)


def _phases():
    return [
        PhaseInput("A", Decimal("70"), "USD", "2024-01-01"),
        PhaseInput("B", Decimal("30"), "USD", "2024-01-01"),
    ]


class TestNominal(unittest.TestCase):
    def test_acceptance_emits_receipt(self):
        record = perform_acceptance(100, _phases())
        self.assertTrue(record.accepted)
        self.assertTrue(record.receipt.boundary_met)
        self.assertEqual(record.receipt.total_minor_units, 100)
        self.assertEqual(len(record.receipt.allocations), 2)

    def test_replay_returns_same_receipt(self):
        record = perform_acceptance(100, _phases())
        replayed = replay_handoff(record)
        self.assertIs(replayed, record.receipt)

    def test_residual_equals_remainder(self):
        record = perform_acceptance(100, _phases())
        self.assertEqual(record.receipt.total_residual, 0)


class TestBoundary(unittest.TestCase):
    def test_residual_at_threshold_passes(self):
        record = perform_acceptance(101, _phases())
        self.assertTrue(record.accepted)
        self.assertEqual(record.receipt.total_residual, 1)

    def test_custom_threshold_rejects_below(self):
        record = perform_acceptance(100, _phases(), boundary_threshold=1)
        self.assertFalse(record.accepted)
        self.assertIn("residual below boundary", record.rejection_reason)

    def test_replay_rejected_raises(self):
        record = perform_acceptance(100, _phases(), boundary_threshold=1)
        with self.assertRaises(ValueError):
            replay_handoff(record)


class TestNegative(unittest.TestCase):
    def test_empty_phases_fails_closed(self):
        record = perform_acceptance(100, [])
        self.assertFalse(record.accepted)
        self.assertIn("missing residual evidence", record.rejection_reason)

    def test_invalid_phases_fails_closed(self):
        bad = [PhaseInput("A", Decimal("0"), "USD", "2024-01-01")]
        record = perform_acceptance(100, bad)
        self.assertFalse(record.accepted)
        self.assertIn("missing residual evidence", record.rejection_reason)

    def test_negative_total_fails_closed(self):
        record = perform_acceptance(-5, _phases())
        self.assertFalse(record.accepted)
        self.assertIn("missing residual evidence", record.rejection_reason)

    def test_no_handoff_receipt_on_rejection(self):
        record = perform_acceptance(100, [], boundary_threshold=1)
        self.assertFalse(record.accepted)
        self.assertIsNotNone(record.rejection_reason)
        self.assertIsInstance(record.receipt, ResidualBoundaryReceipt)
        self.assertFalse(record.receipt.boundary_met)


if __name__ == "__main__":
    unittest.main()
