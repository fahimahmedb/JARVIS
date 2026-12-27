import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_m06_file_acceptance_receipt_restart_journey import (
    JourneyState, FileAcceptance, JourneyReceipt, drive_journey, drive_with_interrupt,
)


class TestNominal(unittest.TestCase):
    def test_full_journey_emits_one_receipt(self):
        state = JourneyState()
        receipt = drive_journey(state, "f1", "abc123")
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt["confirmed"])
        self.assertTrue(receipt["receipt_emitted"])
        self.assertEqual(receipt["restart_count"], 1)
        self.assertEqual(len(state.emitted_receipts), 1)

    def test_idempotent_accept(self):
        state = JourneyState()
        state.accept_file("f1", "h1")
        j2 = state.accept_file("f1", "h1")
        self.assertEqual(j2.acceptance.content_hash, "h1")
        self.assertEqual(len(state._journeys), 1)


class TestBoundary(unittest.TestCase):
    def test_restart_preserves_journey(self):
        state = JourneyState()
        state.accept_file("f1", "h1")
        j = state.restart("f1")
        self.assertEqual(j.restart_count, 1)
        j2 = state.restart("f1")
        self.assertEqual(j2.restart_count, 2)

    def test_interrupt_then_confirm(self):
        state = JourneyState()
        receipt = drive_with_interrupt(state, "f1", "h1")
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt["restart_count"], 2)
        self.assertEqual(len(state.emitted_receipts), 1)

    def test_nonexistent_file_returns_none(self):
        state = JourneyState()
        self.assertIsNone(state.confirm("missing", "h"))
        self.assertIsNone(state.restart("missing"))


class TestNegative(unittest.TestCase):
    def test_tampered_hash_rejected(self):
        state = JourneyState()
        state.accept_file("f1", "good")
        self.assertIsNone(state.confirm("f1", "tampered"))
        self.assertEqual(len(state.emitted_receipts), 0)

    def test_replay_after_emit_returns_none(self):
        state = JourneyState()
        drive_journey(state, "f1", "h1")
        self.assertIsNone(state.confirm("f1", "h1"))
        self.assertEqual(len(state.emitted_receipts), 1)

    def test_no_duplicate_acceptance(self):
        state = JourneyState()
        drive_journey(state, "f1", "h1")
        drive_journey(state, "f1", "h1")
        self.assertEqual(len(state.emitted_receipts), 1)


if __name__ == "__main__":
    unittest.main()
