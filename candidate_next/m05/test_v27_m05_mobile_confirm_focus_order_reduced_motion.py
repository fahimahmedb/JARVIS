"""Tests for M05 mobile confirm focus order and reduced-motion receipt."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_mobile_confirm_focus_order_reduced_motion import (
    ConfirmationReceipt,
    ConfirmJourney,
    FocusableControl,
    MediaQueryEnvironment,
    MobileConfirmDialog,
    run_confirmation,
)


def _ctrl(cid, belongs_to="modal-confirm"):
    return FocusableControl(control_id=cid, belongs_to=belongs_to)


class TestNominal(unittest.TestCase):
    def test_success_with_reduced_motion_honored(self):
        r = run_confirmation(
            modal_id="modal-confirm",
            controls=[_ctrl("heading"), _ctrl("confirm"), _ctrl("cancel")],
            focus_order=["heading", "confirm", "cancel"],
            mq_env=MediaQueryEnvironment(prefers_reduced_motion=True),
            animations_used=False,
        )
        self.assertTrue(r.is_success)
        self.assertEqual(r.focus_order, ["heading", "confirm", "cancel"])
        self.assertTrue(r.reduced_motion)
        self.assertEqual(r.reduced_motion_source, "media-query")
        self.assertIsNone(r.boundary_reason)

    def test_success_without_reduced_motion(self):
        r = run_confirmation(
            modal_id="modal-confirm",
            controls=[_ctrl("input"), _ctrl("submit"), _ctrl("cancel")],
            focus_order=["input", "submit", "cancel"],
            mq_env=MediaQueryEnvironment(prefers_reduced_motion=False),
            animations_used=True,
        )
        self.assertTrue(r.is_success)
        self.assertFalse(r.reduced_motion)

    def test_success_no_reduced_motion_no_animations(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m"), _ctrl("ok", "m")],
            focus_order=["ok", "cancel"],
            mq_env=MediaQueryEnvironment(prefers_reduced_motion=False),
            animations_used=False,
        )
        self.assertTrue(r.is_success)

    def test_cancel_present_in_focus_order(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m"), _ctrl("ok", "m")],
            focus_order=["ok", "cancel"],
            mq_env=MediaQueryEnvironment(True), animations_used=False,
        )
        self.assertIn("cancel", r.focus_order)

    def test_receipt_modal_id_recorded(self):
        r = run_confirmation(
            modal_id="my-modal",
            controls=[_ctrl("cancel", "my-modal"), _ctrl("ok", "my-modal")],
            focus_order=["ok", "cancel"],
            mq_env=MediaQueryEnvironment(True), animations_used=False,
        )
        self.assertEqual(r.modal_id, "my-modal")


class TestBoundary(unittest.TestCase):
    def test_empty_focus_order_skips_cancel(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m")],
            focus_order=[], mq_env=MediaQueryEnvironment(True),
        )
        self.assertEqual(r.boundary_reason, "focus_order_skips_cancel")

    def test_reduced_motion_ignored_when_animations_used(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m"), _ctrl("ok", "m")],
            focus_order=["ok", "cancel"],
            mq_env=MediaQueryEnvironment(prefers_reduced_motion=True),
            animations_used=True,
        )
        self.assertFalse(r.is_success)
        self.assertEqual(r.boundary_reason, "reduced_motion_ignored")

    def test_no_failure_when_no_reduced_motion_and_animations(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m"), _ctrl("ok", "m")],
            focus_order=["ok", "cancel"],
            mq_env=MediaQueryEnvironment(prefers_reduced_motion=False),
            animations_used=True,
        )
        self.assertTrue(r.is_success)

    def test_unregistered_control_escapes(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m")],
            focus_order=["cancel", "rogue"],
            mq_env=MediaQueryEnvironment(True),
        )
        self.assertEqual(r.boundary_reason, "focus_escapes_modal")

    def test_control_in_wrong_modal(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m"), _ctrl("ghost", "other")],
            focus_order=["ghost", "cancel"],
            mq_env=MediaQueryEnvironment(True),
        )
        self.assertEqual(r.boundary_reason, "focus_escapes_modal")


class TestNegative(unittest.TestCase):
    def test_cancel_missing(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("ok", "m")],
            focus_order=["ok"], mq_env=MediaQueryEnvironment(True),
        )
        self.assertEqual(r.status, "refused")
        self.assertEqual(r.boundary_reason, "focus_order_skips_cancel")

    def test_media_query_from_string_reduce(self):
        mq = MediaQueryEnvironment.from_string("reduce")
        self.assertTrue(mq.prefers_reduced_motion)

    def test_media_query_from_string_no_preference(self):
        mq = MediaQueryEnvironment.from_string("no-preference")
        self.assertFalse(mq.prefers_reduced_motion)

    def test_invalid_media_query_string(self):
        with self.assertRaises(ValueError):
            MediaQueryEnvironment.from_string("bogus")

    def test_empty_modal_id_raises(self):
        with self.assertRaises(ValueError):
            MobileConfirmDialog(modal_id="", controls=[])

    def test_receipt_defaults_not_success(self):
        r = ConfirmationReceipt()
        self.assertFalse(r.is_success)

    def test_scope_is_not_tautological(self):
        dialog = MobileConfirmDialog(modal_id="A", controls=[_ctrl("x", "B")])
        self.assertTrue(dialog.contains_control("x"))
        self.assertFalse(dialog.is_within_scope("x"))

    def test_focus_escape_takes_precedence_over_motion(self):
        r = run_confirmation(
            modal_id="m", controls=[_ctrl("cancel", "m"), _ctrl("ok", "m")],
            focus_order=["ok", "cancel", "outside"],
            mq_env=MediaQueryEnvironment(True), animations_used=True,
        )
        self.assertEqual(r.boundary_reason, "focus_escapes_modal")


if __name__ == "__main__":
    unittest.main()
