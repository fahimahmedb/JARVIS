import unittest
from voice_turn_contract import *
H="a"*64
class VoiceTests(unittest.TestCase):
 def draft(self,**change):
  return draft_gate(**({"session_valid":True,"voice_mode_consent":True,"asr_final":True,"text":"Wesh, on reprend ?","language":"mixed","confidence":0.95,"uncertain_spans":[],"intent":"CHAT"}|change))
 def view(self,**change):
  return presentation(**({"session_valid":True,"native_state":"RUNNING","state_authenticated":True,"request_id":"r1"}|change))
 def test_partial_transcript_never_sent(self):
  self.assertEqual(self.draft(asr_final=False)["disposition"],"DRAFT_ONLY")
 def test_mixed_language_final_proposes_only(self):
  g=self.draft();self.assertEqual(g["disposition"],"PROPOSE_NATIVE_SUBMIT");self.assertFalse(g["native_admission_authorized"]);self.assertFalse(g["effect_authorized"])
 def test_sensitive_never_confirmed_by_asr(self):
  for intent in ("SENSITIVE_EFFECT","UNKNOWN"):
   self.assertEqual(self.draft(intent=intent)["disposition"],"REVIEW_INTENT_AND_NATIVE_CONFIRMATION")
 def test_uncertainty_asr_guard(self):
  for k in (dict(confidence=None),dict(confidence=.879),dict(uncertain_spans=[[0,4]]),dict(critical_terms_uncertain=True),dict(language="unknown")):
   self.assertEqual(self.draft(**k)["disposition"],"ASK_TRANSCRIPT_CONFIRMATION")
  for k in (dict(confidence=True),dict(confidence=float("nan")),dict(uncertain_spans=[[0,999]])):
   with self.assertRaises(VoiceBoundary):self.draft(**k)
 def test_mic_or_session_denied(self):
  self.assertEqual(self.draft(session_valid=False)["disposition"],"BLOCK_ACCESS")
  self.assertEqual(self.draft(voice_mode_consent=False)["disposition"],"BLOCK_ACCESS")
  self.assertEqual(self.draft(text=" ")["disposition"],"NO_SPEECH")
 def test_animation_actual_native_state(self):
  x=self.view();self.assertEqual(x["presentation"],"WORKING");self.assertIsNone(x["progress"])
  self.assertEqual(self.view(state_authenticated=False)["presentation"],"UNAVAILABLE")
  self.assertEqual(self.view(session_valid=False)["presentation"],"ACCESS_CLOSED")
 def test_progress_requires_attestation(self):
  x=self.view(progress={"completed":2,"total":5,"evidence_sha256":H});self.assertEqual(x["progress"]["completed"],2)
  with self.assertRaises(VoiceBoundary):self.view(progress={"completed":6,"total":5,"evidence_sha256":H})
  with self.assertRaises(VoiceBoundary):self.view(progress={"completed":2,"total":5})
 def test_playback_after_commit_and_no_guess(self):
  with self.assertRaises(VoiceBoundary):self.view(playback_active=True)
  with self.assertRaises(VoiceBoundary):self.view(native_state="COMMITTED")
  x=self.view(native_state="COMMITTED",receipt_sha256=H,playback_active=True)
  self.assertEqual(x["presentation"],"PLAYING_AUTHENTICATED_RESULT");self.assertTrue(x["result_readable"]);self.assertFalse(x["audio_generated"])
 def test_interruption_keeps_mission(self):
  x=self.view(playback_interrupted=True);self.assertEqual(x["presentation"],"PLAYBACK_STOPPED");self.assertEqual(x["native_state"],"RUNNING");self.assertFalse(x["mission_cancellation_requested"])
  self.assertFalse(interruption(session_valid=True,request_id="r1",kind="BARGE_IN")["cancelled"])
  self.assertEqual(interruption(session_valid=True,request_id="r1",kind="EXPLICIT_STOP_MISSION")["disposition"],"PROPOSE_NATIVE_STOP")
  with self.assertRaises(VoiceBoundary):interruption(session_valid=True,request_id=None,kind="EXPLICIT_STOP_MISSION")
 def test_restore_same_result_and_no_synthetic_replay(self):
  x=self.view(native_state="COMMITTED",receipt_sha256=H);self.assertEqual(x,self.view(native_state="COMMITTED",receipt_sha256=H))
  self.assertFalse(x["native_execution_authorized"]);self.assertEqual(x["model_calls"],0)
if __name__=="__main__":unittest.main(verbosity=2)
