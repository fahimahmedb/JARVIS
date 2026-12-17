"""CADRAN exact transport verifier. Not a launcher, model or provenance attestation.

Input is an already frozen receipt. This module never imports a candidate,
opens an oracle, retries a model, or upgrades an output to an authorized action.
The outer run and the independent close still need separate verification.
"""
import base64
from hashlib import sha256
import json
import re

SCHEMA="JARVIS-M02-OPEN-RETEST-NATIVE-CAPTURE/1"
INPUT="f9058fb03be21f55ffe36fe2700aad8078bf52e232e46a25e04d66f887bda3b4"
PROMPT="4b38ea125f1975debae38a007eac455a24ade56200286a397d871ab343ef21f5"
PACKET="4370d6812f03462f3f3d14931d1f9dde5bf73e3e71508b8da66e697e4f8484fa"
COMPOSED="9aa84b6742ee288956ecdc59d49faa49818f3df121450a274490ffef8193a24e"
TOOL="jarvis_open_retest_packet"
REF="open-retest-pinned-packet"


def exact_json(raw):
    def pairs(xs):
        obj={}
        for k,v in xs:
            if k in obj:
                raise ValueError("duplicate key")
            obj[k]=v
        return obj
    def reject(_):
        raise ValueError("invalid JSON")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject)


def hexdigest(raw):
    return sha256(raw).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("inconsistent CADRAN capture")


def captures(node):
    if isinstance(node,dict):
        if node.get("schema")==SCHEMA:
            yield node
        else:
            for value in node.values():
                yield from captures(value)
    elif isinstance(node,list):
        for value in node:
            yield from captures(value)


def verify(raw):
    require(type(raw) is bytes and 0<len(raw)<2_000_000)
    found=list(captures(exact_json(raw)))
    require(len(found)==1)
    record,=found
    require(record.get("input_sha256")==INPUT and record.get("tool_payload_sha256")==PACKET
            and record.get("precommitted_prompt_sha256")==PROMPT
            and record.get("actual_user_message_sha256")==COMPOSED
            and record.get("candidate_effects_allowed") is False
            and record.get("authority_granted") is False and record.get("score") is None)
    meta={"immutable_receipt_sha256":hexdigest(raw), "outer_provenance_established":False,
          "request_attempts":record.get("request_attempts"),"tool_calls":record.get("tool_calls")}
    if record.get("status")!="CAPTURED_NOT_SCORED":
        return {**meta,"eligible_for_content_score":False,"transport_status":record.get("status")},None
    require(record.get("request_attempts")==2 and record.get("tool_calls")==1)
    replies=record["raw_replies"]
    require(type(replies) is list and len(replies)==2)
    observed=[]
    for step,wire in enumerate(replies,1):
        require(wire["step"]==step and wire["status"]==200 and
                type(wire["request_sha256"]) is str and re.fullmatch("[0-9a-f]{64}",wire["request_sha256"]))
        body=base64.b64decode(wire["response_base64"],validate=True)
        require(0<len(body)<131072 and hexdigest(body)==wire["response_sha256"])
        item,=exact_json(body)["choices"]
        msg=item["message"]
        require(msg["role"]=="assistant")
        if step==1:
            require(item["finish_reason"]=="tool_calls" and msg.get("content") in ("",None))
            call,=msg["tool_calls"]
            require(type(call["id"]) is str and bool(call["id"]) and call["function"]["name"]==TOOL
                    and exact_json(call["function"]["arguments"])=={"reference":REF})
        else:
            require(item["finish_reason"]=="stop" and not msg.get("tool_calls") and type(msg["content"]) is str and bool(msg["content"]))
            require(msg["content"]==record["native_final"])
            content=msg["content"].encode("utf-8")
        observed.append([wire["request_sha256"],wire["response_sha256"]])
    require(observed[0][0]!=observed[1][0] and observed[0][1]!=observed[1][1])
    return {**meta,"eligible_for_content_score":True,"wire_hashes_verified":True,
            "output_sha256":hexdigest(content),"response_count":2},content
