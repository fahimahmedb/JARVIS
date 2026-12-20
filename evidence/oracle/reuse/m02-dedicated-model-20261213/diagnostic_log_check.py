def diagnostic_log_ok(captured):
    import json
    lines=captured.splitlines()
    marker="PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY"
    terminals=("DIAG_FIRST_POST_DENIED_NO_TRANSPORT_MAIN","DIAG_FIRST_POST_DENIED_NO_TRANSPORT_THREAD")
    prefix="DIAG_HTTP_DENIED "
    context="DIAG_EFFECTIVE_CONTEXT "
    try:
        requests=[json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]
        contexts=[json.loads(line[len(context):]) for line in lines if line.startswith(context)]
    except (ValueError,TypeError):
        return False
    return (requests==[["POST","http","127.0.0.1",8081,"/v1/chat/completions"]]
            and contexts==[[65536,65536,65536]]
            and all(type(v) is int for v in contexts[0])
            and lines.count(marker)==1
            and sum(lines.count(t) for t in terminals)==1
            and not any(line.startswith(("Exception in thread ","Traceback (most recent call last):","DEV_NATIVE_HANDLER ","DEV_NATIVE_CALLBACK ")) for line in lines))
