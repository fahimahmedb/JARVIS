"""Bounded local probe of the PR95 JSON underflow/logging boundary; no network."""
import json
import math
import platform
from decimal import Decimal

SOURCE_BLOB = "91402a43d730c80a4c4a4aa6f157898a72b75329"

class Block(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise Block(reason)

def strict_json(s):
    # Exact PR95 implementation from tools/qwen_tool_gate.py at SOURCE_BLOB.
    def pairs(xs):
        d = {}
        for k, v in xs:
            if k in d:
                raise Block("DUPLICATE_JSON_KEY")
            d[k] = v
        return d
    def constant(_):
        raise Block("NONFINITE_JSON")
    return json.loads(s, object_pairs_hook=pairs, parse_constant=constant)

def strict_json_with_overflow_guard(s):
    # Exact scratch guard proposed by the prior M02 addendum.
    def pairs(xs):
        d = {}
        for k, v in xs:
            if k in d:
                raise Block("DUPLICATE_JSON_KEY")
            d[k] = v
        return d
    def constant(_):
        raise Block("NONFINITE_JSON")
    def finite_float(token):
        value = float(token)
        if not math.isfinite(value):
            raise Block("NONFINITE_JSON")
        return value
    return json.loads(s, object_pairs_hook=pairs, parse_constant=constant,
                      parse_float=finite_float)

def message(body, finish):
    require(isinstance(body, dict) and body.get("model") == "jarvis-qwen35-4b",
            "RESPONSE_MODEL_MISMATCH")
    choices = body.get("choices")
    require(isinstance(choices, list) and len(choices) == 1, "CHOICE_COUNT")
    item = choices[0]
    require(isinstance(item, dict) and item.get("finish_reason") == finish,
            "FINISH_REASON")
    msg = item.get("message")
    require(isinstance(msg, dict) and msg.get("role") == "assistant", "MESSAGE_ROLE")
    return msg

def final(body, expected):
    # Exact PR95 implementation from tools/qwen_tool_gate.py at SOURCE_BLOB.
    m = message(body, "stop")
    require(not m.get("tool_calls"), "UNEXPECTED_FINAL_TOOL")
    require(isinstance(m.get("content"), str) and m["content"].strip() == expected,
            "FINAL_CONTENT")

def check_slots(slots):
    # Exact PR95 implementation from tools/qwen_tool_gate.py at SOURCE_BLOB.
    require(isinstance(slots, list) and len(slots) == 1, "SLOT_COUNT")
    require(isinstance(slots[0], dict), "SLOT_ENTRY")
    n = slots[0].get("n_ctx")
    require(type(n) is int and n >= 64000, "CONTEXT_TOO_SMALL")
    return n

def main():
    raw = ('{"model":"jarvis-qwen35-4b","choices":[{"finish_reason":"stop",'
           '"message":{"role":"assistant","content":"PARK"}}],'
           '"usage":{"ratio":1e-324}}')
    results = {}
    for name, parser in (("original", strict_json),
                         ("overflow_guard", strict_json_with_overflow_guard)):
        body = parser(raw)
        final(body, "PARK")
        emitted = json.dumps(body, sort_keys=True, ensure_ascii=False)
        ratio = body["usage"]["ratio"]
        require(ratio == 0.0, "EXPECTED_UNDERFLOW_TO_ZERO")
        require('"ratio": 0.0' in emitted, "EXPECTED_LOG_NORMALIZATION")
        results[name] = {
            "parse": "ACCEPT",
            "ratio_type": type(ratio).__name__,
            "ratio_value": repr(ratio),
            "finite": math.isfinite(ratio),
            "decimal_input_nonzero": Decimal("1e-324") != 0,
            "final_verdict": "PARK_ACCEPTED",
            "emitted_ratio": "0.0",
            "raw_numeric_token_preserved": False,
        }
    try:
        check_slots(strict_json_with_overflow_guard('[{"n_ctx":1e-324}]'))
    except Block as exc:
        slot_result = str(exc)
    else:
        raise AssertionError("underflowed n_ctx must not satisfy the exact-int slot gate")
    boundaries = {}
    for token in ("1e-323", "5e-324", "1e-324", "0e-9999"):
        value = strict_json_with_overflow_guard('{"v":' + token + '}')["v"]
        boundaries[token] = {"parsed": repr(value), "finite": math.isfinite(value),
                             "decimal_nonzero": Decimal(token) != 0}
    print(json.dumps({
        "source_blob": SOURCE_BLOB,
        "python": platform.python_version(),
        "network": "NOT_USED",
        "results": results,
        "slot_n_ctx_underflow": slot_result,
        "boundaries": boundaries,
        "verdict": "PASS_SCOPE_UNDERFLOW_LOGGING_BOUNDARY",
        "finding": "NONZERO_JSON_UNDERFLOW_CAN_BE_LOGGED_AS_ZERO_WITHOUT_CHANGING_FINAL_MESSAGE_VERDICT",
        "limits": ["not a full run() execution", "no Qwen/Hermes/Oracle/Quant", "no source modification"],
    }, sort_keys=True, separators=(",", ":")))

if __name__ == "__main__":
    main()
