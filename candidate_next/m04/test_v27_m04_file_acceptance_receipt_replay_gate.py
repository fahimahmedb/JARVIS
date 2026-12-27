import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m04_file_acceptance_receipt_replay_gate import (
    ACCEPTED, ABSTAINED, REJECTED, FileAcceptanceReplayGate,
)


class FileAcceptanceReplayGateTests(unittest.TestCase):
    def test_submit_accepts_and_pins_revision(self):
        gate = FileAcceptanceReplayGate(current_revision=7)
        receipt = gate.submit("r1", 7, {"path": "a.pdf"})
        self.assertEqual(receipt["decision"], ACCEPTED)
        self.assertEqual(receipt["revision"], 7)
        self.assertEqual(len(gate.side_effects), 1)

    def test_identical_replay_has_no_duplicate_effect(self):
        gate = FileAcceptanceReplayGate(current_revision=7)
        original = gate.submit("r1", 7, {"path": "a.pdf"})
        replayed = gate.replay("r1", 7, {"path": "a.pdf"})
        self.assertEqual(replayed, original)
        self.assertEqual(len(gate.side_effects), 1)

    def test_restart_replays_from_shared_journal(self):
        journal = {}
        first = FileAcceptanceReplayGate(journal, 3)
        original = first.submit("r1", 3, {"path": "a.pdf"})
        restarted = FileAcceptanceReplayGate(journal, 8)
        replayed = restarted.replay("r1", 3, {"path": "a.pdf"})
        self.assertEqual(replayed, original)
        self.assertEqual(len(restarted.side_effects), 1)

    def test_stale_submit_abstains_without_effect(self):
        gate = FileAcceptanceReplayGate(current_revision=5)
        receipt = gate.submit("r1", 4, {"path": "a.pdf"}, current_revision=5)
        self.assertEqual(receipt["decision"], ABSTAINED)
        self.assertEqual(receipt["reason"], "stale_revision")
        self.assertEqual(gate.side_effects, [])
        self.assertNotIn("r1", gate.journal["receipts"])

    def test_missing_receipt_replay_abstains(self):
        gate = FileAcceptanceReplayGate(current_revision=5)
        receipt = gate.replay("missing", 5, {"path": "a.pdf"})
        self.assertEqual(receipt["decision"], ABSTAINED)
        self.assertEqual(receipt["reason"], "missing_receipt")
        self.assertEqual(gate.side_effects, [])

    def test_replay_stale_revision_abstains(self):
        gate = FileAcceptanceReplayGate(current_revision=5)
        gate.submit("r1", 5, {"path": "a.pdf"})
        receipt = gate.replay("r1", 4, {"path": "a.pdf"})
        self.assertEqual(receipt["decision"], ABSTAINED)
        self.assertEqual(receipt["reason"], "stale_revision")
        self.assertEqual(len(gate.side_effects), 1)

    def test_altered_duplicate_is_rejected(self):
        gate = FileAcceptanceReplayGate(current_revision=5)
        gate.submit("r1", 5, {"path": "a.pdf"})
        receipt = gate.replay("r1", 5, {"path": "b.pdf"})
        self.assertEqual(receipt["decision"], REJECTED)
        self.assertEqual(receipt["reason"], "payload_mismatch")
        self.assertEqual(len(gate.side_effects), 1)

    def test_submit_uses_replay_rules_for_existing_receipt(self):
        gate = FileAcceptanceReplayGate(current_revision=5)
        gate.submit("r1", 5, {"path": "a.pdf"})
        same = gate.submit("r1", 5, {"path": "a.pdf"})
        altered = gate.submit("r1", 5, {"path": "b.pdf"})
        self.assertEqual(same["decision"], ACCEPTED)
        self.assertEqual(altered["decision"], REJECTED)
        self.assertEqual(len(gate.side_effects), 1)

    def test_boundary_revision_zero_is_valid(self):
        gate = FileAcceptanceReplayGate(current_revision=0)
        receipt = gate.submit("r0", 0, {})
        self.assertEqual(receipt["decision"], ACCEPTED)
        self.assertEqual(len(gate.side_effects), 1)

    def test_negative_and_bool_revisions_abstain(self):
        gate = FileAcceptanceReplayGate(current_revision=0)
        self.assertEqual(gate.submit("r1", -1, {})["decision"], ABSTAINED)
        self.assertEqual(gate.submit("r2", False, {})["decision"], ABSTAINED)
        self.assertEqual(gate.side_effects, [])

    def test_invalid_payloads_rejected_without_effect(self):
        gate = FileAcceptanceReplayGate(current_revision=1)
        for receipt_id, payload in (("r1", []), ("r2", {"x": object()})):
            receipt = gate.submit(receipt_id, 1, payload)
            self.assertEqual(receipt["decision"], REJECTED)
        self.assertEqual(gate.side_effects, [])

    def test_empty_receipt_id_abstains(self):
        gate = FileAcceptanceReplayGate(current_revision=1)
        receipt = gate.submit("", 1, {})
        self.assertEqual(receipt["decision"], ABSTAINED)
        self.assertEqual(gate.side_effects, [])

    def test_returned_receipts_are_isolated_copies(self):
        gate = FileAcceptanceReplayGate(current_revision=1)
        receipt = gate.submit("r1", 1, {"path": "a.pdf"})
        receipt["decision"] = "tampered"
        self.assertEqual(gate.replay("r1", 1, {"path": "a.pdf"})["decision"], ACCEPTED)
        effects = gate.side_effects
        effects.append({"receipt_id": "bad"})
        self.assertEqual(len(gate.side_effects), 1)

    def test_key_order_does_not_change_payload_identity(self):
        gate = FileAcceptanceReplayGate(current_revision=1)
        gate.submit("r1", 1, {"a": 1, "b": 2})
        receipt = gate.replay("r1", 1, {"b": 2, "a": 1})
        self.assertEqual(receipt["decision"], ACCEPTED)
        self.assertEqual(len(gate.side_effects), 1)


if __name__ == "__main__":
    unittest.main()
