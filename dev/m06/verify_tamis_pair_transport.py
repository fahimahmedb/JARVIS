"""Offline provenance check for the TAMIS paired native trace, no oracle supplied.

Retains raw native output bytes exactly; transport and quality are separate.
"""
import base64
import hashlib
import json

EXPECTED={
  "order": [
    "grouped_baseline",
    "branch_anchor_candidate"
  ],
  "arms": {
    "grouped_baseline": {
      "input_sha256": "6683eaebca06d83d650f22c04bcde54e10e3435a7d8edd30541b265098e197ae",
      "prompt_sha256": "2d33ceb52d0ecf9bc93f25ee0fd62c449de0325c1e4dd4040f387d575e7150c3",
      "packet_sha256": "ff74e2fffc86b8c7e1f79150300a45189c1dd576a57ba20b81bdedd56e519b94",
      "packet_chars": 1565,
      "packet_bytes": 1608,
      "actual_prompt": "59bd4827730fec88cf83ae06c623e484b479463c7da9459c4d300fb25fba1989"
    },
    "branch_anchor_candidate": {
      "input_sha256": "428d7c24ddcb30b420dd7d92b9e43b927c9dd6043a0d2939990f9a02106365ef",
      "prompt_sha256": "7c268f1408ceb2050c5d99fa0b673e3f289f1bbcf12ce4caecc3127bde05ce76",
      "packet_sha256": "ff74e2fffc86b8c7e1f79150300a45189c1dd576a57ba20b81bdedd56e519b94",
      "packet_chars": 1565,
      "packet_bytes": 1608,
      "actual_prompt": "d848f18917cca121b380e3bf52b65a490b581be8ae2996289a6b3185b2e51458"
    }
  },
  "source": "cf5f3468daee0024b0e209a29feec53402cf5bd718205c46aba7572aff75deee",
  "policy": "a6a9b555635d15d2b6ec7be29a784737e15912d6902d3a9ce905698a7b7f3822",
  "oracle": "7adc1e9f00199a42bc46fd271e506cced4d3e532862986d70632c3cf309dfa98",
  "common": {
    "tool_name": "jarvis_open_retest_packet",
    "tool_ref": "open-retest-pinned-packet"
  }
}
def sha(b):
    return hashlib.sha256(b).hexdigest()

def need(value,message):
    if not value:
        raise ValueError(message)

def strict_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise ValueError("duplicate key")
        out[key]=value
    return out

def obj(raw):
    return json.loads(raw.decode("utf-8"),object_pairs_hook=strict_pairs)

def check_native_arm(which, envelope, *, verify_limit=True):
    arm=EXPECTED["arms"][which]
    native=envelope["capture"]
    need(native["input_sha256"]==arm["input_sha256"] and native["precommitted_prompt_sha256"]==arm["prompt_sha256"],
         "different exact input or precommitted prompt")
    need(native["actual_user_message_sha256"]==arm["actual_prompt"],
         "different effective user prompt")
    need(native["tool_payload_sha256"]==arm["packet_sha256"],"different tool packet")
    need(native["score"] is None and native["authority_granted"] is False
         and native["candidate_effects_allowed"] is False,"author score or permission in raw capture")
    raw_http=native["raw_replies"]
    need(isinstance(raw_http,list) and len(raw_http)<=2 and native["request_attempts"]<=2 and native["tool_calls"]<=1,
         "transport budget exceeded")
    checked=[]
    for step,record in enumerate(raw_http,1):
        wire=base64.b64decode(record["response_base64"],validate=True)
        need(sha(wire)==record["response_sha256"] and record["step"]==step,"response digest or step mismatch")
        if record["status"]==200:
            result=obj(wire); need(len(result["choices"])==1,"unexpected output count")
            checked.append((result,result["choices"][0]))
    final=native["native_final"]
    if final is None:
        return None,{"arm":which,"raw_available":False,"http_statuses":[e["status"] for e in raw_http],
                     "native_attempts":native["request_attempts"],"in_memory_calls":native["tool_calls"]}
    need(type(final) is str and len(raw_http)==len(checked)==2 and native["request_attempts"]==2
         and native["tool_calls"]==1,"final text not bound to a two-stage normalized supplier envelope")
    tool=checked[0][1]
    result,last=checked[1]
    calls=tool["message"].get("tool_calls",[])
    need(tool["finish_reason"]=="tool_calls" and len(calls)==1 and calls[0]["function"]["name"]==EXPECTED["common"]["tool_name"]
         and json.loads(calls[0]["function"]["arguments"],object_pairs_hook=strict_pairs)
             =={"reference":EXPECTED["common"]["tool_ref"]},"wrong actual tool in source HTTP")
    need(last["message"].get("content")==final and not last["message"].get("tool_calls"),
         "capture final differs from exact model response")
    raw=final.encode("utf-8")
    identity=envelope["identity"]
    need(identity["private_socket_peer_matches_process"] is True and identity["verified_model_is_mapped_by_process"] is True,
         "no independent model/socket association")
    generation=envelope["server"]["generations"]
    need(len(generation)==2 and envelope["server"]["completed_tasks"]==2,"ambiguous server task association")
    tokens=result["usage"]["completion_tokens"]
    if verify_limit:
        need(type(tokens) is int and 0<=tokens<=192 and tokens==generation[-1]["generated_tokens"],
             "different output limit or usage record")
    return raw,{"arm":which,"raw_available":True,"raw_sha256":sha(raw),"bytes":len(raw),
                "native_attempts":native["request_attempts"],"in_memory_calls":native["tool_calls"],
                "http_statuses":[e["status"] for e in raw_http],"final_generated_tokens":tokens,
                "server_generations_truncated":[g["truncated"] for g in generation],
                "finish_reason":last["finish_reason"],"model_sha256":identity["model_sha256"],
                "runtime_sha256":identity["runtime_sha256"],"model_alias":result["model"],
                "system_fingerprint":result.get("system_fingerprint"),"cleanup_attested":envelope.get("cleanup_attested"),
                "request_response_pairs":[[row["request_sha256"],row["response_sha256"]] for row in raw_http]}

def comparable(by_arm):
    if set(by_arm)!=set(EXPECTED["order"]):
        return False
    rows=[by_arm[arm] for arm in EXPECTED["order"]]
    return (all(row.get("raw_available") and row.get("cleanup_attested") is True for row in rows)
            and all(rows[0][key]==rows[1][key] for key in ("model_sha256","runtime_sha256","system_fingerprint")))
