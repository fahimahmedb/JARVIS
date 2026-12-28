import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_mobile_offline_draft_restart_accessi_9b6b89f import (
    AccessibilityEvent,
    DraftState,
    OfflineDraftStore,
)


class TestNominalRestartResubmit(unittest.TestCase):
    def setUp(self):
        self.store = OfflineDraftStore()

    def test_queue_restart_resubmit_once(self):
        self.store.queue_draft("k1", "hello")
        recovered = self.store.restart()
        self.assertEqual(len(recovered), 1)
        result = self.store.attempt_send("k1", "hello")
        self.assertTrue(result.success)
        self.assertEqual(result.accessibility_event, AccessibilityEvent.ANNOUNCED_RECOVERED)

    def test_exactly_one_delivery_no_duplicate(self):
        self.store.queue_draft("k1", "hello")
        self.store.restart()
        self.store.attempt_send("k1", "hello")
        result2 = self.store.attempt_send("k1", "hello")
        self.assertFalse(result2.success)
        self.assertEqual(result2.accessibility_event, AccessibilityEvent.ERROR_SUMMARY)

    def test_events_announce_queued_and_recovered(self):
        self.store.queue_draft("k1", "hello")
        self.assertIn(AccessibilityEvent.ANNOUNCED_QUEUED, self.store.events)
        self.store.restart()
        self.assertIn(AccessibilityEvent.ANNOUNCED_RECOVERED, self.store.events)


class TestNegativeStaleKey(unittest.TestCase):
    def setUp(self):
        self.store = OfflineDraftStore()

    def test_stale_key_rejected(self):
        result = self.store.attempt_send("nonexistent", "body")
        self.assertFalse(result.success)
        self.assertIn("stale", result.accessible_message.lower())

    def test_mismatched_body_rejected(self):
        self.store.queue_draft("k1", "original")
        result = self.store.attempt_send("k1", "different")
        self.assertFalse(result.success)
        self.assertIn("mismatch", result.accessible_message.lower())

    def test_stale_key_no_send_count(self):
        self.store.attempt_send("bad", "body")
        self.assertEqual(len(self.store.sent_keys), 0)


class TestBoundaryInFlightRestart(unittest.TestCase):
    def test_restart_during_in_flight_rolls_back(self):
        store = OfflineDraftStore()
        store.queue_draft("k1", "data")
        store.begin_in_flight("k1")
        recovered = store.restart()
        self.assertEqual(len(recovered), 1)
        draft = store.get_draft("k1")
        self.assertIn(draft.state, (DraftState.QUEUED, DraftState.RECOVERED))
        self.assertEqual(draft.delivery_count, 0)

    def test_delivered_not_resent_after_restart(self):
        store = OfflineDraftStore()
        store.queue_draft("k1", "data")
        store.restart()
        store.attempt_send("k1", "data")
        recovered = store.restart()
        self.assertEqual(len(recovered), 0)
        result = store.attempt_send("k1", "data")
        self.assertFalse(result.success)


class TestBoundaryQueueAlreadyDelivered(unittest.TestCase):
    def test_queue_after_delivery_raises(self):
        store = OfflineDraftStore()
        store.queue_draft("k1", "a")
        store.restart()
        store.attempt_send("k1", "a")
        with self.assertRaises(ValueError):
            store.queue_draft("k1", "a")


if __name__ == "__main__":
    unittest.main()
