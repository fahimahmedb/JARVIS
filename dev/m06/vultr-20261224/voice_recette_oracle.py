#!/usr/bin/env python3
"""Independent acceptance oracle for the immersive JARVIS UX.
Synthetic events ONLY. No audio, provider IO, network, OS permissions, app code,
or authority. Consumers map actual observed receipts to these predicates.
"""
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Optional

class Refusal(ValueError): pass
def require(v,why):
    if not v: raise Refusal(why)
def digest(s:str)->str:
    return sha256(s.encode()).hexdigest()
def valid_hash(s):
    return isinstance(s,str) and len(s)==64 and all(c in '0123456789abcdef' for c in s)

@dataclass(frozen=True)
class State:
    project:str='fixture-A'
    epoch:int=1
    foreground:bool=True
    mic_permission:bool=False
    authorized:bool=False
    network:bool=True
    project_stop:bool=False
    mode:str='IDLE'
    # Never actual audio/transcript/reply text; fixtures store only digests.
    transcript_hash:Optional[str]=None
    turn_id:Optional[str]=None
    receipt_hash:Optional[str]=None
    current_readback_verified:bool=False
    ledger_state:str='NONE' # NONE/ADMITTED/UNKNOWN/RECEIVED; no migration/replay
    sent_count:int=0
    audible:bool=False
    egress_count:int=0
    retained_audio_bytes:int=0

def clean(s,mode='IDLE'):
    return replace(s,mode=mode,transcript_hash=None,audible=False,retained_audio_bytes=0,current_readback_verified=False)
def view(s):
    visible=s.foreground and s.authorized and not s.project_stop
    return {'mic_indicator':visible and s.mode=='CAPTURING',
            'can_send':visible and s.network and s.mode=='DRAFT' and s.ledger_state=='NONE',
            'reply_visible':visible and s.network and s.ledger_state=='RECEIVED' and s.current_readback_verified,
            'audio_playing':visible and s.audible,
            'animation':s.mode if visible else 'UNAVAILABLE',
            'needs_revalidation':not s.authorized or not s.foreground,
            'network_online':s.network}

def invariant(s):
    require(s.retained_audio_bytes==0,'audio_not_retained')
    require(0<=s.sent_count<=1 and s.egress_count==0,'single_admission_no_unadmitted_egress')
    if s.mode=='CAPTURING':
        require(s.foreground and s.authorized and s.mic_permission and not s.project_stop,'capture_gate')
    if s.audible:
        require(s.foreground and s.authorized and s.ledger_state=='RECEIVED' and s.current_readback_verified and s.network and not s.project_stop,'playback_gate')
    if not s.foreground or not s.authorized or s.project_stop:
        require(not s.audible and s.transcript_hash is None and s.mode!='CAPTURING','visibility_gate')
    if s.ledger_state!='NONE':
        require(isinstance(s.turn_id,str) and s.sent_count==1,'receipt_binding')
    if s.ledger_state=='RECEIVED':
        require(valid_hash(s.receipt_hash),'receipt_hash')
    require(not (s.mode=='PENDING' and s.ledger_state!='ADMITTED'),'false_processing')
    return s

def act(s,event,**a):
    invariant(s)
    def auth():
        require(s.foreground and s.authorized and not s.project_stop,'scope_or_foreground')
    if event=='REVALIDATE':
        require(not s.project_stop and a.get('grant') is True and a.get('project')==s.project and a.get('epoch')==s.epoch and s.foreground,'stale_or_wrong_scope')
        mode='PENDING' if s.ledger_state=='ADMITTED' else 'UNKNOWN' if s.ledger_state=='UNKNOWN' else 'RECEIVED' if s.ledger_state=='RECEIVED' else 'IDLE'
        n=replace(s,authorized=True,mode=mode)
    elif event=='MIC_PERMISSION':
        require(a.get('user_requested') is True and type(a.get('allowed')) is bool,'permission_must_be_voluntary')
        if a['allowed']:
            auth();n=replace(s,mic_permission=True) # no automatic capture
        else:n=replace(clean(s,'UNKNOWN' if s.ledger_state=='UNKNOWN' else 'IDLE'),mic_permission=False)
    elif event=='CAPTURE_START':
        auth();require(a.get('user_gesture') is True and s.mic_permission and s.ledger_state=='NONE' and s.mode in ('IDLE','DRAFT'),'capture_not_allowed')
        require(a.get('local_processing_only') is True,'external_asr_not_admitted')
        n=replace(s,mode='CAPTURING',transcript_hash=None)
    elif event=='CAPTURE_FINISH':
        auth();require(s.mode=='CAPTURING' and s.mic_permission and a.get('local_processing_only') is True and valid_hash(a.get('transcript_hash')),'invalid_capture_finish')
        n=replace(s,mode='DRAFT',transcript_hash=a['transcript_hash'])
    elif event=='SEND':
        auth();require(s.network and not s.sent_count and s.ledger_state=='NONE' and s.mode=='DRAFT','admission_not_ready')
        require(a.get('user_gesture') is True and a.get('content_hash')==s.transcript_hash and valid_hash(s.transcript_hash),'send_not_confirmed_or_modified')
        require(a.get('scope_epoch')==s.epoch and a.get('project')==s.project and a.get('classified')=='SYNTHETIC_PUBLIC' and a.get('budget_gate')=='FREE_ONLY' and a.get('route_gate')=='EXACT','admission_scope_route_cost')
        require(isinstance(a.get('turn_id'),str) and a['turn_id'],'missing_turn')
        n=replace(s,mode='PENDING',transcript_hash=None,turn_id=a['turn_id'],ledger_state='ADMITTED',sent_count=1)
    elif event=='CONNECTION_LOST':
        n=clean(s,'UNKNOWN' if s.ledger_state in ('ADMITTED','UNKNOWN') else 'UNAVAILABLE')
        n=replace(n,network=False,ledger_state='UNKNOWN' if s.ledger_state=='ADMITTED' else s.ledger_state)
    elif event=='CONNECTION_RESTORED':
        # No model call and no stale view until fresh grant; no retry.
        n=replace(clean(s,'UNKNOWN' if s.ledger_state=='UNKNOWN' else 'IDLE'),network=True,authorized=False)
    elif event=='RECEIPT_READ':
        auth();require(s.network and s.ledger_state in ('ADMITTED','UNKNOWN','RECEIVED') and a.get('turn_id')==s.turn_id and a.get('project')==s.project and a.get('epoch')==s.epoch,'receipt_scope_or_identity')
        require(a.get('read_only') is True and a.get('verified') is True and a.get('source')=='NATIVE_RECEIPT' and valid_hash(a.get('receipt_hash')),'unverified_receipt')
        require(s.receipt_hash is None or s.receipt_hash==a['receipt_hash'],'receipt_changed')
        n=replace(s,ledger_state='RECEIVED',mode='RECEIVED',receipt_hash=a['receipt_hash'],audible=False,current_readback_verified=True)
    elif event=='PLAYBACK_START':
        auth();require(s.ledger_state=='RECEIVED' and s.current_readback_verified and s.network and valid_hash(s.receipt_hash) and a.get('receipt_hash')==s.receipt_hash and a.get('local_tts_only') is True and a.get('user_gesture') is True,'playback_unverified_or_external')
        n=replace(s,mode='PLAYING',audible=True)
    elif event=='INTERRUPT_AUDIO':
        # A local user gesture stops playback, never converts it to a project STOP.
        n=replace(s,audible=False,mode='RECEIVED' if s.ledger_state=='RECEIVED' else s.mode)
    elif event=='CANCEL_CAPTURE':
        n=clean(s,'IDLE') if s.mode in ('CAPTURING','DRAFT') else s
    elif event=='BACKGROUND':
        n=replace(clean(s,'UNAVAILABLE'),foreground=False,authorized=False)
    elif event=='FOREGROUND':
        n=replace(clean(s,'UNAVAILABLE'),foreground=True,authorized=False)
    elif event=='REVOKE':
        require(type(a.get('epoch')) is int and a['epoch']>s.epoch,'invalid_revocation')
        n=replace(clean(s,'UNAVAILABLE'),epoch=a['epoch'],authorized=False)
    elif event=='PROJECT_STOP':
        require(a.get('verified_stop_receipt') is True and a.get('user_gesture') is True,'no_stop_authority')
        n=replace(clean(s,'STOPPED'),project_stop=True,authorized=False)
    elif event=='EXTERNAL_ACTION':
        raise Refusal('voice_is_not_effect_authorization')
    else: raise Refusal('unknown_event')
    return invariant(n)
