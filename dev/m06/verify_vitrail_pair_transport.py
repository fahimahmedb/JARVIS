"""Offline provenance check for the VITRAIL paired native trace, no oracle supplied.

Retains raw native output bytes exactly; transport and quality are separate.
"""
import base64
import hashlib
import json

EXPECTED={
  "order": [
    "grouped",
    "flat"
  ],
  "arms": {
    "flat": {
      "input_sha256": "8584df5498858dad5d2a7131ac48b3db42468a94647d86896bb2ed235fd646e4",
      "prompt_sha256": "f24ffa3242b8345f901ac1ec4deab3124a84482918bd7fc443f48f06dddf5933",
      "packet_sha256": "25ce33730821185f386ac3eebf8d62f6a8d99ab02e03bfbcf30ab3b71815b7a6",
      "packet_chars": 1660,
      "packet_bytes": 1687
    },
    "grouped": {
      "input_sha256": "4d3082ca16db7eb09d1c17af3f7546fccbc7df2af87ccd7366b661740aefd899",
      "prompt_sha256": "f24ffa3242b8345f901ac1ec4deab3124a84482918bd7fc443f48f06dddf5933",
      "packet_sha256": "37a0a197e4718abc323fdad645cfe5a84b3bcae32cab3fe72186e244a22e5e12",
      "packet_chars": 1609,
      "packet_bytes": 1636
    }
  },
  "source": "0b226d4adb6c24209eef18326e73a6c9e643c79710da712e70f594ec405d147d",
  "policy": "87bab243aff60940ca068a17c954ae6d3dc5a7115982692b69e1687fff787b27",
  "oracle": "9e9444e04a2eeb41898bdffd9c34962f7db3e407d8003efe2107978739161044",
  "common": {
    "common_actual_user_sha256": "dfcf06ec6d57d06050172afaea36fd64453a1c0c8a0b96c7ca4f54308a421ce9",
    "prefix_sha256": "1557a879f348ad921106700e4963fa4c2ed7c8c7ccdb84828973e90a538e3aa2",
    "common_user_chars": 1003,
    "profile_git_blob": "16852f910bfc6c88fd91d16aa3c7749920da706f",
    "model_calls": 0,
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
    need(native["actual_user_message_sha256"]==EXPECTED["common"]["common_actual_user_sha256"],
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
