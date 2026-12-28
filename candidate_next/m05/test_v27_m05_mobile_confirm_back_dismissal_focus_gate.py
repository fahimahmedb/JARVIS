import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_mobile_confirm_back_dismissal_focus_gate import (
    MobileConfirmBackDismissalGate, BackDismissalState, BackDismissalError,
)
from v27_m05_cockpit_confirmation_turn_binding_gate import (
    build_action_request, confirm_for_request, check_binding, require_confirmation,
    require_action_request, ConfirmationBindingRefusal,
)

CID = "a" * 32
TID = "b" * 32
TRG = "c" * 32
AID = "d" * 32


class TestNominal(unittest.TestCase):
    def test_back_dismissal_cancels_pending_and_restores_focus(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello world")
        r = g.back_dismissal()
        self.assertEqual(r["action"], "dismiss")
        self.assertTrue(r["focus_restored"])
        self.assertIsNotNone(r["announcement"])
        self.assertEqual(g.state, BackDismissalState.DISMISSED)
        self.assertEqual(g.focus_target, TRG)

    def test_open_binds_real_request_via_cockpit_gate(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        req = g.open_confirmation("send_message", AID, "hello")
        self.assertEqual(req["conversation"], CID)
        self.assertEqual(req["turn"], TID)
        self.assertEqual(req["action_id"], AID)
        self.assertIn("paraphrase_sha256", req)

    def test_commit_seals_and_validates_binding(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        verdict = g.commit(AID)
        self.assertEqual(verdict["verdict"], "BOUND")
        self.assertEqual(g.state, BackDismissalState.COMMITTED)

    def test_announcement_emitted_exactly_once(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        g.back_dismissal()
        g.back_dismissal()
        g.back_dismissal()
        self.assertEqual(len(g.announcements), 1)

    def test_back_after_commit_is_noop(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        g.commit(AID)
        r = g.back_dismissal()
        self.assertEqual(r["action"], "noop")
        self.assertEqual(g.state, BackDismissalState.COMMITTED)

    def test_report_after_commit(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        g.commit(AID)
        r = g.report()
        self.assertTrue(r["has_request"])
        self.assertTrue(r["has_confirmation"])
        self.assertEqual(r["state"], "committed")


class TestBoundary(unittest.TestCase):
    def test_back_on_idle_raises(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        with self.assertRaises(BackDismissalError) as ctx:
            g.back_dismissal()
        self.assertEqual(ctx.exception.reason, "DISMISS_INVALID_STATE")

    def test_open_twice_raises(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        with self.assertRaises(BackDismissalError) as ctx:
            g.open_confirmation("send_message", AID, "hello")
        self.assertEqual(ctx.exception.reason, "OPEN_INVALID_STATE")

    def test_commit_without_open_raises(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        with self.assertRaises(BackDismissalError) as ctx:
            g.commit(AID)
        self.assertEqual(ctx.exception.reason, "COMMIT_INVALID_STATE")

    def test_focus_target_is_trigger_in_idle(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        self.assertEqual(g.focus_target, TRG)

    def test_focus_moves_to_none_on_open(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        self.assertIsNone(g.focus_target)


class TestAdversarial(unittest.TestCase):
    def test_invalid_id_rejected(self):
        with self.assertRaises(BackDismissalError) as ctx:
            MobileConfirmBackDismissalGate("bad", TID, TRG)
        self.assertEqual(ctx.exception.reason, "ID_INVALID")

    def test_non_hex_id_rejected(self):
        with self.assertRaises(BackDismissalError):
            MobileConfirmBackDismissalGate("z" * 32, TID, TRG)

    def test_repeated_back_no_focus_trap(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        g.back_dismissal()
        for _ in range(10):
            r = g.back_dismissal()
            self.assertEqual(r["action"], "noop")
        self.assertEqual(g.focus_target, TRG)
        self.assertEqual(len(g.announcements), 1)

    def test_back_after_commit_no_rollback(self):
        g = MobileConfirmBackDismissalGate(CID, TID, TRG)
        g.open_confirmation("send_message", AID, "hello")
        g.commit(AID)
        for _ in range(5):
            r = g.back_dismissal()
            self.assertEqual(r["action"], "noop")
        self.assertEqual(g.state, BackDismissalState.COMMITTED)

    def test_commit_with_tampered_request_refused(self):
        """Regression: cockpit gate refuses tampered paraphrase digest."""
        req = build_action_request("send_message", conversation=CID, turn=TID, action_id=AID, paraphrase="hi")
        req["paraphrase_sha256"] = "0" * 64
        with self.assertRaises(ConfirmationBindingRefusal):
            require_action_request(req)

    def test_cockpit_gate_still_works_standalone(self):
        """Non-regression: cockpit gate functions independently after wiring."""
        req = build_action_request("send_message", conversation=CID, turn=TID, action_id=AID, paraphrase="test")
        conf = confirm_for_request(req, AID)
        v = check_binding(req, conf)
        self.assertEqual(v["verdict"], "BOUND")
        require_confirmation(conf)


if __name__ == "__main__":
    unittest.main()
