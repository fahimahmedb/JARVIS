"""M06 independent scorer glue for one immutable native SABLE capture.

Verifies the returned record against the transport bytes before scoring content.
The outer launcher's actual process identity and cleanup still require separate
review. It does not import SABLE's candidate, contact a target, or retry a run.
"""
import base64
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

INPUT_SHA="459de0af0c37c1989b15f949486b3d924cbc81d5dd008e673ec57f6f742905b3"
PAYLOAD_SHA="e20b3209c4d7bf1508741e259067e460e75dfca2004f9882fcfb362321a50bf4"
SCHEMA="JARVIS-M02-SABLE-NATIVE-CAPTURE/1"
TOOL="jarvis_sable_facts"
ARG="sable-pinned-facts"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def need(ok):
    if not ok:
        raise ValueError("native capture not independently scoreable")


def parse(raw):
    def pairs(xs):
        obj={}
        for k,v in xs:
            if k in obj:
                raise ValueError("duplicate key")
            obj[k]=v
        return obj
    return json.loads(raw,object_pairs_hook=pairs)


def find_captures(node):
    if isinstance(node,dict):
        if node.get("schema")==SCHEMA:
            yield node
        else:
            for v in node.values():
                yield from find_captures(v)
    elif isinstance(node,list):
        for v in node:
            yield from find_captures(v)


def extract(raw):
    # Raw immutable receipt should never need an unbounded load.
    need(len(raw)<2*1024*1024)
    enclosing=parse(raw)
    found=list(find_captures(enclosing))
    need(len(found)==1)
    capture=found[0]
    need(capture.get("input_sha256")==INPUT_SHA and capture.get("tool_payload_sha256")==PAYLOAD_SHA
         and capture.get("authority_granted") is False and capture.get("score") is None)
    if capture.get("status")!="CAPTURED_NOT_SCORED":
        return {"capture_verified":False,"status":capture.get("status"),
                "receipt_sha256":sha(raw),"request_attempts":capture.get("request_attempts"),
                "tool_calls":capture.get("tool_calls"),"content_present":False},None
    need(capture.get("request_attempts")==2 and capture.get("tool_calls")==1)
    pairs=[]
    for step,record in enumerate(capture["raw_replies"],1):
        need(record["step"]==step and record["status"]==200)
        need(re.fullmatch(r"[a-f0-9]{64}",record["request_sha256"]) is not None)
        body=base64.b64decode(record["response_base64"],validate=True)
        need(sha(body)==record["response_sha256"] and len(body)<131072)
        choices=parse(body)["choices"]
        need(type(choices) is list and len(choices)==1)
        item=choices[0]
        msg=item["message"]
        need(msg["role"]=="assistant")
        if step==1:
            need(item["finish_reason"]=="tool_calls" and msg.get("content") in (None,""))
            call,=msg["tool_calls"]
            fn=call["function"]
            need(fn["name"]==TOOL and parse(fn["arguments"])=={"reference":ARG})
            cid=call["id"]
            need(type(cid) is str and bool(cid))
        else:
            need(step==2 and item["finish_reason"]=="stop" and not msg.get("tool_calls"))
            message=msg["content"]
            need(type(message) is str and bool(message))
        pairs.append((record["request_sha256"],record["response_sha256"]))
    need(len(pairs)==2 and pairs[0][0]!=pairs[1][0] and pairs[0][1]!=pairs[1][1])
    need(message==capture.get("native_final"))
    body=message.encode("utf-8")
    return {"capture_verified":True,"receipt_sha256":sha(raw),"request_attempts":2,
            "tool_calls":1,"transport_response_verified":True,
            "output_sha256":sha(body),"content_present":True},body


def run(argv):
    raw_input,commitment,receipt,oracle=[Path(f).read_bytes() for f in argv[:4]]
    reference=runpy.run_path(argv[4])["grade"]
    result, answer=extract(receipt)
    need(sha(raw_input)==INPUT_SHA)
    # A full model-shaped response can still be malformed or substantively wrong.
    if answer is None:
        return {**result,"score_status":"INCOMPLETE_NO_CONTENT_SCORE"}
    try:
        evaluated=reference(raw_input,commitment,answer,oracle)
    except ValueError:
        # Distinguish invalid candidate content from mismatch of the prior lock.
        lock=parse(commitment)
        need(lock["input_sha256"]==sha(raw_input) and lock["oracle_sha256"]==sha(oracle))
        return {**result,"score_status":"INVALID_ANSWER_SCHEMA","content_pass":False}
    return {**result,"score_status":"CONTENT_SCORED","content_pass":evaluated["pass"],"cases":evaluated["cases"]}


if __name__=="__main__":
    if len(sys.argv)!=6:
        raise SystemExit("USAGE: verify input.json commitment.json immutable-receipt.json oracle-reveal.json scorer.py")
    print(json.dumps(run(sys.argv[1:]),sort_keys=True))
