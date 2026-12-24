"""Prospective voice infrastructure contract only. No audio bytes, microphone, STT,
TTS, playback, animation renderer, provider calls, persistence or native task creation.
M05 consumes states; M03 owns real turn ID/lease/STOP. No new scheduler.
"""
from dataclasses import dataclass
import re
class Refuse(RuntimeError):pass
def need(test,reason):
    if not test:raise Refuse(reason)
def idok(v):return type(v) is str and bool(re.fullmatch(r"[A-Za-z0-9._:-]{1,160}",v))
def hashok(v):return type(v) is str and bool(re.fullmatch(r"[a-f0-9]{64}",v))
@dataclass(frozen=True)
class Policy:
    # Construct only from trusted native/OS capability observation, not model/user payload.
    foreground:bool=False
    microphone_granted:bool=False
    local_stt_qualified:bool=False
    local_tts_qualified:bool=False
    external_audio_admitted:bool=False
    external_text_admitted:bool=False
    zero_cost_verified:bool=False
    resources_available:bool=False
    reduced_motion:bool=False
    native_stop:bool=False
    native_targeted_stop_qualified:bool=False
    auto_play_authorized:bool=False
    capture_bytes_cap:int=0
    capture_millis_cap:int=0
    def capture_allowed(self):
        return all(x is True for x in (self.foreground,self.microphone_granted,self.local_stt_qualified,self.zero_cost_verified,self.resources_available)) and self.native_stop is False and type(self.capture_bytes_cap) is int and self.capture_bytes_cap>0 and type(self.capture_millis_cap) is int and self.capture_millis_cap>0
class VoiceSession:
    """Transient client-side contract; no persistent queue or permission authority.
    Never accept raw audio/text; evidence references and bounded metadata only."""
    def __init__(self,policy):
        need(type(policy) is Policy,"POLICY_REQUIRED")
        self.policy=policy;self.state="CLOSED";self.bytes=0;self.millis=0;self.transcript_sha=None;self.turn=None;self.committed_turns=set();self.receipt=None;self.revoked=False;self.closed_pending=False;self.used_session=False
    def view(self):
        return {"state":self.state,"microphone_indicator":self.state=="LISTENING","animation_state":"STATIC" if self.policy.reduced_motion or self.state=="DETACHED" else self.state,
                "mode":"TEXT" if self.state in ("TEXT_READY","DEGRADED","CLOSED","STOPPED","DETACHED") else "VOICE",
                "buffer_bytes":self.bytes,"inflight_turn":self.turn if self.state in ("WAITING_NATIVE","WAITING_CANCEL") else None}
    def open(self):
        need(self.state=="CLOSED" and not self.revoked and not self.used_session,"FRESH_SESSION_REQUIRED")
        self.used_session=True
        self.state="STOPPED" if self.policy.native_stop else "VOICE_READY" if self.policy.capture_allowed() else "TEXT_READY"
        return self.view()
    def start_capture(self,*,user_gesture):
        need(self.state=="VOICE_READY" and user_gesture is True and self.policy.capture_allowed(),"CAPTURE_DENIED")
        self.bytes=self.millis=0;self.state="LISTENING";return self.view()
    def capture_metadata(self,*,bytes_count,millis):
        need(self.state=="LISTENING","NOT_CAPTURING")
        need(self.policy.capture_allowed() and type(bytes_count) is int and type(millis) is int and bytes_count>=0 and millis>=0,"CAPTURE_METADATA")
        if self.bytes+bytes_count>self.policy.capture_bytes_cap or self.millis+millis>self.policy.capture_millis_cap:
            self.bytes=self.millis=0;self.state="DEGRADED"
            return {"status":"BUFFER_CAP_TEXT_FALLBACK","stop_capture":True,"erase_volatile_buffer":True}
        self.bytes+=bytes_count;self.millis+=millis;return self.view()
    def end_capture(self):
        need(self.state=="LISTENING" and self.millis>0 and self.bytes>0 and self.policy.capture_allowed(),"NO_ADMISSIBLE_CAPTURE")
        self.state="TRANSCRIBING"
        return {"status":"REQUEST_LOCAL_STT","stop_capture":True,"audio_handle":"EXTERNAL_CALLER_VOLATILE_ONLY","max_bytes":self.bytes,"max_millis":self.millis}
    def transcript_ready(self,*,transcript_sha256,classification):
        need(self.state=="TRANSCRIBING" and hashok(transcript_sha256) and classification in ("SYNTHETIC","PUBLIC","PRIVATE","UNKNOWN"),"TRANSCRIPT_INVALID")
        self.bytes=self.millis=0;self.transcript_sha=transcript_sha256;self.classification=classification;self.state="TURN_READY"
        return {"status":"TRANSCRIPT_READY","erase_volatile_buffer":True,"transcript_sha256":transcript_sha256,"classification":classification}
    def review_transcript(self,*,transcript_sha256,classification):
        """Review/edit creates a new digest; approval remains a distinct explicit gesture."""
        need(self.state=="TURN_READY" and not self.revoked and hashok(transcript_sha256) and classification in ("SYNTHETIC","PUBLIC","PRIVATE","UNKNOWN"),"DRAFT_REVIEW_INVALID")
        self.transcript_sha=transcript_sha256;self.classification=classification
        return {"status":"DRAFT_READY_NOT_APPROVED","transcript_sha256":transcript_sha256}
    def handoff_turn(self,*,turn_id,route,user_confirmed,approved_transcript_sha256):
        # This is a handoff proposal only. Native authority must still check exact digest,
        # project rights, lease, resource/cost and dedup atomically.
        need(self.state=="TURN_READY" and idok(turn_id) and turn_id not in self.committed_turns and self.policy.native_stop is False and self.policy.zero_cost_verified is True and not self.revoked and user_confirmed is True and approved_transcript_sha256==self.transcript_sha,"TURN_DENIED")
        need(route in ("LOCAL","EXTERNAL_TEXT"),"ROUTE_DENIED")
        if route=="EXTERNAL_TEXT":
            need(self.policy.external_text_admitted is True and self.classification in ("SYNTHETIC","PUBLIC"),"PRIVATE_OR_UNADMITTED_EGRESS")
        self.turn=turn_id;self.committed_turns.add(turn_id);self.state="WAITING_NATIVE"
        return {"status":"NATIVE_ADMISSION_REQUESTED_NOT_DISPATCHED","turn_id":turn_id,"transcript_sha256":self.transcript_sha,"classification":self.classification,"route":route}
    def native_receipt(self,*,turn_id,receipt_sha256,terminal,rights_current):
        need(self.state in ("WAITING_NATIVE","WAITING_CANCEL","DETACHED") and turn_id==self.turn and hashok(receipt_sha256),"RECEIPT_SCOPE")
        need(type(terminal) is str and terminal in ("VERIFIED","UNKNOWN","BLOCK","STOP","QUALITY_FAIL") and rights_current is True,"RECEIPT_UNAVAILABLE")
        was_cancel=self.state=="WAITING_CANCEL";self.receipt=receipt_sha256
        if self.revoked or self.closed_pending:
            self.state="STOPPED" if self.revoked else "CLOSED";self.transcript_sha=None;self.turn=None;self.receipt=None
            return {"status":"READBACK_REQUIRES_NEW_CURRENT_SESSION","terminal":terminal,"allow_new_native_call":False}
        if terminal!="VERIFIED":self.state="STOPPED" if terminal=="STOP" else "DEGRADED";return {"status":terminal,"receipt_sha256":receipt_sha256,"allow_new_native_call":False}
        if was_cancel:self.state="TEXT_READY";return {"status":"READBACK_TEXT_ONLY","receipt_sha256":receipt_sha256}
        if self.policy.local_tts_qualified is True and self.policy.resources_available is True and self.policy.native_stop is False and self.policy.foreground is True:
            self.state="PLAYBACK_READY";return {"status":"PLAYBACK_READY_ONLY","receipt_sha256":receipt_sha256}
        self.state="TEXT_READY";return {"status":"READBACK_TEXT_ONLY","receipt_sha256":receipt_sha256}
    def request_playback(self,*,receipt_sha256,user_gesture):
        need(self.state=="PLAYBACK_READY" and not self.revoked and receipt_sha256==self.receipt and (user_gesture is True or self.policy.auto_play_authorized is True) and self.policy.local_tts_qualified is True and self.policy.foreground is True and self.policy.native_stop is False and self.policy.zero_cost_verified is True and self.policy.resources_available is True,"PLAYBACK_NOT_APPROVED")
        self.state="PLAYBACK_PREPARING";return {"status":"REQUEST_LOCAL_TTS","receipt_sha256":receipt_sha256}
    def playback_started(self,*,receipt_sha256):
        need(self.state=="PLAYBACK_PREPARING" and receipt_sha256==self.receipt and self.policy.local_tts_qualified is True and self.policy.foreground is True and self.policy.native_stop is False,"PLAYBACK_DENIED")
        self.state="SPEAKING";return self.view()
    def playback_ended(self):
        need(self.state=="SPEAKING","NO_PLAYBACK")
        self.state="VOICE_READY" if self.policy.capture_allowed() else "TEXT_READY";return self.view()
    def interrupt(self):
        # A local interruption (voice/playback) has NO native cancellation effect.
        capture=self.state in ("LISTENING","TRANSCRIBING")
        play=self.state in ("SPEAKING","PLAYBACK_READY","PLAYBACK_PREPARING")
        inflight=self.state in ("WAITING_NATIVE","WAITING_CANCEL","DETACHED")
        self.bytes=self.millis=0
        if not inflight:
            self.state="STOPPED" if self.revoked or self.policy.native_stop or self.state=="STOPPED" else "CLOSED" if self.state=="CLOSED" else "VOICE_READY" if self.policy.capture_allowed() else "TEXT_READY"
        return {"stop_capture":capture,"stop_playback":play,"erase_volatile_buffer":True,"native_cancel_request":None,"remote_effect_cancelled":None if inflight else False,"new_native_call":False}
    def request_native_cancel(self,*,turn_id,user_gesture):
        # Native targeted STOP is a distinct, qualified, explicit action only.
        need(self.state=="WAITING_NATIVE" and turn_id==self.turn and user_gesture is True and self.policy.native_targeted_stop_qualified is True and not self.revoked,"TARGETED_STOP_NOT_ADMITTED")
        self.state="WAITING_CANCEL"
        return {"status":"NATIVE_CANCEL_REQUESTED_NOT_CONFIRMED","native_cancel_request":turn_id,"remote_effect_cancelled":None,"new_native_call":False}
    def close(self):
        self.closed_pending=True
        r=self.interrupt();self.transcript_sha=None;self.receipt=None
        self.state="DETACHED" if self.turn is not None and self.state in ("WAITING_NATIVE","WAITING_CANCEL","DETACHED") else "CLOSED"
        r["reopen_requires_fresh_policy"]=True;r["mission_continues_if_admitted"]=self.state=="DETACHED"
        return r
    def policy_revoked(self):
        self.revoked=True
        r=self.interrupt();self.transcript_sha=None;self.receipt=None;self.state="DETACHED" if self.turn is not None and self.state in ("WAITING_NATIVE","WAITING_CANCEL","DETACHED") else "STOPPED"
        r["global_policy_revoked"]=True;return r
