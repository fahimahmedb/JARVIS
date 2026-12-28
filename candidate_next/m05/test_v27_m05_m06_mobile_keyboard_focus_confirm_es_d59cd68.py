import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_m06_mobile_keyboard_focus_confirm_es_d59cd68 import (
    FocusTargetError,
    MobileConfirmJourney,
    StaleConfirmToken,
    drive_mobile_journey,
)


class MobileKeyboardFocusConfirmTests(unittest.TestCase):
    def test_nominal_scan_focus_escape_restores_switch_without_dispatch(self):
        scan = {"query": "lights", "results": [{"id": "a"}, {"id": "b"}]}
        journey = MobileConfirmJourney(copy.deepcopy(scan), switch_id="scan-switch")
        self.assertEqual(journey.phase, "scanned")
        self.assertEqual(journey.aria_live, "Scan complete")

        token = journey.focus_confirm("confirm-action")
        self.assertEqual(journey.focus_id, "confirm-action")
        self.assertEqual(journey.accessible_focus_order(), ["scan-switch", "confirm-action"])
        self.assertIn("Escape", journey.aria_live)
        self.assertIn("Confirm", journey.aria_live)

        result = journey.press_escape(token)
        self.assertEqual(result["phase"], "cancelled")
        self.assertEqual(result["focus_id"], "scan-switch")
        self.assertEqual(result["focus_order"], ["scan-switch"])
        self.assertEqual(result["dispatch_count"], 0)
        self.assertEqual(result["scan_state"], scan)
        self.assertIn("scan-switch", result["aria_live"])

    def test_drive_helper_cancels_and_preserves_scan_state(self):
        scan = {"query": "", "results": []}
        result = drive_mobile_journey(scan, confirm_id="confirm-delete")
        self.assertEqual(result["dispatch_count"], 0)
        self.assertEqual(result["phase"], "cancelled")
        self.assertEqual(result["focus_id"], "scan-switch")
        self.assertEqual(result["scan_state"], scan)
        self.assertEqual(result["pending_token"], None)

    def test_confirm_dispatch_increments_once_and_returns_to_switch(self):
        journey = MobileConfirmJourney({"results": [1]})
        token = journey.focus_confirm()
        result = journey.confirm(token)
        self.assertEqual(result["dispatch_count"], 1)
        self.assertEqual(result["phase"], "dispatched")
        self.assertEqual(result["focus_id"], "scan-switch")
        self.assertEqual(result["scan_state"], {"results": [1]})

    def test_stale_confirm_token_refused_without_dispatch_or_scope_change(self):
        scan = {"scope": "read-only", "items": [1, 2]}
        journey = MobileConfirmJourney(scan)
        old_token = journey.focus_confirm("confirm-action")
        new_token = journey.focus_confirm("confirm-action")
        self.assertNotEqual(old_token, new_token)
        result_before = journey.snapshot()
        with self.assertRaises(StaleConfirmToken):
            journey.confirm(old_token)
        after = journey.snapshot()
        self.assertIn("Stale", after["error"])
        self.assertIn("Stale", after["aria_live"])
        for key in ("scan_state", "phase", "focus_id", "dispatch_count", "pending_token"):
            self.assertEqual(after[key], result_before[key])
        self.assertEqual(after["dispatch_count"], 0)
        self.assertEqual(after["scan_state"], scan)

    def test_escape_with_stale_token_refused_and_pending_preserved(self):
        journey = MobileConfirmJourney({"scope": "x"})
        journey.focus_confirm()
        pending = journey.pending_token
        with self.assertRaises(StaleConfirmToken):
            journey.press_escape("not-current")
        self.assertEqual(journey.phase, "confirm_focus")
        self.assertEqual(journey.pending_token, pending)
        self.assertEqual(journey.dispatch_count, 0)
        self.assertEqual(journey.scan_state, {"scope": "x"})
        self.assertTrue(journey.error)

    def test_missing_confirm_focus_target_refused_with_no_state_change(self):
        journey = MobileConfirmJourney({"scope": "keep"})
        before = journey.snapshot()
        with self.assertRaises(FocusTargetError):
            journey.focus_confirm("")
        after = journey.snapshot()
        self.assertIn("missing", after["error"].lower())
        for key in ("scan_state", "phase", "focus_id", "pending_token", "dispatch_count"):
            self.assertEqual(after[key], before[key])

    def test_missing_escape_return_focus_refused_and_pending_preserved(self):
        journey = MobileConfirmJourney({"scope": "keep"}, switch_id="")
        token = journey.focus_confirm("confirm-action")
        with self.assertRaises(FocusTargetError):
            journey.press_escape(token, return_focus="")
        self.assertEqual(journey.phase, "confirm_focus")
        self.assertEqual(journey.pending_token, token)
        self.assertEqual(journey.dispatch_count, 0)
        self.assertEqual(journey.scan_state, {"scope": "keep"})
        self.assertIn("Return focus target is missing", journey.aria_live)

    def test_escape_without_pending_confirm_is_refused(self):
        journey = MobileConfirmJourney({"scope": "s"})
        with self.assertRaises(StaleConfirmToken):
            journey.press_escape()
        self.assertEqual(journey.phase, "scanned")
        self.assertEqual(journey.dispatch_count, 0)
        self.assertTrue(journey.error)

    def test_scan_state_mutation_is_isolated_from_caller_input(self):
        external = {"results": ["a"]}
        journey = MobileConfirmJourney(external)
        external["results"].append("b")
        journey.scan_state["results"].append("c")
        self.assertEqual(journey.scan_state, {"results": ["a"]})
        self.assertEqual(external, {"results": ["a", "b"]})

    def test_boundary_empty_scan_state_supported(self):
        journey = MobileConfirmJourney({}, switch_id="switch")
        token = journey.focus_confirm("confirm")
        result = journey.press_escape(token)
        self.assertEqual(result["scan_state"], {})
        self.assertEqual(result["dispatch_count"], 0)
        self.assertEqual(result["focus_id"], "switch")


if __name__ == "__main__":
    unittest.main()
