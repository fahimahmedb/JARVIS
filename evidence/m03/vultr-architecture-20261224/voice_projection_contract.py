"""Voice-mode interface contract, entirely abstract; no mic/audio/ASR/TTS/network.
Transient client state only. The native /send and /chat remain authoritative.
"""
from dataclasses import dataclass, replace
import hashlib
class VoiceRefusal(ValueError): pass
def need(v,r):
    if not v:raise VoiceRefusal(r)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
@dataclass(frozen=True)
class Voice:
    epoch:int
    cid:str
    phase:str="idle"
    capture_id:str|None=None
    draft:str|None=None
    tid:str|None=None
    after:str|None=None
    draft_sha:str|None=None
    engine:str|None=None
    playback_id:str|None=None
    mission_status:str|None=None
    # Capture ids are generation handles, not raw audio or provider credentials.
    def start_capture(self,*,mic_granted,explicit,handle):
        need(mic_granted is True and explicit is True and self.phase in ("idle","draft","terminal") and
             (self.phase!="terminal" or self.mission_status=="done"),"CAPTURE_NOT_AUTHORIZED")
        need(type(handle) is str and bool(handle) and handle!=self.capture_id,"CAPTURE_ID")
        return replace(self,phase="listening",capture_id=handle,draft=None,playback_id=None,tid=None,after=self.tid if self.phase=="terminal" else self.after,draft_sha=None,engine=None,mission_status=None)
    def stop_capture(self,handle):
        need(self.phase=="listening" and self.capture_id==handle,"STALE_CAPTURE")
        return replace(self,phase="transcribing")
    def transcript_ready(self,handle,text):
        need(self.phase=="transcribing" and self.capture_id==handle and type(text) is str and text.strip() and len(text.encode())<=6000,"TRANSCRIPT_REFUSED")
        return replace(self,phase="draft",draft=text)
    def cancel_capture(self):
        need(self.phase in ("listening","transcribing","draft"),"NO_CAPTURE")
        return replace(self,phase="idle",capture_id=None,draft=None)
    def submit_intent(self,*,explicit,tid,after,engine):
        need(explicit is True and self.phase=="draft" and self.draft and self.tid is None,"DRAFT_NOT_APPROVED")
        need(type(tid) is str and len(tid)==32 and all(ch in "0123456789abcdef" for ch in tid),"TID")
        need(engine in ("light","strong"),"ENGINE")
        need(after==self.after,"PREDECESSOR_NOT_CURRENT")
        # State changes before handing exact envelope to native client. Unknown
        # transport result permits READBACK ONLY, not another automatic submission.
        next=replace(self,phase="submitting",tid=tid,after=after,engine=engine,draft_sha=digest(self.draft),capture_id=None)
        return next,dict(cid=self.cid,tid=tid,after=after,engine=engine,question=self.draft,docs=[])
    def admission_unknown(self):
        need(self.phase=="submitting","NO_ADMISSION")
        return replace(self,phase="readback_only",draft=None)
    def observe_native(self,*,epoch,cid,tid,status,authorized):
        need(authorized is True and (epoch,cid,tid)==(self.epoch,self.cid,self.tid),"SCOPE_MISMATCH")
        need(status in ("queued","running","done","unknown","stopped"),"NATIVE_STATUS")
        return replace(self,phase="mission" if status in ("queued","running") else "terminal",
            mission_status=status,draft=None,capture_id=None,playback_id=None)
    def start_playback(self,*,explicit,authorized,epoch,answer,receipt,playback_id):
        need(authorized is True and explicit is True and epoch==self.epoch and self.phase=="terminal" and self.mission_status=="done","PLAYBACK_NOT_AUTHORIZED")
        need(type(receipt) is dict and receipt.get("conversation")==self.cid and receipt.get("request")==self.tid and
             receipt.get("answer_sha256")==digest(answer) and type(playback_id) is str,"PLAYBACK_SCOPE")
        # No audio generated here. Consumer can choose an approved TTS adapter.
        return replace(self,phase="speaking",playback_id=playback_id),answer
    def interrupt_playback(self):
        need(self.phase=="speaking","NO_PLAYBACK")
        return replace(self,phase="terminal",playback_id=None) # never sends mission STOP
    def revoke(self,epoch):
        need(type(epoch) is int and epoch>self.epoch,"STALE_EPOCH")
        return Voice(epoch=epoch,cid="",phase="revoked")
    def animation(self):
        return {"local_phase":self.phase,"mission_status":self.mission_status,
                "kind":"STATE_ONLY","percent":None,"model_thinking":None}

