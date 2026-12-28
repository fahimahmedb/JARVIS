"""Tests for M05 Safari iPhone Voice Cancel Focus Announce."""
import sys, unittest, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_safari_voice_cancel_announce import (
    SafariComposerState, open_composer, activate_voice, cancel_voice,
    verify_m05, FOCUS_LATENCY_BASELINE_MS, AnnounceEvent, VoiceCancelEvent,
    CONSUMERS, register_consumer, dispatch,
)


def _clean():
    CONSUMERS.clear()


class TestNominal(unittest.TestCase):
    def setUp(self): _clean()
    def test_open_activate_cancel_emits_announce(self):
        s = SafariComposerState(); open_composer(s); activate_voice(s)
        evt = cancel_voice(s)
        self.assertIsNotNone(evt); self.assertTrue(evt.emitted)
        self.assertEqual(evt.consumer, "M06")
    def test_focus_retained_reflects_state(self):
        s = SafariComposerState(); open_composer(s); activate_voice(s)
        cancel_voice(s)
        self.assertTrue(s.cancel_events[-1].focus_retained)
    def test_verify_passes_valid_flow(self):
        s = SafariComposerState(); open_composer(s); activate_voice(s); cancel_voice(s)
        self.assertTrue(verify_m05(s)["pass"])
    def test_dispatch_reaches_m06_handler(self):
        received = []
        register_consumer("M06", lambda e: received.append(e))
        s = SafariComposerState(); open_composer(s); activate_voice(s); cancel_voice(s)
        self.assertEqual(len(received), 1)
    def test_latency_under_baseline(self):
        s = SafariComposerState(); open_composer(s); activate_voice(s); cancel_voice(s)
        self.assertLess(s.focus_latency_ms, FOCUS_LATENCY_BASELINE_MS)
    def test_focus_on_composer_after_cancel(self):
        s = SafariComposerState(); open_composer(s); activate_voice(s); cancel_voice(s)
        self.assertEqual(s.focus_on_element, "composer")


class TestBoundary(unittest.TestCase):
    def setUp(self): _clean()
    def test_cancel_without_voice_active_returns_none(self):
        s = SafariComposerState(); open_composer(s)
        self.assertIsNone(cancel_voice(s))
        self.assertEqual(len(s.cancel_events), 0)
        self.assertEqual(len(s.announce_events), 0)
    def test_multiple_cycles(self):
        s = SafariComposerState(); open_composer(s)
        for _ in range(3):
            activate_voice(s); cancel_voice(s)
        self.assertEqual(len(s.announce_events), 3)
        self.assertTrue(verify_m05(s)["pass"])
    def test_closed_composer_focus_not_retained(self):
        s = SafariComposerState(); open_composer(s); activate_voice(s)
        s.is_open = False
        cancel_voice(s)
        self.assertFalse(s.cancel_events[-1].focus_retained)


class TestNegative(unittest.TestCase):
    def setUp(self): _clean()
    def test_non_safari_no_announce(self):
        s = SafariComposerState(); open_composer(s, platform="chrome_android")
        activate_voice(s); self.assertIsNone(cancel_voice(s))
    def test_safari_cancel_no_announce_fails_verify(self):
        s = SafariComposerState()
        s.cancel_events.append(VoiceCancelEvent("user","safari_iphone",1.0,True,"z"))
        self.assertFalse(verify_m05(s)["pass"])
    def test_wrong_consumer_fails(self):
        s = SafariComposerState()
        s.cancel_events.append(VoiceCancelEvent("user","safari_iphone",1.0,True,"x"))
        s.announce_events.append(AnnounceEvent(emitted=True, consumer="M07", linked_cancel_id="x"))
        self.assertFalse(verify_m05(s)["pass"])
    def test_non_safari_cancel_with_linked_announce_fails(self):
        s = SafariComposerState()
        s.cancel_events.append(VoiceCancelEvent("user","chrome_android",1.0,True,"c1"))
        s.announce_events.append(AnnounceEvent(emitted=True, linked_cancel_id="c1"))
        self.assertFalse(verify_m05(s)["pass"])
    def test_latency_exceeds_baseline_fails(self):
        s = SafariComposerState(); s.focus_latency_ms = 999.0
        self.assertFalse(verify_m05(s)["pass"])
    def test_orphan_announce_fails(self):
        s = SafariComposerState()
        s.cancel_events.append(VoiceCancelEvent("user","safari_iphone",1.0,True,"a"))
        s.announce_events.append(AnnounceEvent(emitted=True, linked_cancel_id="b"))
        self.assertFalse(verify_m05(s)["pass"])


if __name__ == "__main__":
    unittest.main()
