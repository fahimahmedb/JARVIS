import unittest
from voice_projection_contract import Voice,VoiceRefusal,digest
class VoiceTests(unittest.TestCase):
 def setUp(self):self.v=Voice(1,"cid")
 def draft(self):
  return self.v.start_capture(mic_granted=True,explicit=True,handle="gen1").stop_capture("gen1").transcript_ready("gen1","Fixture 2+2")
 def pending(self):
  return self.draft().submit_intent(explicit=True,tid="a"*32,after=None,engine="strong")[0]
 def done(self):
  return self.pending().observe_native(epoch=1,cid="cid",tid="a"*32,status="done",authorized=True)
 def test_mic_permission(self):
  with self.assertRaises(VoiceRefusal):self.v.start_capture(mic_granted=False,explicit=True,handle="x")
 def test_no_passive_capture(self):
  with self.assertRaises(VoiceRefusal):self.v.start_capture(mic_granted=True,explicit=False,handle="x")
 def test_stale_asr(self):
  with self.assertRaises(VoiceRefusal):self.v.start_capture(mic_granted=True,explicit=True,handle="x").stop_capture("wrong")
 def test_confirm_native_envelope(self):
  p,d=self.draft().submit_intent(explicit=True,tid="a"*32,after=None,engine="strong")
  self.assertEqual(d,dict(cid="cid",tid="a"*32,after=None,engine="strong",question="Fixture 2+2",docs=[]))
  with self.assertRaises(VoiceRefusal):p.submit_intent(explicit=True,tid="a"*32,after=None,engine="strong")
 def test_unknown_ack_read_only(self):
  p=self.pending().admission_unknown()
  with self.assertRaises(VoiceRefusal):p.submit_intent(explicit=True,tid="a"*32,after=None,engine="strong")
  self.assertEqual(p.observe_native(epoch=1,cid="cid",tid="a"*32,status="queued",authorized=True).phase,"mission")
 def test_stale_rights_no_readback(self):
  with self.assertRaises(VoiceRefusal):self.pending().observe_native(epoch=2,cid="cid",tid="a"*32,status="done",authorized=True)
 def test_speaking_verified_receipt_only(self):
  d=self.done();r=dict(conversation="cid",request="a"*32,answer_sha256=digest("result"))
  with self.assertRaises(VoiceRefusal):d.start_playback(explicit=True,authorized=True,epoch=1,answer="not result",receipt=r,playback_id="v")
  s,text=d.start_playback(explicit=True,authorized=True,epoch=1,answer="result",receipt=r,playback_id="v")
  self.assertEqual(text,"result");x=s.interrupt_playback();self.assertEqual(x.mission_status,"done")
 def test_no_tts_unknown(self):
  d=self.pending().observe_native(epoch=1,cid="cid",tid="a"*32,status="unknown",authorized=True)
  with self.assertRaises(VoiceRefusal):d.start_playback(explicit=True,authorized=True,epoch=1,answer="unknown",receipt={},playback_id="x")
 def test_revoke_clears_draft_and_scope(self):
  r=self.draft().revoke(2)
  self.assertEqual((r.cid,r.draft,r.phase),("",None,"revoked"))
 def test_after_exact_predecessor_and_unknown_no_same_thread_replay(self):
  d=self.done().start_capture(mic_granted=True,explicit=True,handle="gen2").stop_capture("gen2").transcript_ready("gen2","Suite")
  with self.assertRaises(VoiceRefusal):d.submit_intent(explicit=True,tid="b"*32,after=None,engine="strong")
  _,req=d.submit_intent(explicit=True,tid="b"*32,after="a"*32,engine="strong")
  self.assertEqual(req["after"],"a"*32)
  unknown=self.pending().observe_native(epoch=1,cid="cid",tid="a"*32,status="unknown",authorized=True)
  with self.assertRaises(VoiceRefusal):unknown.start_capture(mic_granted=True,explicit=True,handle="gen2")
 def test_animation_never_fabricates_percent(self):
  a=self.pending().animation();self.assertIsNone(a["percent"]);self.assertIsNone(a["model_thinking"])
if __name__=="__main__":unittest.main(verbosity=2)

