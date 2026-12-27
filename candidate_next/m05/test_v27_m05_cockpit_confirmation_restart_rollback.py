import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_cockpit_confirmation_restart_rollback import (
    BLOCKED_MARKER,
    CockpitConfirmationEngine,
    ConfirmationRefused,
    handoff_from_chat,
    register_handoff,
)


def make_action(calls, fail=False):
    def action(state, payload):
        calls.append(payload)
        if fail:
            raise RuntimeError("downstream cockpit failure")
        new_state = dict(state)
        new_state["applied"] = new_state.get("applied", 0) + 1
        new_state["message"] = payload.get("message")
        return new_state

    return action


class TestNominal(unittest.TestCase):
    def test_handoff_confirm_restart_replay_no_duplicate(self):
        calls = []
        engine = CockpitConfirmationEngine(make_action(calls), {"applied": 0})
        env = handoff_from_chat("Arm shields", "cid-1", expires_at=100, now=10)
        register_handoff(engine, env, now=10)
        first = engine.confirm("cid-1", now=20)
        self.assertEqual(first["status"], "applied")
        self.assertEqual(engine.state["applied"], 1)
        # restart: rebuild engine from snapshot
        snap = engine.snapshot()
        restarted = CockpitConfirmationEngine.restore(make_action(calls), snap)
        replay = restarted.confirm("cid-1", now=30)
        self.assertEqual(replay, first)
        self.assertEqual(len(calls), 1)
        self.assertEqual(restarted.state["applied"], 1)

    def test_rollback_restores_state_and_emits_receipt(self):
        calls = []
        engine = CockpitConfirmationEngine(make_action(calls, fail=True), {"applied": 0})
        engine.register("cid-2", {"message": "deploy"}, expires_at=100, now=0)
        receipt = engine.confirm("cid-2", now=5)
        self.assertEqual(receipt["status"], "rolled_back")
        self.assertEqual(engine.state, {"applied": 0})
        self.assertIn("downstream cockpit failure", receipt["error"])
        self.assertEqual(len(calls), 1)


class TestBoundaryNegative(unittest.TestCase):
    def test_expired_refused_without_mutation(self):
        calls = []
        engine = CockpitConfirmationEngine(make_action(calls), {"applied": 0})
        engine.register("cid-3", {"message": "x"}, expires_at=50, now=0)
        with self.assertRaises(ConfirmationRefused):
            engine.confirm("cid-3", now=50)
        self.assertEqual(engine.state, {"applied": 0})
        self.assertEqual(calls, [])

    def test_expired_at_registration_refused(self):
        with self.assertRaises(ConfirmationRefused):
            handoff_from_chat("x", "cid-x", expires_at=10, now=10)
        engine = CockpitConfirmationEngine(make_action([]), {})
        with self.assertRaises(ConfirmationRefused):
            engine.register("cid-y", {}, expires_at=10, now=10)

    def test_mismatched_payload_and_unknown_id_refused(self):
        calls = []
        engine = CockpitConfirmationEngine(make_action(calls), {"applied": 0})
        engine.register("cid-4", {"message": "right"}, expires_at=100, now=0)
        with self.assertRaises(ConfirmationRefused):
            engine.confirm("cid-4", now=5, payload={"message": "wrong"})
        with self.assertRaises(ConfirmationRefused):
            engine.confirm("missing", now=5)
        self.assertEqual(engine.state, {"applied": 0})
        self.assertEqual(calls, [])
        self.assertEqual(engine.confirm("cid-4", now=6)["status"], "applied")

    def test_partial_rollback_failure_sets_marker_and_blocks(self):
        calls = []
        engine = CockpitConfirmationEngine(
            make_action(calls, fail=True),
            {"applied": 0},
            rollback_hook=lambda s: {"applied": -1},  # mismatched rollback state
        )
        engine.register("cid-5", {"message": "go"}, expires_at=100, now=0)
        receipt = engine.confirm("cid-5", now=5)
        self.assertEqual(receipt["status"], "rollback_failed")
        self.assertEqual(engine.recovery_marker, BLOCKED_MARKER)
        self.assertEqual(receipt["recovery_marker"], BLOCKED_MARKER)
        with self.assertRaises(ConfirmationRefused):
            engine.register("cid-6", {"message": "again"}, expires_at=200, now=0)
        with self.assertRaises(ConfirmationRefused):
            engine.confirm("cid-6", now=6)

    def test_handoff_register_idempotent_after_receipt(self):
        calls = []
        engine = CockpitConfirmationEngine(make_action(calls), {})
        env = handoff_from_chat("m", "cid-7", expires_at=100, now=0)
        register_handoff(engine, env, now=0)
        engine.confirm("cid-7", now=1)
        self.assertEqual(register_handoff(engine, env, now=2), "cid-7")
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
