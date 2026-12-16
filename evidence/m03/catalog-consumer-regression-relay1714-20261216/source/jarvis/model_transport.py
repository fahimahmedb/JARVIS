"""Private subprocess entry point for bounded loopback transport."""
import json
import sys
from .core import Refusal
from .model import LocalBackend,strict_json,LIMIT

def main():
    try:
        raw=sys.stdin.buffer.read(LIMIT+1)
        if len(raw)>LIMIT:raise Refusal("MODEL_TRANSPORT_INPUT_LIMIT")
        msg=strict_json(raw)
        if not isinstance(msg,dict) or set(msg)!={"config","candidates"} or not isinstance(msg["config"],dict) or set(msg["config"])!={"model","port","timeout","max_tokens","wall_timeout"}:
            raise Refusal("MODEL_TRANSPORT_SCHEMA")
        result=LocalBackend(**msg["config"])._transport(msg["candidates"])
        print(json.dumps(result,sort_keys=True))
        return 0
    except (Refusal,OSError,ValueError,TypeError) as exc:
        print(json.dumps({"reason":str(exc)[:120]}))
        return 2
if __name__=="__main__":sys.exit(main())
