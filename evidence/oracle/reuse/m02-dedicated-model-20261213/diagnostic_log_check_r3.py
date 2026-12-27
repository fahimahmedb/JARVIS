def diagnostic_log_ok(captured):
    import json
    lines=captured.splitlines()
    marker="PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY"
    terminals=("DIAG_FIRST_POST_DENIED_NO_TRANSPORT_MAIN","DIAG_FIRST_POST_DENIED_NO_TRANSPORT_THREAD")
    prefix="DIAG_HTTP_DENIED "
    context="DIAG_EFFECTIVE_CONTEXT "
    wire_prefix="DIAG_WIRE_PROFILE "
    try:
        requests=[json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]
        contexts=[json.loads(line[len(context):]) for line in lines if line.startswith(context)]
        wires=[json.loads(line[len(wire_prefix):]) for line in lines if line.startswith(wire_prefix)]
    except (ValueError,TypeError):
        return False
    return (requests==[["POST","http","127.0.0.1",8081,"/v1/chat/completions"]]
            and contexts==[[65536,0,65536]]
            and len(wires)==1 and isinstance(wires[0],dict)
            and type(wires[0].get("stream_present")) is bool and wires[0].get("stream") is False and type(wires[0].get("max_tokens")) is int
            and {k:v for k,v in wires[0].items() if k!="stream_present"}=={"model":"jarvis-qwen35-4b","stream":False,"max_tokens":384,"tool_names":["lookup_receipt"],"reasoning_effort":"medium","unexpected_fields":[]}
            and all(type(v) is int for v in contexts[0])
            and lines.count(marker)==1
            and sum(lines.count(t) for t in terminals)==1
            and not any(line.startswith(("Exception in thread ","Traceback (most recent call last):","DEV_NATIVE_HANDLER ","DEV_NATIVE_CALLBACK ","DIAG_WIRE_PARSE_ERROR ")) for line in lines))
