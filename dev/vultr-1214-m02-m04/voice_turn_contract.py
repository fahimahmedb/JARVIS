"""M02/M04 voice-mode presentation contract; pure DEV, no ASR/TTS/audio/mic/network.
Consumes trusted controller booleans and state; it cannot admit a request, grant rights,
cancel a project, write history, or execute a tool.
"""
from __future__ import annotations
from decimal import Decimal
import re
class VoiceBoundary(ValueError): pass
def _need(b,why):
 if not b:raise VoiceBoundary(why)
LANGS={"fr","ar-DZ","mixed","other","unknown"}
INTENTS={"CHAT","READ_ONLY_PROJECT","SENSITIVE_EFFECT","UNKNOWN"}
NATIVE={"NONE","DRAFT","ADMITTED","QUEUED","RUNNING","WAITING","FAILED","UNKNOWN","COMMITTED","CANCELLED"}
ID=re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
SHA=re.compile(r"^[a-f0-9]{64}$")
def _id(x):return type(x)is str and ID.fullmatch(x) is not None
def _confidence(v):
 if v is None:return None
 _need(type(v) in (int,float,Decimal),"CONFIDENCE_TYPE")
 d=Decimal(str(v));_need(d.is_finite() and 0<=d<=1,"CONFIDENCE_RANGE");return d
def draft_gate(*,session_valid,voice_mode_consent,asr_final,text,language,confidence,uncertain_spans,intent,critical_terms_uncertain=False):
 """Advice to UI/controller only. A transcript is never a grant or confirmation.
 Confidence is an uncalibrated ASR signal; threshold is a proposed DEV fixture,
 not a product acceptance gate."""
 _need(all(type(b)is bool for b in (session_valid,voice_mode_consent,asr_final,critical_terms_uncertain)),"FLAG_TYPE")
 _need(language in LANGS and intent in INTENTS,"LANG_OR_INTENT")
 _need(type(text)is str and len(text)<=32000 and type(uncertain_spans)is list and len(uncertain_spans)<=128,"TRANSCRIPT_SHAPE")
 c=_confidence(confidence)
 for x in uncertain_spans:
  _need(type(x)is list and len(x)==2 and all(type(i)is int for i in x) and 0<=x[0]<x[1]<=len(text),"SPAN")
 info={"voice_contract":"DEV-VOC-1","native_admission_authorized":False,"effect_authorized":False,
       "model_calls":0,"audio_generated":False,"transcript_retained":False,
       "language":language,"intent":intent}
 if not session_valid or not voice_mode_consent:return {**info,"disposition":"BLOCK_ACCESS"}
 if not asr_final:return {**info,"disposition":"DRAFT_ONLY"}
 if not text.strip():return {**info,"disposition":"NO_SPEECH"}
 if c is None or c<Decimal("0.88") or uncertain_spans or critical_terms_uncertain or language=="unknown":
  return {**info,"disposition":"ASK_TRANSCRIPT_CONFIRMATION"}
 if intent in {"SENSITIVE_EFFECT","UNKNOWN"}:return {**info,"disposition":"REVIEW_INTENT_AND_NATIVE_CONFIRMATION"}
 return {**info,"disposition":"PROPOSE_NATIVE_SUBMIT"}
def presentation(*,session_valid,native_state,state_authenticated,request_id=None,receipt_sha256=None,
                 mic_active=False,asr_partial=False,playback_active=False,playback_interrupted=False,progress=None):
 """Project an observed signal. No synthetic thought/process or percent.
 Progress may supply completed/total counts only if independently attested native state."""
 _need(all(type(b)is bool for b in (session_valid,state_authenticated,mic_active,asr_partial,playback_active,playback_interrupted)),"FLAG_TYPE")
 _need(native_state in NATIVE,"NATIVE_STATE")
 _need(request_id is None or _id(request_id),"REQUEST_ID")
 _need(receipt_sha256 is None or type(receipt_sha256)is str and SHA.fullmatch(receipt_sha256),"RECEIPT_SHA")
 base={"native_state":"UNKNOWN","presentation":"UNAVAILABLE","result_readable":False,"speaker_allowed":False,
       "progress":None,"animation_source":"observed event only","native_execution_authorized":False,
       "mission_cancellation_requested":False,"model_calls":0,"audio_generated":False}
 if not session_valid:return {**base,"presentation":"ACCESS_CLOSED"}
 if not state_authenticated and native_state not in {"NONE","DRAFT"}:return base
 if state_authenticated and native_state not in {"NONE","DRAFT"}:_need(request_id is not None,"MISSING_NATIVE_ID")
 if native_state=="COMMITTED":_need(state_authenticated and receipt_sha256 is not None,"MISSING_AUTHENTICATED_RECEIPT")
 if progress is not None:
  _need(state_authenticated and native_state in {"RUNNING","WAITING"} and type(progress)is dict
        and set(progress)=={"completed","total","evidence_sha256"},"UNPROVEN_PROGRESS")
  n,d=progress["completed"],progress["total"]
  _need(type(n)is int and type(d)is int and 0<=n<=d and d>0 and type(progress["evidence_sha256"])is str
        and SHA.fullmatch(progress["evidence_sha256"]),"PROGRESS_SHAPE")
 readable=native_state=="COMMITTED"
 state=native_state if state_authenticated or native_state in {"NONE","DRAFT"} else "UNKNOWN"
 if playback_interrupted:mode="PLAYBACK_STOPPED"
 elif playback_active:
  _need(readable,"PLAYBACK_WITHOUT_COMMITTED_RESULT")
  mode="PLAYING_AUTHENTICATED_RESULT"
 elif mic_active:mode="LISTENING_DRAFT" if not asr_partial else "TRANSCRIBING_DRAFT"
 elif readable:mode="RESULT_AVAILABLE"
 else:mode={"NONE":"READY","DRAFT":"DRAFT","ADMITTED":"SUBMITTED","QUEUED":"QUEUED","RUNNING":"WORKING",
            "WAITING":"WAITING","FAILED":"FAILED","UNKNOWN":"UNKNOWN","CANCELLED":"CANCELLED"}[state]
 return {**base,"native_state":state,"presentation":mode,"result_readable":readable,
         "speaker_allowed":bool(readable and not playback_interrupted),"progress":progress}
def interruption(*,session_valid,request_id,kind):
 """No duplicate send and no cancellation on barge-in: local presentation only.
 STOP is a proposal to existing native controller; not an actual stop."""
 _need(type(session_valid)is bool and (request_id is None or _id(request_id)),"IDENTITY")
 _need(kind in {"BARGE_IN","MUTE_PLAYBACK","EXPLICIT_STOP_MISSION"},"INTERRUPTION_KIND")
 if not session_valid:return {"disposition":"BLOCK_ACCESS","new_request":False,"cancelled":False}
 if kind=="EXPLICIT_STOP_MISSION":
  _need(request_id is not None,"STOP_REQUIRES_REQUEST")
  return {"disposition":"PROPOSE_NATIVE_STOP","request_id":request_id,"new_request":False,"cancelled":False}
 return {"disposition":"LOCAL_PLAYBACK_STOP","request_id":request_id,"new_request":False,"cancelled":False}
