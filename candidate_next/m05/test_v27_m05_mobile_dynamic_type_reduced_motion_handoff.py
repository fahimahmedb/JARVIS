import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_mobile_dynamic_type_reduced_motion_handoff import (
    BypassError,
    ConfirmSurface,
    ConversationConfirmCaller,
    HandoffError,
    emit_confirm_handoff,
    run_confirm_journey,
)


class M05HandoffTests(unittest.TestCase):
    def setUp(self):
        self.surface = ConfirmSurface(
            "mobile-confirm", frozenset({"confirm-button", "cancel-button"})
        )
        self.seen = []

    def caller(self, surface=None):
        return ConversationConfirmCaller(surface or self.surface, self.seen.append)

    def test_real_caller_emits_one_complete_handoff(self):
        result = self.caller().confirm(
            label=" Send message ",
            focus_target="confirm-button",
            dynamic_type_scale=100,
            reduced_motion=False,
        )
        self.assertEqual(len(self.seen), 1)
        self.assertIs(self.seen[0], result)
        self.assertEqual(result.label, "Send message")
        self.assertEqual(result.focus_target, "confirm-button")
        self.assertEqual(result.dynamic_type_scale, 100)
        self.assertFalse(result.reduced_motion)

    def test_200_percent_preserves_label_and_focus_with_reduced_motion(self):
        result = self.caller().confirm(
            label="Send message",
            focus_target="cancel-button",
            dynamic_type_scale=200,
            reduced_motion=True,
        )
        self.assertEqual(result.label, "Send message")
        self.assertEqual(result.focus_target, "cancel-button")
        self.assertEqual(result.dynamic_type_scale, 200)
        self.assertTrue(result.reduced_motion)
        self.assertEqual(len(self.seen), 1)

    def test_animation_required_accepts_explicit_reduced_motion(self):
        surface = ConfirmSurface("animated", {"confirm-button"}, animation_required=True)
        result = self.caller(surface).confirm(
            label="Confirm",
            focus_target="confirm-button",
            dynamic_type_scale=175,
            reduced_motion=True,
        )
        self.assertTrue(result.reduced_motion)
        self.assertEqual(result.dynamic_type_scale, 175)

    def test_rejects_empty_and_whitespace_label(self):
        for label in ("", "   ", None):
            self.seen.clear()
            with self.assertRaises(HandoffError):
                self.caller().confirm(
                    label=label, focus_target="confirm-button", reduced_motion=False
                )
            self.assertEqual(self.seen, [])

    def test_rejects_focus_target_outside_confirm_surface(self):
        self.seen.clear()
        with self.assertRaises(HandoffError):
            self.caller().confirm(
                label="Confirm", focus_target="backdrop", reduced_motion=False
            )
        self.assertEqual(self.seen, [])

    def test_rejects_absent_reduced_motion_flag(self):
        self.seen.clear()
        with self.assertRaises(HandoffError):
            self.caller().confirm(label="Confirm", focus_target="confirm-button")
        self.assertEqual(self.seen, [])

    def test_rejects_animation_required_without_reduced_motion(self):
        surface = ConfirmSurface("animated", {"confirm-button"}, animation_required=True)
        for value in (None, False):
            self.seen.clear()
            with self.assertRaises(HandoffError):
                self.caller(surface).confirm(
                    label="Confirm",
                    focus_target="confirm-button",
                    reduced_motion=value,
                )
            self.assertEqual(self.seen, [])

    def test_rejects_dynamic_type_scale_boundaries_and_types(self):
        for scale in (99, 201, 200.0, True, "200"):
            self.seen.clear()
            with self.assertRaises(HandoffError):
                self.caller().confirm(
                    label="Confirm",
                    focus_target="confirm-button",
                    dynamic_type_scale=scale,
                    reduced_motion=True,
                )
            self.assertEqual(self.seen, [])

    def test_rejects_direct_helper_bypassing_real_caller(self):
        self.seen.clear()
        with self.assertRaises(BypassError):
            emit_confirm_handoff(
                self.surface,
                "Confirm",
                "confirm-button",
                reduced_motion=True,
            )
        self.assertEqual(self.seen, [])

    def test_journey_rejects_non_callable_sink_and_invalid_surface(self):
        with self.assertRaises(HandoffError):
            run_confirm_journey(
                self.surface,
                None,
                label="Confirm",
                focus_target="confirm-button",
                reduced_motion=True,
            )
        with self.assertRaises(HandoffError):
            run_confirm_journey(
                None,
                self.seen.append,
                label="Confirm",
                focus_target="confirm-button",
                reduced_motion=True,
            )
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
