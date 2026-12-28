import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_mobile_back_dismiss_focus_return_gate import (
    BackDismissGate, BackDismissRefusal, gate_back_dismiss, ConfirmationSheetState,
)

BACK_EVENT = {"gesture": "system_back"}

class TestNominal(unittest.TestCase):
    def test_back_dismisses_and_returns_focus(self):
        g = BackDismissGate()
        g.open_confirmation("t1", "btn_confirm", "a1")
        r = g.handle_back()
        self.assertIsNotNone(r)
        self.assertTrue(r["dismissed"])
        self.assertFalse(r["confirmed"])
        self.assertFalse(r["pending"])
        self.assertEqual(r["turn_id"], "t1")
        self.assertEqual(g.focus_target, "btn_confirm")

    def test_pending_set_false(self):
        g = BackDismissGate()
        g.open_confirmation("t2", "btn_x", "a2")
        g.handle_back()
        self.assertIsNone(g.active_sheet)

    def test_exactly_one_receipt(self):
        g = BackDismissGate()
        g.open_confirmation("t3", "btn_y", "a3")
        g.handle_back()
        self.assertEqual(len(g.receipts), 1)

    def test_receipt_sha_present(self):
        g = BackDismissGate()
        g.open_confirmation("t4", "btn_z", "a4")
        r = g.handle_back()
        self.assertIn("receipt_sha256", r)
        self.assertEqual(len(r["receipt_sha256"]), 64)

    def test_convenience_entry(self):
        g = BackDismissGate()
        g.open_confirmation("t5", "btn_w", "a5")
        r = gate_back_dismiss(g, BACK_EVENT)
        self.assertIsNotNone(r)
        self.assertEqual(g.focus_target, "btn_w")


class TestBoundary(unittest.TestCase):
    def test_reopen_after_dismiss(self):
        g = BackDismissGate()
        g.open_confirmation("t1", "btn1", "a1")
        g.handle_back()
        g.open_confirmation("t2", "btn2", "a2")
        r = g.handle_back()
        self.assertEqual(len(g.receipts), 2)
        self.assertEqual(r["turn_id"], "t2")

    def test_non_back_ignored(self):
        g = BackDismissGate()
        g.open_confirmation("t1", "btn1", "a1")
        r = g.handle_back_with_event({"gesture": "swipe"})
        self.assertIsNone(r)
        self.assertTrue(g.active_sheet.pending)

    def test_multiple_backs_no_double_receipt(self):
        g = BackDismissGate()
        g.open_confirmation("t1", "btn1", "a1")
        g.handle_back()
        r2 = g.handle_back()
        self.assertIsNone(r2)
        self.assertEqual(len(g.receipts), 1)


class TestNegative(unittest.TestCase):
    def test_no_sheet_noop(self):
        g = BackDismissGate()
        r = g.handle_back()
        self.assertIsNone(r)
        self.assertEqual(len(g.receipts), 0)
        self.assertIsNone(g.focus_target)

    def test_no_sheet_back_event(self):
        g = BackDismissGate()
        r = g.handle_back_with_event(BACK_EVENT)
        self.assertIsNone(r)
        self.assertEqual(g.focus_target, None)

    def test_invalid_turn_id(self):
        g = BackDismissGate()
        with self.assertRaises(BackDismissRefusal) as ctx:
            g.open_confirmation("", "btn", "a")
        self.assertEqual(ctx.exception.reason, "INVALID_TURN_ID")

    def test_invalid_trigger_id(self):
        g = BackDismissGate()
        with self.assertRaises(BackDismissRefusal):
            g.open_confirmation("t", "", "a")

    def test_event_not_mapping(self):
        g = BackDismissGate()
        g.open_confirmation("t", "b", "a")
        with self.assertRaises(BackDismissRefusal):
            g.handle_back_with_event("not_a_mapping")

    def test_back_does_not_confirm(self):
        g = BackDismissGate()
        g.open_confirmation("t", "b", "a")
        r = g.handle_back()
        self.assertFalse(r["confirmed"])

    def test_reset_clears_state(self):
        g = BackDismissGate()
        g.open_confirmation("t", "b", "a")
        g.reset()
        self.assertIsNone(g.active_sheet)
        self.assertEqual(len(g.receipts), 0)


if __name__ == "__main__":
    unittest.main()
