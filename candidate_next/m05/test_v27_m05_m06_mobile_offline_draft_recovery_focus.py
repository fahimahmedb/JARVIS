import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_m06_mobile_offline_draft_recovery_focus import (
    Announcement,
    CONFIRM_FOCUS_TARGET,
    DraftRecoveryController,
    LIVE_REGION,
    OfflineDraft,
)


class RecoveryFocusTests(unittest.TestCase):
    def make_controller(self, events, delivered=True, restored=True):
        def announce(text, *, live_region):
            events.append(("announce", text, live_region))
            if isinstance(delivered, Exception):
                raise delivered
            return delivered

        def restore(text):
            events.append(("restore", text))
            return restored

        def focus():
            events.append(("focus",))

        def enable(value):
            events.append(("enable", value))

        return DraftRecoveryController(announce, restore, focus, enable)

    def test_nominal_restore_announces_then_focuses_confirm(self):
        events = []
        controller = self.make_controller(events)
        receipt = controller.recover(
            OfflineDraft("session-1", "unsent message"), "session-1"
        )
        self.assertTrue(receipt.ok)
        self.assertFalse(receipt.negative)
        self.assertTrue(receipt.announced)
        self.assertEqual(receipt.focus_target, CONFIRM_FOCUS_TARGET)
        self.assertTrue(receipt.confirm_enabled)
        self.assertEqual(events[0], ("restore", "unsent message"))
        self.assertEqual(
            events[1],
            ("announce", "Offline draft restored: unsent message", LIVE_REGION),
        )
        self.assertEqual(events[2:], [("focus",), ("enable", True)])
        self.assertEqual(controller.receipts, [receipt])

    def test_announcement_dataclass_marks_delivery(self):
        events = []
        controller = self.make_controller(
            events, delivered=Announcement(True, live_region="assertive")
        )
        receipt = controller.recover(OfflineDraft("s", "x"), "s")
        self.assertTrue(receipt.ok)
        self.assertEqual(events[-2:], [("focus",), ("enable", True)])

    def test_stale_draft_is_rejected_without_effects_or_negative_confirmation(self):
        events = []
        controller = self.make_controller(events)
        receipt = controller.recover(OfflineDraft("old-session", "x"), "new-session")
        self.assertEqual(receipt.status, "rejected_stale")
        self.assertTrue(receipt.negative)
        self.assertFalse(receipt.confirm_enabled)
        self.assertEqual(events, [])
        self.assertEqual(controller.receipts, [receipt])

    def test_missing_current_session_is_stale_boundary(self):
        events = []
        controller = self.make_controller(events)
        receipt = controller.recover(OfflineDraft("s", "x"), "")
        self.assertEqual(receipt.status, "rejected_stale")
        self.assertEqual(events, [])

    def test_not_offline_and_whitespace_drafts_are_rejected_without_effects(self):
        events = []
        controller = self.make_controller(events)
        r1 = controller.recover(OfflineDraft("s", "x", offline=False), "s")
        r2 = controller.recover(OfflineDraft("s", " \n\t"), "s")
        self.assertEqual((r1.status, r2.status), ("rejected_not_offline", "rejected_empty"))
        self.assertTrue(r1.negative and r2.negative)
        self.assertEqual(events, [])

    def test_restore_failure_blocks_announcement_focus_and_confirmation(self):
        events = []
        controller = self.make_controller(events, restored=False)
        receipt = controller.recover(OfflineDraft("s", "x"), "s")
        self.assertEqual(receipt.status, "restore_failed")
        self.assertTrue(receipt.negative)
        self.assertEqual(events, [("restore", "x")])

    def test_missing_announcement_blocks_confirmation_and_records_negative_receipt(self):
        events = []
        controller = self.make_controller(events, delivered=False)
        receipt = controller.recover(OfflineDraft("s", "x"), "s")
        self.assertEqual(receipt.status, "announcement_missing")
        self.assertFalse(receipt.ok)
        self.assertTrue(receipt.negative)
        self.assertFalse(receipt.confirm_enabled)
        self.assertEqual(events[-1], ("enable", False))
        self.assertNotIn(("focus",), events)
        self.assertNotIn(("enable", True), events)
        self.assertIs(controller.receipts[-1], receipt)

    def test_undelivered_announcement_object_is_missing(self):
        events = []
        controller = self.make_controller(events, delivered=Announcement(False))
        receipt = controller.recover(OfflineDraft("s", "x"), "s")
        self.assertEqual(receipt.status, "announcement_missing")
        self.assertNotIn(("enable", True), events)

    def test_announcement_exception_is_adversarial_missing_delivery(self):
        events = []
        controller = self.make_controller(events, delivered=RuntimeError("screenreader down"))
        receipt = controller.recover(OfflineDraft("s", "x"), "s")
        self.assertTrue(receipt.negative)
        self.assertEqual(receipt.status, "announcement_missing")
        self.assertNotIn(("focus",), events)
        self.assertIn(("enable", False), events)


if __name__ == "__main__":
    unittest.main()
