"""Tests for M05 mobile Safari confirm/resume interrupt handler."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_mobile_safari_confirm_resume_interrupt import (
    ConfirmStateMachine,
    MobileConfirmBridge,
    DuplicateConfirmError,
    InterruptedConfirmError,
)


class TestNominalResume(unittest.TestCase):
    def setUp(self):
        self.sm = ConfirmStateMachine()

    def test_full_lifecycle(self):
        token = self.sm.initiate("action-42")
        self.assertEqual(self.sm.state, ConfirmStateMachine.PENDING)
        self.sm.interrupt()
        self.assertEqual(self.sm.state, ConfirmStateMachine.INTERRUPTED)
        new_token = self.sm.reload()
        self.assertIsNotNone(new_token)
        self.sm.acknowledge(new_token)
        self.assertEqual(self.sm.state, ConfirmStateMachine.CONFIRMED)
        self.assertTrue(self.sm.confirm(new_token))
        self.assertEqual(self.sm.state, ConfirmStateMachine.COMMITTED)
        self.assertEqual(self.sm.commit_count, 1)

    def test_action_id_preserved_across_interrupt(self):
        self.sm.initiate("persist-me")
        self.sm.interrupt()
        self.sm.reload()
        self.assertEqual(self.sm.action_id, "persist-me")

    def test_reload_invalidates_old_token(self):
        old = self.sm.initiate("rot")
        self.sm.interrupt()
        new = self.sm.reload()
        self.assertNotEqual(old, new)
        with self.assertRaises(InterruptedConfirmError):
            self.sm.acknowledge(old)
        self.sm.acknowledge(new)
        self.assertEqual(self.sm.state, ConfirmStateMachine.CONFIRMED)


class TestNegativeNoAutoSubmit(unittest.TestCase):
    def test_reload_does_not_commit(self):
        sm = ConfirmStateMachine()
        sm.initiate("x")
        sm.interrupt()
        sm.reload()
        self.assertEqual(sm.state, ConfirmStateMachine.INTERRUPTED)
        self.assertEqual(sm.commit_count, 0)

    def test_confirm_without_ack_rejected(self):
        sm = ConfirmStateMachine()
        tok = sm.initiate("y")
        sm.interrupt()
        tok2 = sm.reload()
        with self.assertRaises(InterruptedConfirmError):
            sm.confirm(tok2)
        self.assertEqual(sm.commit_count, 0)

    def test_interrupt_from_idle_rejected(self):
        with self.assertRaises(InterruptedConfirmError):
            ConfirmStateMachine().interrupt()


class TestNegativeDuplicateTap(unittest.TestCase):
    def test_double_acknowledge_raises_duplicate_error(self):
        sm = ConfirmStateMachine()
        token = sm.initiate("dup2")
        sm.acknowledge(token)
        with self.assertRaises(DuplicateConfirmError):
            sm.acknowledge(token)

    def test_second_confirm_raises(self):
        sm = ConfirmStateMachine()
        token = sm.initiate("dup")
        sm.acknowledge(token)
        sm.confirm(token)
        with self.assertRaises(DuplicateConfirmError):
            sm.confirm(token)
        self.assertEqual(sm.commit_count, 1)

    def test_ack_after_commit_raises_duplicate(self):
        sm = ConfirmStateMachine()
        token = sm.initiate("dup3")
        sm.acknowledge(token)
        sm.confirm(token)
        with self.assertRaises(DuplicateConfirmError):
            sm.acknowledge(token)


class TestMobileBridgeIntegration(unittest.TestCase):
    """Simulates real Safari/iPhone viewport flow via JS bridge."""

    def setUp(self):
        self.bridge = MobileConfirmBridge()

    def test_safari_interrupt_resume_flow(self):
        token = self.bridge.js_post_message({"action_id": "chat-send-7"})
        self.assertEqual(self.bridge.state, ConfirmStateMachine.PENDING)
        self.bridge.handle_safari_interruption()
        new_token = self.bridge.handle_page_reload()
        self.assertIsNotNone(new_token)
        self.assertEqual(self.bridge.commit_count, 0)
        self.bridge.handle_user_tap(new_token)
        self.bridge.handle_confirm(new_token)
        self.assertEqual(self.bridge.commit_count, 1)
        self.assertEqual(self.bridge.state, ConfirmStateMachine.COMMITTED)

    def test_reload_without_tap_does_not_commit(self):
        self.bridge.js_post_message({"action_id": "a"})
        self.bridge.handle_safari_interruption()
        self.bridge.handle_page_reload()
        self.assertEqual(self.bridge.commit_count, 0)
        self.assertEqual(self.bridge.state, ConfirmStateMachine.INTERRUPTED)

    def test_bridge_missing_action_id_raises(self):
        with self.assertRaises(InterruptedConfirmError):
            self.bridge.js_post_message({})

    def test_bridge_non_mapping_payload_raises(self):
        with self.assertRaises(InterruptedConfirmError):
            self.bridge.js_post_message("not-a-dict")

    def test_bridge_duplicate_tap_raises_duplicate(self):
        token = self.bridge.js_post_message({"action_id": "b"})
        self.bridge.handle_user_tap(token)
        with self.assertRaises(DuplicateConfirmError):
            self.bridge.handle_user_tap(token)

    def test_bridge_duplicate_confirm_no_double_commit(self):
        token = self.bridge.js_post_message({"action_id": "b2"})
        self.bridge.handle_user_tap(token)
        self.bridge.handle_confirm(token)
        with self.assertRaises(DuplicateConfirmError):
            self.bridge.handle_confirm(token)
        self.assertEqual(self.bridge.commit_count, 1)

    def test_get_pending_state_after_reload(self):
        self.bridge.js_post_message({"action_id": "c"})
        self.bridge.handle_safari_interruption()
        self.bridge.handle_page_reload()
        st = self.bridge.get_pending_state()
        self.assertEqual(st["action_id"], "c")
        self.assertEqual(st["viewport"], "safari-iphone")
        self.assertEqual(st["state"], ConfirmStateMachine.INTERRUPTED)
        self.assertEqual(st["commit_count"], 0)

    def test_get_pending_state_idle_is_none(self):
        self.assertIsNone(MobileConfirmBridge().get_pending_state())


if __name__ == "__main__":
    unittest.main()
