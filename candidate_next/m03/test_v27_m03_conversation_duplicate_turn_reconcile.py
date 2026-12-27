import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_conversation_duplicate_turn_reconcile import (
    ConversationReconciler,
    DuplicateTurnConflict,
    SchemaBoundaryError,
)


class ConversationReconcileTests(unittest.TestCase):
    def setUp(self):
        self.turn = {"turn_id": "t1", "role": "user", "content": "hello", "created_at": 1}

    def test_restart_replay_returns_stable_response_without_duplicate(self):
        state = {}
        first = ConversationReconciler(state).reconcile_turn(self.turn)
        restarted = ConversationReconciler(state)
        replay = restarted.reconcile_turn(self.turn)
        self.assertEqual(first, replay)
        self.assertEqual(replay, {"turn_id": "t1", "status": "committed", "content": "hello"})
        self.assertEqual(len(state["transcript"]), 1)
        self.assertEqual(list(state["receipts"]), ["t1"])

    def test_schema_boundary_rejects_missing_extra_and_bad_types_preserving_transcript(self):
        state = {}
        reconciler = ConversationReconciler(state)
        reconciler.reconcile_turn(self.turn)
        before = (list(state["transcript"]), dict(state["receipts"]))
        bad_turns = [
            {"turn_id": "t2", "role": "user"},
            {"turn_id": "t2", "role": "user", "content": "x", "unexpected": 1},
            {"turn_id": "", "role": "user", "content": "x"},
            {"turn_id": "t2", "role": "user", "content": 7},
            {"turn_id": "t2", "role": "user", "content": "x", "created_at": True},
            "not-a-mapping",
        ]
        for bad in bad_turns:
            with self.assertRaises(SchemaBoundaryError):
                reconciler.reconcile_turn(bad)
            self.assertEqual((state["transcript"], state["receipts"]), before)

    def test_boundary_accepts_optional_field_and_rejects_whitespace(self):
        state = {}
        turn = {"turn_id": "t2", "role": "assistant", "content": "ok"}
        ConversationReconciler(state).reconcile_turn(turn)
        with self.assertRaises(SchemaBoundaryError):
            ConversationReconciler(state).reconcile_turn(
                {"turn_id": "t3", "role": "user", "content": "   "}
            )
        self.assertEqual(len(state["transcript"]), 1)

    def test_mutated_duplicate_is_rejected_without_overwrite(self):
        state = {}
        reconciler = ConversationReconciler(state)
        original = reconciler.reconcile_turn(self.turn)
        mutated = dict(self.turn, content="changed")
        with self.assertRaises(DuplicateTurnConflict):
            reconciler.reconcile_turn(mutated)
        self.assertEqual(state["transcript"][0]["content"], "hello")
        self.assertEqual(state["receipts"]["t1"], original)
        self.assertEqual(len(state["transcript"]), 1)

    def test_crash_between_transcript_and_receipt_recovers_one_commit(self):
        state = {}
        def crash():
            raise RuntimeError("simulated crash")
        with self.assertRaises(RuntimeError):
            ConversationReconciler(state).reconcile_turn(self.turn, crash)
        self.assertEqual(len(state["transcript"]), 1)
        self.assertEqual(state["receipts"], {})
        restarted = ConversationReconciler(state)
        self.assertEqual(restarted.recover(), 1)
        self.assertEqual(len(state["transcript"]), 1)
        self.assertEqual(state["receipts"]["t1"]["status"], "committed")
        self.assertEqual(restarted.reconcile_turn(self.turn)["turn_id"], "t1")
        self.assertEqual(len(state["transcript"]), 1)

    def test_recover_deduplicates_transcript_and_keeps_first_payload(self):
        state = {
            "transcript": [
                dict(self.turn),
                dict(self.turn, content="mutated-later"),
                dict(self.turn),
            ],
            "receipts": {},
        }
        reconciler = ConversationReconciler(state)
        self.assertEqual(reconciler.recover(), 1)
        self.assertEqual(len(state["transcript"]), 1)
        self.assertEqual(state["transcript"][0]["content"], "hello")

    def test_returned_receipt_is_copy(self):
        state = {}
        reconciler = ConversationReconciler(state)
        receipt = reconciler.reconcile_turn(self.turn)
        receipt["status"] = "mutated"
        self.assertEqual(reconciler.reconcile_turn(self.turn)["status"], "committed")


if __name__ == "__main__":
    unittest.main()
