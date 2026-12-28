"""Tests for LiveRegionAnnouncementGate and MobileConfirmSession."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_mobile_confirm_live_region_announcement_gate import (
    AnnouncementState, LiveRegionAnnouncementGate, MobileConfirmSession,
)


class FakeClock:
    def __init__(self, t=0.0):
        self.t = t
    def __call__(self):
        return self.t
    def advance(self, dt):
        self.t += dt


class TestNominal(unittest.TestCase):
    def test_pending_announces_action_and_seconds(self):
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=10, clock=FakeClock())
        self.assertEqual(gate.transition_to_pending(), "Send 10s")

    def test_tick_announces_remaining(self):
        clock = FakeClock()
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=10, clock=clock)
        gate.transition_to_pending()
        clock.advance(3.0)
        self.assertEqual(gate.tick(), "Send 7s")

    def test_resolve_clears_announcement(self):
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=10, clock=FakeClock())
        gate.transition_to_pending()
        self.assertEqual(gate.resolve(), "")
        self.assertEqual(gate.last_announcement, "")
        self.assertEqual(gate.state, AnnouncementState.RESOLVED)

    def test_focus_on_confirm_while_pending(self):
        s = MobileConfirmSession(action_label="Send", expiry_seconds=10, clock=FakeClock())
        s.open()
        self.assertTrue(s.focus_on_confirm)

    def test_focus_released_on_confirm(self):
        s = MobileConfirmSession(action_label="Send", expiry_seconds=10, clock=FakeClock())
        s.open()
        s.confirm()
        self.assertFalse(s.focus_on_confirm)

    def test_focus_released_on_expiry(self):
        clock = FakeClock()
        s = MobileConfirmSession(action_label="Send", expiry_seconds=5, clock=clock)
        s.open()
        clock.advance(6.0)
        s.tick()
        self.assertFalse(s.focus_on_confirm)


class TestBoundary(unittest.TestCase):
    def test_expiry_persists_cancellation_in_last_announcement(self):
        clock = FakeClock()
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=5, clock=clock)
        gate.transition_to_pending()
        clock.advance(5.0)
        gate.tick()
        self.assertEqual(gate.last_announcement, "cancelled: Send")

    def test_re_render_after_expiry_preserves_cancellation(self):
        clock = FakeClock()
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=5, clock=clock)
        gate.transition_to_pending()
        clock.advance(5.0)
        gate.tick()
        self.assertEqual(gate.re_render(), "cancelled: Send")
        self.assertEqual(gate.re_render(), "cancelled: Send")

    def test_session_re_render_after_expiry(self):
        clock = FakeClock()
        s = MobileConfirmSession(action_label="Go", expiry_seconds=3, clock=clock)
        s.open()
        clock.advance(3.0)
        s.tick()
        self.assertEqual(s.re_render(), "cancelled: Go")

    def test_one_second_before_expiry(self):
        clock = FakeClock()
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=5, clock=clock)
        gate.transition_to_pending()
        clock.advance(4.0)
        self.assertEqual(gate.tick(), "Send 1s")


class TestNegative(unittest.TestCase):
    def test_re_render_no_duplicate_announcement(self):
        clock = FakeClock()
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=10, clock=clock)
        gate.transition_to_pending()
        clock.advance(3.0)
        gate.tick()
        self.assertEqual(gate.re_render(), gate.re_render())

    def test_expired_no_confirm_announcement(self):
        clock = FakeClock()
        gate = LiveRegionAnnouncementGate(action_label="Send", expiry_seconds=3, clock=clock)
        gate.transition_to_pending()
        clock.advance(10.0)
        gate.tick()
        self.assertNotIn("Send ", gate.last_announcement)

    def test_resolve_from_idle_raises(self):
        gate = LiveRegionAnnouncementGate(action_label="X", expiry_seconds=1, clock=FakeClock())
        with self.assertRaises(RuntimeError):
            gate.resolve()

    def test_invalid_action_label_raises(self):
        with self.assertRaises(ValueError):
            LiveRegionAnnouncementGate(action_label="", expiry_seconds=5, clock=FakeClock())

    def test_invalid_expiry_raises(self):
        with self.assertRaises(ValueError):
            LiveRegionAnnouncementGate(action_label="A", expiry_seconds=0, clock=FakeClock())

    def test_tick_after_resolve_returns_empty(self):
        gate = LiveRegionAnnouncementGate(action_label="X", expiry_seconds=5, clock=FakeClock())
        gate.transition_to_pending()
        gate.resolve()
        self.assertEqual(gate.tick(), "")

    def test_session_confirm_after_expiry_raises(self):
        clock = FakeClock()
        s = MobileConfirmSession(action_label="X", expiry_seconds=2, clock=clock)
        s.open()
        clock.advance(2.0)
        s.tick()
        with self.assertRaises(RuntimeError):
            s.confirm()


if __name__ == "__main__":
    unittest.main()
