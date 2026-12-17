"""One offline contract check: exact SABLE bytes; never starts an actual provider or host."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

import httpx
from sable_decision import (BASE, KEY, MODEL, MAX_OUTPUT_TOKENS, NAME, REFERENCE, SCHEMA,
                            DecisionCapture, capture_with_hermes, frozen_input)


def check_sable_bytes(raw_input):
    def check(t, what):
        if not t: raise AssertionError(what)
    def route(w, tail, **overrides):
        args=dict(model=MODEL,max_tokens=MAX_OUTPUT_TOKENS,stream=False,n=1,
                  tools=[{"type":"function","function":SCHEMA}],messages=[{"role":"user","content":w.prompt}]+tail)
        args.update(overrides)
        return httpx.Request("POST", BASE+"/chat/completions", json=args, headers={"Authorization":"Bearer "+KEY})
    call={"id":"test_id_1","type":"function","function":{"name":NAME,"arguments":json.dumps({"reference":REFERENCE})}}
    def native_reply(reason, msg):
        return json.dumps({"model":MODEL,"choices":[{"finish_reason":reason,"message":msg}]},separators=(",",":")).encode()
    first=native_reply("tool_calls",{"role":"assistant","content":None,"tool_calls":[call]})
    sample="malformed candidate opinion retained verbatim"
    second_ok=native_reply("stop",{"role":"assistant","content":sample})
    events=[]
    def transport(payloads):
        pending=list(payloads)
        return httpx.MockTransport(lambda req: (events.append("wire") or
            httpx.Response(200,headers={"content-type":"application/json"},content=pending.pop(0))))
    def simulate_final(payload, stale=False, extra=False):
        w=DecisionCapture(transport([first,payload]),raw_input)
        w.handle_request(route(w,[]))
        result=w.lookup({"reference":REFERENCE})
        extra_messages=[
          {"role":"assistant","content":None,"tool_calls":[call]},
          {"role":"tool","tool_call_id":"wrong_id" if stale else "test_id_1","content":result}
        ]
        try:
            w.handle_request(route(w,extra_messages))
            if extra: w.handle_request(route(w,extra_messages))
        except ValueError as err:
            return w,err
        return w,None
    def result(w):
        return w.freeze({"completed":True,"api_calls":2,"final_response":sample})
    prompt,facts=frozen_input(raw_input)
    check(len(facts)==1842 and hashlib.sha256(facts.encode()).hexdigest()=="e20b3209c4d7bf1508741e259067e460e75dfca2004f9882fcfb362321a50bf4","payload pin")
    check("records" not in prompt and "K63" not in prompt,"record leaked")
    try: frozen_input(raw_input+b"\n")
    except ValueError: pass
    else: raise AssertionError("altered input accepted")
    w,err=simulate_final(second_ok)
    check(err is None and result(w)["status"]=="CAPTURED_NOT_SCORED"
          and result(w)["score"] is None and result(w)["authority_granted"] is False
          and result(w)["native_final"]==sample,"a bad opinion must be captured, not corrected or scored")
    w,err=simulate_final(b'{"not_complete":')
    r=result(w)
    check(err is not None and r["status"]=="INCOMPLETE_NOT_SCORED"
          and base64.b64decode(r["raw_replies"][1]["response_base64"])==b'{"not_complete":',"malformed raw reply lost")
    baseline=len(events)
    w,err=simulate_final(second_ok,stale=True)
    check(err is not None and len(events)==baseline+1 and w.calls==1,"stale reply reached provider")
    baseline=len(events)
    w,err=simulate_final(second_ok,extra=True)
    check(err is not None and len(events)==baseline+2 and result(w)["status"]=="INCOMPLETE_NOT_SCORED","unexpected third wire request")
    baseline=len(events)
    w=DecisionCapture(transport([]),raw_input)
    try: w.handle_request(route(w,[],max_tokens=193))
    except ValueError: pass
    else: raise AssertionError("changed cap accepted")
    check(len(events)==baseline,"budget failure left transport")
    print("6/6 checks: exact input and facts, preserve failure bytes, reject stale input, extra wire and excess budget.")


def check_sable_connector(raw_input, hermes_dir):
    def deny_net(event,args):
        if event in {"socket.connect","socket.bind","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr"}:
            raise PermissionError("this contract test has no network")
    sys.addaudithook(deny_net)
    sys.path.insert(0,str(hermes_dir))
    from run_agent import AIAgent
    from tools.registry import registry
    reply="FICTITIOUS NON-SCORED VERBATIM CONTROL"
    ids=[]
    def responder(req):
        body=req.json() if hasattr(req,"json") else json.loads(req.read())
        ids.append(hashlib.sha256(req.read()).hexdigest())
        if len(ids) == 1:
            row={"finish_reason":"tool_calls","message":{"role":"assistant","content":None,
                 "tool_calls":[{"id":"call_sable_fixture","type":"function",
                                "function":{"name":NAME,"arguments":json.dumps({"reference":REFERENCE})}}]}}
        elif len(ids) == 2:
            assert body["messages"][-1]["content"]==w.tool_value
            row={"finish_reason":"stop","message":{"role":"assistant","content":reply}}
        else: raise AssertionError("extra model wire")
        return httpx.Response(200,json={"id":"completion_fixture","object":"chat.completion",
                 "model":MODEL,"created":1,"choices":[{"index":0,**row}],
                 "usage":{"prompt_tokens":12,"completion_tokens":8,"total_tokens":20}})
    w=DecisionCapture(httpx.MockTransport(responder),raw_input)
    try:
        receipt=capture_with_hermes(AIAgent,registry,w)
    except Exception:
        print("DIAGNOSTIC",w.state,w.attempts,w.calls,len(w.received))
        raise
    assert receipt["status"]=="CAPTURED_NOT_SCORED", (receipt["status"],w.state,w.attempts,w.calls,len(w.received),w.native_final)
    assert receipt["native_final"]==reply and receipt["score"] is None and not receipt["authority_granted"]
    assert [e["request_sha256"] for e in receipt["raw_replies"]]==ids
    assert registry.get_entry(NAME) is None and len(ids)==2
    print("PASS: pinned AIAgent, simulated provider, one handler, two POST, no scoring, registry clean.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, required=True)
    cli.add_argument("--hermes", type=Path, required=True)
    config = cli.parse_args()
    pinned_bytes = config.input.read_bytes()
    check_sable_bytes(pinned_bytes)
    check_sable_connector(pinned_bytes, config.hermes)
