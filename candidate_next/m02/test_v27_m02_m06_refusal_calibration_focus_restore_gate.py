import pathlib
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m06_refusal_calibration_focus_restore_gate import (
    RefusalCalibrationFocusRestoreGate, gate_confirm_refusal, is_refusal
)


class FakeFocusManager:
    def __init__(self, current="confirm"):
        self.current = current
        self.calls = []

    def get_focus(self):
        return self.current

    def set_focus(self, target):
        self.calls.append(target)
        self.current = target


class RefusalFocusRestoreTests(unittest.TestCase):
    def test_nominal_refusal_restores_safe_control_from_disabled_confirm(self):
        fm = FakeFocusManager("confirm")
        outcome = gate_confirm_refusal(
            {"refused": True, "focus_target": "confirm"},
            fm, available_controls={"safe_default", "cancel"}
        )
        self.assertTrue(outcome.refused)
        self.assertTrue(outcome.restored)
        self.assertEqual(fm.current, "safe_default")
        self.assertNotEqual(fm.current, "confirm")
        self.assertIsNone(outcome.confirm_receipt)

    def test_non_refusal_does_not_move_or_emit_receipt(self):
        fm = FakeFocusManager("name_field")
        outcome = gate_confirm_refusal({"status": "accepted"}, fm)
        self.assertFalse(outcome.refused)
        self.assertEqual(fm.current, "name_field")
        self.assertEqual(fm.calls, [])
        self.assertIsNone(outcome.confirm_receipt)

    def test_ambiguous_focus_target_uses_safe_default_not_confirm(self):
        fm = FakeFocusManager("confirm")
        for ambiguous in (["confirm", "cancel"], ("confirm",), {"confirm", "cancel"}):
            result = SimpleNamespace(decision="refused", safe_focus_target=ambiguous)
            outcome = gate_confirm_refusal(result, fm, available_controls={"safe_default", "confirm"})
            self.assertEqual(fm.current, "safe_default")
            self.assertEqual(outcome.reason, "ambiguous_target_safe_default")
            self.assertNotEqual(fm.current, "confirm")

    def test_requested_confirm_is_never_selected(self):
        fm = FakeFocusManager("confirm")
        outcome = gate_confirm_refusal(
            {"refused": True, "focus_target": "confirm"},
            fm, available_controls={"safe_default", "confirm"}
        )
        self.assertEqual(fm.current, "safe_default")
        self.assertNotIn("confirm", fm.calls)
        self.assertTrue(outcome.restored)

    def test_repeated_refusal_does_not_trap_or_emit_confirm_receipt(self):
        fm = FakeFocusManager("confirm")
        first = gate_confirm_refusal(
            {"refused": True}, fm, available_controls={"safe_default", "back"}
        )
        second = gate_confirm_refusal(
            {"refused": True, "safe_focus_target": "back"},
            fm, available_controls={"safe_default", "back"}
        )
        third = gate_confirm_refusal(
            {"refused": True, "safe_focus_target": ["back", "confirm"]},
            fm, available_controls={"safe_default", "back"}
        )
        self.assertEqual([first.target, second.target, third.target],
                         ["safe_default", "back", "safe_default"])
        self.assertEqual(fm.current, "safe_default")
        self.assertTrue(all(o.confirm_receipt is None for o in (first, second, third)))

    def test_unavailable_safe_default_does_not_move_to_confirm(self):
        fm = FakeFocusManager("field")
        outcome = gate_confirm_refusal(
            {"refused": True, "focus_target": "confirm"},
            fm, available_controls={"confirm"}
        )
        self.assertFalse(outcome.restored)
        self.assertEqual(fm.current, "field")
        self.assertEqual(outcome.reason, "safe_control_unavailable")
        self.assertEqual(fm.calls, [])

    def test_availability_introspection_and_mapping_aliases(self):
        class Introspective(FakeFocusManager):
            def __init__(self):
                super().__init__("confirm")
                self.disabled = {"confirm", "broken"}

            def is_enabled(self, control):
                return control not in self.disabled
        fm = Introspective()
        self.assertTrue(is_refusal({"calibration": "REFUSAL"}))
        outcome = gate_confirm_refusal({"refused": True, "safe_focus_target": "broken"}, fm)
        self.assertEqual(fm.current, "safe_default")
        self.assertEqual(outcome.target, "safe_default")
        self.assertTrue(outcome.restored)

    def test_negative_configuration_and_missing_setter(self):
        with self.assertRaises(ValueError):
            RefusalCalibrationFocusRestoreGate(FakeFocusManager(), "confirm", "confirm")
        with self.assertRaises(ValueError):
            RefusalCalibrationFocusRestoreGate(FakeFocusManager(), " ", "confirm")
        fm = SimpleNamespace(get_focus=lambda: "confirm")
        outcome = gate_confirm_refusal({"refused": True}, fm)
        self.assertFalse(outcome.restored)
        self.assertEqual(outcome.reason, "focus_manager_unsupported")
        self.assertIsNone(outcome.confirm_receipt)


if __name__ == "__main__":
    unittest.main()
