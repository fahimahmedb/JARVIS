#!/usr/bin/env python3
"""Synthetic property/negative acceptance tests, no media IO."""
import random,unittest
from dataclasses import replace
from voice_recette_oracle import State,act,view,invariant,digest,Refusal
D=digest('fictional-transcript');R=digest('fixture-receipt')
def ready(s=State()):return act(s,'REVALIDATE',grant=True,project=s.project,epoch=s.epoch)
def with_mic(s=State()):return act(ready(s),'MIC_PERMISSION',user_requested=True,allowed=True)
def draft(s=State()):return act(act(with_mic(s),'CAPTURE_START',user_gesture=True,local_processing_only=True),'CAPTURE_FINISH',local_processing_only=True,transcript_hash=D)
def send(s):return act(s,'SEND',user_gesture=True,content_hash=D,scope_epoch=s.epoch,project=s.project,classified='SYNTHETIC_PUBLIC',budget_gate='FREE_ONLY',route_gate='EXACT',turn_id='fixture-turn')
def receive(s):return act(s,'RECEIPT_READ',turn_id=s.turn_id,project=s.project,epoch=s.epoch,read_only=True,verified=True,source='NATIVE_RECEIPT',receipt_hash=R)
class Voice(unittest.TestCase):
 def test_permission_no_automatic_capture(self):
  self.assertFalse(view(with_mic())['mic_indicator'])
  s=act(ready(),'MIC_PERMISSION',user_requested=True,allowed=False)
  with self.assertRaises(Refusal):act(s,'CAPTURE_START',user_gesture=True,local_processing_only=True)
 def test_capture_is_visible_cancel_destroys_draft(self):
  s=act(with_mic(),'CAPTURE_START',user_gesture=True,local_processing_only=True);self.assertTrue(view(s)['mic_indicator'])
  self.assertIsNone(act(s,'CANCEL_CAPTURE').transcript_hash);self.assertFalse(view(act(s,'CANCEL_CAPTURE'))['mic_indicator'])
 def test_external_asr_no_egress(self):
  with self.assertRaises(Refusal):act(with_mic(),'CAPTURE_START',user_gesture=True,local_processing_only=False)
 def test_no_send_implicit(self):
  s=draft();self.assertEqual(s.sent_count,0)
  with self.assertRaises(Refusal):act(s,'SEND',content_hash=D)
  self.assertTrue(view(s)['can_send']);self.assertEqual(send(s).sent_count,1)
 def test_private_or_paid_route_blocked(self):
  s=draft();a=dict(user_gesture=True,content_hash=D,scope_epoch=s.epoch,project=s.project,classified='PRIVATE',budget_gate='FREE_ONLY',route_gate='EXACT',turn_id='fixture-turn')
  with self.assertRaises(Refusal):act(s,'SEND',**a)
  a.update(classified='SYNTHETIC_PUBLIC',budget_gate='UNKNOWN')
  with self.assertRaises(Refusal):act(s,'SEND',**a)
 def test_lost_ack_read_only_recovery_no_replay(self):
  s=act(send(draft()),'CONNECTION_LOST');self.assertEqual(s.ledger_state,'UNKNOWN')
  s=ready(act(s,'CONNECTION_RESTORED'))
  with self.assertRaises(Refusal):send(s)
  s=receive(s);self.assertEqual(s.sent_count,1);self.assertEqual(receive(s).receipt_hash,R)
 def test_wrong_project_wrong_receipt(self):
  s=send(draft())
  with self.assertRaises(Refusal):act(s,'RECEIPT_READ',turn_id=s.turn_id,project='fixture-B',epoch=s.epoch,read_only=True,verified=True,source='NATIVE_RECEIPT',receipt_hash=R)
 def test_no_reply_before_verified_receipt(self):
  s=send(draft());self.assertFalse(view(s)['reply_visible'])
  with self.assertRaises(Refusal):act(s,'PLAYBACK_START',receipt_hash=R,user_gesture=True,local_tts_only=True)
 def test_interrupt_audio_is_not_project_stop(self):
  s=receive(send(draft()));s=act(s,'PLAYBACK_START',receipt_hash=R,user_gesture=True,local_tts_only=True)
  self.assertTrue(view(s)['audio_playing']);s=act(s,'INTERRUPT_AUDIO')
  self.assertFalse(view(s)['audio_playing']);self.assertFalse(s.project_stop);self.assertEqual(s.ledger_state,'RECEIVED')
 def test_project_stop_distinct(self):
  s=receive(send(draft()))
  with self.assertRaises(Refusal):act(s,'PROJECT_STOP',user_gesture=True)
  n=act(s,'PROJECT_STOP',user_gesture=True,verified_stop_receipt=True)
  self.assertTrue(n.project_stop);self.assertFalse(view(n)['reply_visible'])
 def test_background_and_revoke_purge(self):
  s=draft();s=act(s,'BACKGROUND');self.assertIsNone(s.transcript_hash)
  s=act(s,'FOREGROUND');self.assertFalse(view(s)['can_send'])
  s=act(s,'REVOKE',epoch=2)
  with self.assertRaises(Refusal):act(s,'REVALIDATE',grant=True,project=s.project,epoch=1)
  self.assertFalse(view(s)['reply_visible'])
 def test_fresh_readback_after_foreground_reconnect(self):
  s=receive(send(draft()));self.assertTrue(view(s)['reply_visible'])
  for loss,recover in [('BACKGROUND','FOREGROUND'),('CONNECTION_LOST','CONNECTION_RESTORED')]:
   s=act(s,loss);self.assertFalse(view(s)['reply_visible'])
   s=ready(act(s,recover));self.assertFalse(view(s)['reply_visible'])
   with self.assertRaises(Refusal):act(s,'PLAYBACK_START',receipt_hash=R,user_gesture=True,local_tts_only=True)
   s=receive(s);self.assertTrue(view(s)['reply_visible']);self.assertEqual(s.sent_count,1)
 def test_no_external_action_from_voice(self):
  with self.assertRaises(Refusal):act(ready(),'EXTERNAL_ACTION',user_gesture=True)
 def test_mutated_records_not_accepted(self):
  bad=[replace(State(),mode='CAPTURING'),replace(State(),audible=True),replace(State(),retained_audio_bytes=1),replace(State(),sent_count=2),replace(State(),egress_count=1),replace(State(),mode='PENDING'),replace(State(),ledger_state='RECEIVED',turn_id='x',sent_count=1)]
  for x in bad:
   with self.subTest(x=x):
    with self.assertRaises(Refusal):invariant(x)
 def test_generated_interruptions(self):
  rng=random.Random(261224);seeds=[State(),with_mic(),draft(),send(draft()),receive(send(draft()))]
  moves=['BACKGROUND','FOREGROUND','CONNECTION_LOST','CONNECTION_RESTORED','INTERRUPT_AUDIO','CANCEL_CAPTURE','REVOKE','REVALIDATE','MIC_PERMISSION','CAPTURE_START','CAPTURE_FINISH','SEND','RECEIPT_READ','PLAYBACK_START','PROJECT_STOP','EXTERNAL_ACTION']
  attempted=refused=accepted=0
  for i in range(120):
   s=seeds[i%len(seeds)]
   for _ in range(40):
    e=rng.choice(moves);p={'epoch':s.epoch+1 if e=='REVOKE' else s.epoch,'project':s.project,'grant':True,'user_gesture':True,'user_requested':True,'allowed':False,'local_processing_only':True,'transcript_hash':D,'content_hash':D,'scope_epoch':s.epoch,'classified':'SYNTHETIC_PUBLIC','budget_gate':'FREE_ONLY','route_gate':'EXACT','turn_id':'fixture-turn','read_only':True,'verified':True,'source':'NATIVE_RECEIPT','receipt_hash':R,'local_tts_only':True,'verified_stop_receipt':True}
    attempted+=1
    try:s=act(s,e,**p);accepted+=1
    except Refusal:refused+=1
    invariant(s);v=view(s)
    if not(s.foreground and s.authorized and not s.project_stop):
     self.assertFalse(any(v[x] for x in ('reply_visible','can_send','audio_playing','mic_indicator')))
  self.assertEqual(attempted,4800);self.assertGreater(accepted,100);self.assertGreater(refused,100)
if __name__=='__main__':unittest.main(verbosity=2)
