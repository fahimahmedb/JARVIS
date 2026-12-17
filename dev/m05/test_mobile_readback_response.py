"""M05 DEV receipt-to-HTTP replay through standard Python parsers, no socket."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import hmac
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
import json
import io
from pathlib import Path
import runpy
import secrets
import sys
import threading


HERE=Path(__file__).resolve().parent
RESPONSE=runpy.run_path(str(HERE/"mobile_readback_response.py"))
PUBLICATION=runpy.run_path(str(HERE/"render_m04_publication.py"))
ReadScope,Candidate,read_response,finish_response=(RESPONSE[k] for k in ("ReadScope","Candidate","read_response","finish_response"))
REQUEST="D04-synthetic-readback"
ENDPOINT="/dev/mobile-result"
PIN="6fa261e32f876a0935d02b47aac5a685e942c3f8f6df44c1c3d21690ecbcf706"
BRIDGE="5b280f2d56c9d2593c13dae8d2b3615a26bf642a215e4fcee51591de981f2318"
ARCHIVE="342d1ac156e28ead4d6b127621c6a6ded6bde45b6df712b8b87465387644663e"


class State:
    def __init__(self,body):
        self.body=body
        self.archive=None
        self.token=secrets.token_urlsafe(24)
        self.neighbor_token=secrets.token_urlsafe(24)
        self.scope=ReadScope("fixture-owner",REQUEST,1,1,PIN)
        self.mode="ready"
        self.granted=True
        self.loads=0
        self.lock=threading.RLock()
        self.inside_commit=False

    def authorize(self,header,request_id):
        if self.mode=="auth_fault":
            raise RuntimeError("private-gate-diagnostic")
        if request_id!=REQUEST or not self.granted or type(header) is not str:
            return None
        if not hmac.compare_digest(header,"Bearer "+self.token):
            return None
        return self.scope

    @contextmanager
    def guard(self,authorized):
        with self.lock:
            if self.mode=="late_stop":
                self.scope=replace(self.scope,stopped=True)
            elif self.mode=="late_epoch":
                self.scope=replace(self.scope,stop_epoch=self.scope.stop_epoch+2)
            elif self.mode=="late_revoke":
                self.granted=False
            elif self.mode=="late_recipient":
                self.scope=replace(self.scope,recipient="fixture-neighbor")
            self.inside_commit=True
            try:
                yield authorized()
            finally:
                self.inside_commit=False

    def candidate(self,scope):
        self.loads+=1
        if scope.attempt!=1:
            return None
        if self.mode=="epoch_race":
            self.scope=replace(scope,stop_epoch=scope.stop_epoch+2)
        elif self.mode=="revocation_race":
            self.granted=False
        elif self.mode=="changed_recipient":
            self.scope=replace(scope,recipient="fixture-neighbor")
        elif self.mode=="attempt_race":
            self.scope=replace(scope,attempt=scope.attempt+1)
        elif self.mode=="no_publication":
            return None
        elif self.mode=="historical_substitution":
            return Candidate(scope,self.archive)
        elif self.mode=="wrong_body":
            return Candidate(scope,self.body+b" ")
        elif self.mode=="wrong_scope":
            return Candidate(replace(scope,request_id="fixture-neighbor-request"),self.body)
        elif self.mode=="error":
            raise ValueError("private-local-diagnostic")
        return Candidate(scope,self.body)


class MemoryWire:
    """Transport only byte frames; HTTPConnection/BaseHTTPRequestHandler still parse them."""
    def __init__(self,handler):
        self.handler=handler
        self.outbound=io.BytesIO()

    def sendall(self,data):
        self.outbound.write(data)

    def makefile(self,mode):
        if mode!="rb":
            raise ValueError("Unexpected protocol stream")
        inbox=RequestReply()
        self.handler(self.outbound.getvalue(),("DEV-memory",0),inbox)
        return io.BytesIO(inbox.output)

    def close(self):
        self.outbound.close()


class RequestReply:
    output=b""


class LocalHTTP(HTTPConnection):
    def __init__(self,handler):
        super().__init__("localhost",timeout=3)
        self.memory_handler=handler

    def connect(self):
        self.sock=MemoryWire(self.memory_handler)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def blob(value):
    return hashlib.sha1(f"blob {len(value)}\0".encode()+value).hexdigest()


def expect(check,label):
    if not check:
        raise AssertionError(label)


def frozen_archive(raw):
    expect(type(raw) is bytes and 0<len(raw)<=32_768 and sha(raw)==ARCHIVE,"archived_capsule_identity")
    value=json.loads(raw)
    expect(value["schema"]=="JARVIS-M03-L06-HISTORY-CAPSULE/1" and value["status"]=="HISTORICAL_ONLY_NOT_A_TASK"
           and value["workflow_transition"] is None and "task_id" not in value and value["authority_granted"] is False
           and value["delivery_to_user_established"] is False and value["current_status_established"] is False
           and value["current_stop_established"] is False,"archive_cannot_grant_task")
    brief=PUBLICATION["BRIEF"]
    clean=(json.dumps(value["public_brief"],ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    html=brief["render"](clean,"l06",brief["PIN"]["l06"]).encode()
    expect(b"7 documents et 18" in html and sha(html)!=PIN,"archive_kept_distinct")
    return html


def run(witness,capsule=None):
    ready=PUBLICATION["render"](witness,"nominal",BRIDGE).encode("utf-8")
    absent=PUBLICATION["render"](witness,"interrupted",BRIDGE).encode("utf-8")
    expect(sha(ready)==PIN and b"7 documents et 7" in ready,"source_identity")
    expect(b"Brief non disponible" in absent and b"7 documents" not in absent,"interrupted_source")
    state=State(ready)
    if capsule is not None:
        state.archive=frozen_archive(capsule)
    records={}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.rfile=io.BytesIO(self.request)
            self.wfile=io.BytesIO()
        def finish(self):
            self.server.output=self.wfile.getvalue()
            self.rfile.close()
            self.wfile.close()
        def log_message(self,*args):
            pass
        def do_GET(self):
            request_id=self.headers.get("X-DEV-Request")
            header=self.headers.get("Authorization")
            gate=(lambda:state.authorize(header,request_id)) if self.path==ENDPOINT else lambda:None
            prepared=read_response(request_id,authorized_scope=gate,load_candidate=state.candidate)
            def publish(answer):
                expect(answer.status==404 or state.inside_commit,"authorized_bytes_outside_commit_guard")
                self.send_response_only(answer.status)
                for k,v in answer.headers:
                    self.send_header(k,v)
                self.send_header("Content-Length",str(len(answer.body)))
                self.end_headers()
                self.wfile.write(answer.body)
            finish_response(request_id,prepared,locked_scope=lambda:state.guard(gate),publish=publish)

    def get(name,*,credential=state.token,request=REQUEST,target=ENDPOINT,inm=False):
        headers={"X-DEV-Request":request}
        if credential is not None:
            headers["Authorization"]="Bearer "+credential
        if inm:
            headers["If-None-Match"]='"old-client-cache"'
        conn=LocalHTTP(Handler)
        try:
            conn.request("GET",target,headers=headers)
            response=conn.getresponse()
            body=response.read()
            field=dict(response.getheaders())
            expect(field.get("Cache-Control")=="private, no-store, max-age=0",name+"_cache")
            expect(field.get("Vary")=="Authorization",name+"_vary")
            expect("Set-Cookie" not in field and "ETag" not in field,name+"_no_session_or_cache")
            expect(int(field["Content-Length"])==len(body),name+"_content_length")
            expect("frame-ancestors 'none'" in field["Content-Security-Policy"],name+"_csp")
            expected_body=body==ready
            if not expected_body:
                expect(b"7 documents" not in body and b"private-local-diagnostic" not in body,name+"_safe_body")
            records[name]=dict(http_status=response.status,verified_brief=expected_body,
                               neutral=b"Brief non disponible" in body,sha256=sha(body))
            return response.status,body
        finally:
            conn.close()

    delivered=get("bounded_delivery")
    expect(delivered==(200,ready),"ordinary_fixture_delivery")
    denied=get("no_credential",credential=None)
    expect(denied[0]==404,"anonymous_refusal")
    expect(get("another_recipient",credential=state.neighbor_token)==denied,"recipient_scope")
    expect(get("another_request",request="fixture-neighbor-request")==denied,"request_scope")
    expect(get("wrong_route",target="/dev/unknown")==denied,"route_scope")
    count=state.loads; state.scope=replace(state.scope,stopped=True)
    stopped=get("stop_prevents_even_reading")
    expect(stopped[0]==200 and stopped[1]==RESPONSE["NO_RESULT"] and state.loads==count,"stop_early")
    state.scope=replace(state.scope,stopped=False,stop_epoch=2)
    for mode in ("epoch_race","attempt_race","wrong_scope","wrong_body","error","no_publication"):
        state.scope=ReadScope("fixture-owner",REQUEST,1,2,PIN)
        state.mode=mode
        expect(get(mode)==stopped,mode+"_neutral")
    if state.archive is not None:
        state.scope=ReadScope("fixture-owner",REQUEST,1,2,PIN)
        state.mode="historical_substitution"
        expect(get("historical_capsule_cannot_be_a_live_candidate")==stopped,"archived_capsule_not_published")
    for mode in ("revocation_race","changed_recipient","auth_fault"):
        state.scope=ReadScope("fixture-owner",REQUEST,1,2,PIN)
        state.mode=mode
        expect(get(mode)==denied,mode+"_hidden")
        state.granted=True
        state.scope=replace(state.scope,recipient="fixture-owner")
    for mode in ("late_stop","late_epoch","late_revoke","late_recipient"):
        state.mode=mode
        state.granted=True
        state.scope=ReadScope("fixture-owner",REQUEST,1,3,PIN)
        expect(get(mode)==(stopped if mode in ("late_stop","late_epoch") else denied),mode+"_commit")
    state.granted=True
    state.scope=ReadScope("fixture-owner",REQUEST,1,3,PIN)
    state.mode="ready"
    expect(get("no_304_when_identity_revalidated",inm=True)==(200,ready),"stale_validator")
    state.mode="no_publication"
    expect(get("no_304_when_projection_disappears",inm=True)==stopped,"stale_projection")
    state.granted=False
    expect(get("revoked_no_304",inm=True)==denied,"stale_revoked")
    state.granted=True
    state.mode="ready"
    gate=lambda:state.authorize("Bearer "+state.token,REQUEST)
    prepared=read_response(REQUEST,authorized_scope=gate,load_candidate=state.candidate)
    sinks=[]
    def broken_sink(answer):
        expect(state.inside_commit,"sink_guard")
        sinks.append(answer.status)
        raise OSError("test sink too late")
    try:
        finish_response(REQUEST,prepared,locked_scope=lambda:state.guard(gate),publish=broken_sink)
        expect(False,"failed_sink_not_surfaced")
    except OSError:
        expect(sinks==[200] and not state.inside_commit,"sink_invoked_only_once")
    fixtures={"readback":dict(html=delivered[1].decode(),git_blob=blob(delivered[1])),
              "unavailable":dict(html=stopped[1].decode(),git_blob=blob(stopped[1]))}
    return {"scope":"DEV actual Python HTTP framing and parsing over memory streams, no socket; ephemeral fake credentials; M03/M04 archived synthetic receipt",
            "checks":records,"historical_capsule_checked":state.archive is not None,"failed_sink_not_retried":True,"socket_created":False,"network_listener":False,"physical_iphone":False,
            "webkit":dict(schema="M05-GENERATED-WEBKIT/1",fixtures=fixtures)}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument("--webkit-only",action="store_true")
    modes.add_argument("--capture",action="store_true")
    p.add_argument("--with-capsule",action="store_true",help="Receive exact witness and historical capsule strings as a JSON pair.")
    args=p.parse_args()
    if args.with_capsule:
        serialized=sys.stdin.buffer.read(66_561)
        expect(0<len(serialized)<=66_560,"invalid_pair_size")
        pair=json.loads(serialized.decode("utf-8"))
        expect(type(pair) is dict and set(pair)=={"witness","capsule"}
               and all(type(v) is str for v in pair.values()),"invalid_pair")
        result=run(pair["witness"].encode("utf-8"),pair["capsule"].encode("utf-8"))
    else:
        result=run(sys.stdin.buffer.read(32769))
    print(json.dumps(result["webkit"] if args.webkit_only else result if args.capture else {k:v for k,v in result.items() if k!="webkit"},ensure_ascii=False))
