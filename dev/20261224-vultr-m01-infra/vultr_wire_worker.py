#!/usr/bin/env python3
"""Private bounded wire child; no credentials in argv, result, stderr, or file.
Trusted parent alone may pass a key FD and authorize a dispatch.
"""
import sys,time,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import vultr_protocol as P
import vultr_transport as T
def main():
    try:
        raw=sys.stdin.buffer.read(1_048_577);P.need(len(raw)<=1_048_576,"WORKER_REQUEST_BOUND")
        x=P.parse(raw);P.need(set(x)=={"operation","path","body","key_fd","key_sha256","deadline","cafile"},"WORKER_REQUEST_FIELDS")
        deadline=float(x["deadline"]);P.need(time.monotonic()<deadline,"WORKER_WALL_OR_STOP")
        w=T.HTTPWire(key_fd=x["key_fd"],expected_key_sha256=x["key_sha256"],verified_host_factory=True,cafile=x["cafile"])
        if x["operation"]=="GET":
            P.need(x["body"] is None,"WORKER_GET_BODY")
            value=w.get(x["path"],deadline=deadline,cancelled=lambda:False)
        elif x["operation"]=="POST":
            P.need(x["path"]=="/v1/messages" and type(x["body"]) is dict and x["body"].get("model")==P.ALIAS,"WORKER_POST_ROUTE")
            value=w.stream(x["body"],deadline=deadline,cancelled=lambda:False)
        else:raise P.Stop("WORKER_OPERATION_DENIED")
        out=P.canon({"ok":True,"value":value}).encode();P.need(len(out)<=16*1024*1024,"WORKER_OUTPUT_BOUND")
        sys.stdout.buffer.write(out);return 0
    except Exception as e:
        code=str(e) if isinstance(e,P.Stop) else "WORKER_INTERNAL_FAILURE"
        if not re.fullmatch("[A-Z0-9_]{1,120}",code):code="WORKER_PROTOCOL_FAILURE"
        sys.stdout.write(P.canon({"ok":False,"code":code}));return 0
if __name__=="__main__":sys.exit(main())
