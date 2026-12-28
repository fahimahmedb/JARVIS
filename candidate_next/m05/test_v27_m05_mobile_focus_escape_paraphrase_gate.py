"""Tests for M05 mobile focus escape paraphrase calibration gate."""
import sys
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest
import time
from unittest.mock import patch
from v27_m05_mobile_focus_escape_paraphrase_gate import (
    MobileFocusEscapeGate, ParaphraseCalibrator, FocusControl, detect_cancel_paraphrase,
)


class TestPositiveNominal(unittest.TestCase):
    def setUp(self):
        self.gate = MobileFocusEscapeGate()
        self.invoker = FocusControl(control_id="btn_confirm", role="button", label="Confirm")

    def test_cancel_paraphrase_returns_focus(self):
        self.gate.open_confirm_sheet(self.invoker, scope="delete_account")
        self.assertTrue(self.gate.is_focus_trapped())
        self.gate.handle_cancel_paraphrase("please cancel this")
        self.assertFalse(self.gate.is_focus_trapped())
        self.assertTrue(self.gate.focus_returned_to_invoker())

    def test_escape_gesture_returns_focus(self):
        self.gate.open_confirm_sheet(self.invoker, scope="order_review")
        self.gate.handle_escape_gesture()
        self.assertFalse(self.gate.is_focus_trapped())
        self.assertEqual(self.gate.state.current_focus, "btn_confirm")

    def test_announcement_names_scope_and_timeout(self):
        self.gate.open_confirm_sheet(self.invoker, scope="payment", timeout_ms=5000)
        ann = self.gate.state.active_announcement
        self.assertIn("payment", ann.text)
        self.assertIn("5000", ann.text)

    def test_calibration_baseline_5_of_5(self):
        cal = ParaphraseCalibrator()
        phrases = ["cancel", "go back", "never mind", "no", "close"]
        for p in phrases:
            g = MobileFocusEscapeGate()
            cal.test_phrase(g, p, self.invoker)
        self.assertTrue(cal.baseline_met)
        self.assertEqual(cal.pass_rate, 1.0)

    def test_no_stale_announcement_after_close(self):
        self.gate.open_confirm_sheet(self.invoker, scope="x")
        self.gate.handle_cancel_paraphrase("cancel")
        self.assertFalse(self.gate.has_stale_announcement())

    def test_fresh_active_announcement_not_stale(self):
        self.gate.open_confirm_sheet(self.invoker, scope="live", timeout_ms=9999)
        self.assertFalse(self.gate.has_stale_announcement())


class TestBoundary(unittest.TestCase):
    def setUp(self):
        self.gate = MobileFocusEscapeGate()
        self.invoker = FocusControl(control_id="btn_save")

    def test_timeout_clears_announcement(self):
        self.gate.open_confirm_sheet(self.invoker, scope="edit")
        self.gate.handle_timeout()
        self.assertFalse(self.gate.has_stale_announcement())
        self.assertFalse(self.gate.is_focus_trapped())

    def test_scope_revoke_clears_announcement(self):
        self.gate.open_confirm_sheet(self.invoker, scope="edit")
        self.gate.revoke_scope()
        self.assertFalse(self.gate.has_stale_announcement())

    def test_no_sheet_open_cancel_is_noop(self):
        self.assertFalse(self.gate.handle_cancel_paraphrase("cancel"))
        self.assertFalse(self.gate.handle_escape_gesture())

    def test_calibration_below_threshold(self):
        cal = ParaphraseCalibrator()
        g = MobileFocusEscapeGate()
        cal.test_phrase(g, "cancel", self.invoker)
        self.assertFalse(cal.baseline_met)

    def test_calibration_6_of_6_not_baseline(self):
        cal = ParaphraseCalibrator()
        phrases = ["cancel", "go back", "never mind", "no", "close", "undo"]
        for p in phrases:
            g = MobileFocusEscapeGate()
            cal.test_phrase(g, p, self.invoker)
        self.assertFalse(cal.baseline_met)

    def test_reopen_closes_previous_cleanly(self):
        inv2 = FocusControl(control_id="btn_other")
        self.gate.open_confirm_sheet(self.invoker, scope="first")
        self.gate.open_confirm_sheet(inv2, scope="second")
        self.assertEqual(self.gate.state.sheet_scope, "second")
        self.assertIn("close:reopen_override", self.gate.state.events)
        self.assertEqual(self.gate.state.invoker.control_id, "btn_other")

    def test_timeout_elapsed_makes_announcement_stale(self):
        self.gate.open_confirm_sheet(self.invoker, scope="slow", timeout_ms=1)
        time.sleep(0.01)
        self.assertTrue(self.gate.has_stale_announcement())


class TestNegative(unittest.TestCase):
    def setUp(self):
        self.gate = MobileFocusEscapeGate()
        self.invoker = FocusControl(control_id="btn_send")

    def test_non_paraphrase_does_not_escape(self):
        self.gate.open_confirm_sheet(self.invoker, scope="send")
        self.assertFalse(self.gate.handle_cancel_paraphrase("yes confirm send"))
        self.assertTrue(self.gate.is_focus_trapped())

    def test_stale_announcement_if_not_closed(self):
        self.gate.open_confirm_sheet(self.invoker, scope="stale_test")
        self.gate.state.sheet_open = False
        self.gate.state.active_announcement.active = True
        self.assertTrue(self.gate.has_stale_announcement())

    def test_calibration_with_non_cancel_phrase_fails(self):
        cal = ParaphraseCalibrator()
        g = MobileFocusEscapeGate()
        result = cal.test_phrase(g, "hello world", self.invoker)
        self.assertFalse(result)
        self.assertTrue(g.is_focus_trapped())

    def test_focus_wrong_target_when_invoker_none(self):
        gate = MobileFocusEscapeGate()
        gate.state.sheet_open = True
        gate.state.invoker = None
        gate._close_sheet("test")
        self.assertEqual(gate.state.current_focus, "main")
        self.assertFalse(gate.focus_returned_to_invoker())

    def test_calibration_4_passes_5_total_not_baseline(self):
        cal = ParaphraseCalibrator()
        for p in ["cancel", "go back", "never mind", "no"]:
            g = MobileFocusEscapeGate()
            cal.test_phrase(g, p, self.invoker)
        g = MobileFocusEscapeGate()
        cal.test_phrase(g, "invalid phrase", self.invoker)
        self.assertEqual(cal.total, 5)
        self.assertEqual(cal.passes, 4)
        self.assertFalse(cal.baseline_met)


if __name__ == "__main__":
    unittest.main()
