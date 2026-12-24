#!/usr/bin/env python3
"""Voice contract fixtures, metadata only, no audio."""
import unittest
from voice_infra_contract import Policy,VoiceSession,Refuse
H="a"*64;R="b"*64
def policy(**kw):
    d=dict(foreground=True,microphone_granted=True,local_stt_qualified=True,local_tts_qualified=True,external_text_admitted=True,zero_cost_verified=True,resources_available=True,capture_bytes_cap=1024,capture_millis_cap=1000);d.update(kw);return Policy(**d)
def turn(s,c="SYNTHETIC"):
    s.open();s.start_capture(user_gesture=True);s.capture_metadata(bytes_count=128,millis=100);s.end_capture();s.transcript_ready(transcript_sha256=H,classification=c)
class Tests(unittest.TestCase):
    def test_denied_mic_text(self):
        s=VoiceSession(policy(microphone_granted=False));self.assertEqual(s.open()["mode"],"TEXT")
        with self.assertRaises(Refuse):s.start_capture(user_gesture=True)
    def test_foreground_and_gesture(self):
        s=VoiceSession(policy(foreground=False));self.assertEqual(s.open()["mode"],"TEXT")
        s=VoiceSession(policy());s.open()
        with self.assertRaises(Refuse):s.start_capture(user_gesture=False)
    def test_buffer_bound(self):
        s=VoiceSession(policy());s.open();self.assertTrue(s.start_capture(user_gesture=True)["microphone_indicator"])
        r=s.capture_metadata(bytes_count=1025,millis=1);self.assertEqual(r["status"],"BUFFER_CAP_TEXT_FALLBACK");self.assertEqual(s.view()["buffer_bytes"],0)
    def test_raw_not_ingested(self):
        s=VoiceSession(policy());s.open();s.start_capture(user_gesture=True)
        with self.assertRaises(Refuse):s.capture_metadata(bytes_count=b"not_audio",millis=1)
    def test_no_external_private(self):
        s=VoiceSession(policy());turn(s,"PRIVATE")
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="EXTERNAL_TEXT",user_confirmed=True,approved_transcript_sha256=H)
        self.assertEqual(s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)["status"],"NATIVE_ADMISSION_REQUESTED_NOT_DISPATCHED")
    def test_unknown_egress_denied(self):
        s=VoiceSession(policy());turn(s,"UNKNOWN")
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="EXTERNAL_TEXT",user_confirmed=True,approved_transcript_sha256=H)
    def test_external_not_admitted(self):
        s=VoiceSession(policy(external_text_admitted=False));turn(s)
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="EXTERNAL_TEXT",user_confirmed=True,approved_transcript_sha256=H)
    def test_native_one(self):
        s=VoiceSession(policy());turn(s);s.handoff_turn(turn_id="t1",route="EXTERNAL_TEXT",user_confirmed=True,approved_transcript_sha256=H)
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="EXTERNAL_TEXT",user_confirmed=True,approved_transcript_sha256=H)
        with self.assertRaises(Refuse):s.native_receipt(turn_id="other",receipt_sha256=R,terminal="VERIFIED",rights_current=True)
    def test_tts_and_animation(self):
        s=VoiceSession(policy());turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        self.assertEqual(s.native_receipt(turn_id="t1",receipt_sha256=R,terminal="VERIFIED",rights_current=True)["status"],"PLAYBACK_READY_ONLY")
        self.assertEqual(s.view()["animation_state"],"PLAYBACK_READY")
        with self.assertRaises(Refuse):s.playback_started(receipt_sha256=R)
        with self.assertRaises(Refuse):s.request_playback(receipt_sha256=R,user_gesture=False)
        self.assertEqual(s.request_playback(receipt_sha256=R,user_gesture=True)["status"],"REQUEST_LOCAL_TTS")
        self.assertEqual(s.playback_started(receipt_sha256=R)["state"],"SPEAKING");self.assertEqual(s.playback_ended()["state"],"VOICE_READY")
    def test_tts_text_fallback(self):
        s=VoiceSession(policy(local_tts_qualified=False));turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        self.assertEqual(s.native_receipt(turn_id="t1",receipt_sha256=R,terminal="VERIFIED",rights_current=True)["status"],"READBACK_TEXT_ONLY")
    def test_interrupt_unknown(self):
        s=VoiceSession(policy());turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H);a=s.interrupt()
        self.assertIsNone(a["native_cancel_request"]);self.assertEqual(s.state,"WAITING_NATIVE");self.assertIsNone(a["remote_effect_cancelled"]);self.assertFalse(a["new_native_call"])
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        self.assertEqual(s.native_receipt(turn_id="t1",receipt_sha256=R,terminal="UNKNOWN",rights_current=True)["status"],"UNKNOWN")
    def test_close_cleans(self):
        s=VoiceSession(policy());s.open();s.start_capture(user_gesture=True);s.capture_metadata(bytes_count=128,millis=100);r=s.close()
        self.assertTrue(r["erase_volatile_buffer"]);self.assertTrue(r["stop_capture"]);self.assertEqual(s.view()["buffer_bytes"],0);self.assertEqual(s.state,"CLOSED")
    def test_revocation(self):
        s=VoiceSession(policy());turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H);r=s.policy_revoked();self.assertTrue(r["global_policy_revoked"]);self.assertIsNone(r["native_cancel_request"]);self.assertEqual(s.state,"DETACHED")
    def test_confirm_exact_edited_draft(self):
        s=VoiceSession(policy());turn(s)
        s.review_transcript(transcript_sha256=R,classification="PRIVATE")
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        with self.assertRaises(Refuse):s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=False,approved_transcript_sha256=R)
        self.assertEqual(s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=R)["transcript_sha256"],R)
    def test_revoke_late_receipt_never_reopens(self):
        s=VoiceSession(policy());turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        s.policy_revoked()
        r=s.native_receipt(turn_id="t1",receipt_sha256=R,terminal="VERIFIED",rights_current=True)
        self.assertEqual(r["status"],"READBACK_REQUIRES_NEW_CURRENT_SESSION");self.assertEqual(s.state,"STOPPED");self.assertNotIn("receipt_sha256",r)
        s.interrupt();self.assertEqual(s.state,"STOPPED")
    def test_close_revoke_no_stale_open(self):
        s=VoiceSession(policy());turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        c=s.close();self.assertIsNone(c["native_cancel_request"]);self.assertTrue(c["mission_continues_if_admitted"]);r=s.native_receipt(turn_id="t1",receipt_sha256=R,terminal="VERIFIED",rights_current=True)
        self.assertEqual(s.state,"CLOSED");self.assertNotIn("receipt_sha256",r)
        with self.assertRaises(Refuse):s.open()
    def test_targeted_stop_only_explicit_and_qualified(self):
        for qual in (False,True):
            s=VoiceSession(policy(native_targeted_stop_qualified=qual));turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
            with self.assertRaises(Refuse):s.request_native_cancel(turn_id="t1",user_gesture=False)
            if not qual:
                with self.assertRaises(Refuse):s.request_native_cancel(turn_id="t1",user_gesture=True)
            else:
                x=s.request_native_cancel(turn_id="t1",user_gesture=True);self.assertEqual(x["native_cancel_request"],"t1");self.assertIsNone(x["remote_effect_cancelled"])
                self.assertEqual(s.state,"WAITING_CANCEL")
                with self.assertRaises(Refuse):s.request_native_cancel(turn_id="t1",user_gesture=True)
    def test_session_authorized_autoplay(self):
        s=VoiceSession(policy(auto_play_authorized=True));turn(s);s.handoff_turn(turn_id="t1",route="LOCAL",user_confirmed=True,approved_transcript_sha256=H)
        self.assertEqual(s.native_receipt(turn_id="t1",receipt_sha256=R,terminal="VERIFIED",rights_current=True)["status"],"PLAYBACK_READY_ONLY")
        self.assertEqual(s.request_playback(receipt_sha256=R,user_gesture=False)["status"],"REQUEST_LOCAL_TTS")
    def test_no_cost_or_resource_no_mic(self):
        self.assertEqual(VoiceSession(policy(zero_cost_verified=False)).open()["mode"],"TEXT");self.assertEqual(VoiceSession(policy(resources_available=False)).open()["mode"],"TEXT")
    def test_reduced_motion(self):
        s=VoiceSession(policy(reduced_motion=True));s.open();s.start_capture(user_gesture=True);self.assertEqual(s.view()["animation_state"],"STATIC")
if __name__=="__main__":unittest.main(verbosity=2)
