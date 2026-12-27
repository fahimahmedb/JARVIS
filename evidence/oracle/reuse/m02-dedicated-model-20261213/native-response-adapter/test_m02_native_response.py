"""Targeted integration witness: two native archived responses, not raw HTTP."""
import hashlib
import json
import os
import platform
from pathlib import Path
from m02_native_response import completion_text

ALIAS = "jarvis-qwen35-4b"
FIRST = br'''{"choices": [{"finish_reason": "tool_calls", "index": 0, "message": {"role": "assistant", "content": "", "tool_calls": [{"type": "function", "function": {"name": "lookup_receipt", "arguments": "{\"lot\":\"LOT-A\"}"}, "id": "mf9evJDnVskkniOlzXbVHcOwV4T3Okmd"}]}}], "created": 1797178903, "model": "jarvis-qwen35-4b", "system_fingerprint": "b11742-4c3c5810f", "object": "chat.completion", "usage": {"completion_tokens": 28, "prompt_tokens": 844, "total_tokens": 872, "prompt_tokens_details": {"cached_tokens": 0}}, "id": "chatcmpl-P5LSV6mWztCHC8TyjkdujwP33YYOquSm", "timings": {"cache_n": 0, "prompt_n": 844, "prompt_ms": 61815.291, "prompt_per_token_ms": 73.24086611374408, "prompt_per_second": 13.65357966202893, "predicted_n": 28, "predicted_ms": 5213.811, "predicted_per_token_ms": 193.1041111111111, "predicted_per_second": 5.178553652980517}}'''
SECOND = br'''{"choices": [{"finish_reason": "stop", "index": 0, "message": {"role": "assistant", "content": "PASS:42972842d7fe14b8ffec1325cf50f92ad8cd898d8330364ea011e40e4da6fc64"}}], "created": 1797178921, "model": "jarvis-qwen35-4b", "system_fingerprint": "b11742-4c3c5810f", "object": "chat.completion", "usage": {"completion_tokens": 58, "prompt_tokens": 954, "total_tokens": 1012, "prompt_tokens_details": {"cached_tokens": 871}}, "id": "chatcmpl-lbOGV67Do2FCXw5kSaR3JMJRDvtsupa2", "timings": {"cache_n": 871, "prompt_n": 83, "prompt_ms": 6825.22, "prompt_per_token_ms": 82.23156626506024, "prompt_per_second": 12.160780165328003, "predicted_n": 58, "predicted_ms": 11114.819, "predicted_per_token_ms": 194.9968245614035, "predicted_per_second": 5.128288638798347}}'''


def fnv(raw):
    h = 2166136261
    for c in raw:
        h = ((h ^ c) * 16777619) & 0xffffffff
    return h


def check(raw, status, http=200):
    r = completion_text(raw, model=ALIAS, http_status=http)
    assert r["status"] == status and r["execution_authorized"] is False, r["status"]
    if status != "TEXT_ONLY":
        assert "text" not in r and "response_sha256" not in r
    print("CASE", status)
    return r


print("PRIMARY", os.getpid(), platform.python_version())
for raw, size, pin in [(FIRST, 846, 0xd38694d1), (SECOND, 757, 0x59aaa724)]:
    assert len(raw) == size and fnv(raw) == pin
    print("ARCHIVE_EXCERPT", size, hex(pin), hashlib.sha256(raw).hexdigest())
check(FIRST, "TOOL_REPLY")
r = check(SECOND, "TEXT_ONLY")
assert r["text"] == b"PASS:42972842d7fe14b8ffec1325cf50f92ad8cd898d8330364ea011e40e4da6fc64"
assert r["envelope_sha256"] != r["response_sha256"]
print("ARCHIVE_TEXT_HASH", r["response_sha256"])
# The historical reply is not a B/E list; extraction does not make it one.
try:
    json.loads(r["text"])
except ValueError:
    print("ARCHIVE_NOT_BE_PROPOSAL")
else:
    raise AssertionError("archive mislabeled")

# New fixtures target the adapter boundary, not the model or Astra's oracle.
def changed(change):
    b = json.loads(SECOND)
    change(b)
    return json.dumps(b, ensure_ascii=True).encode()

check(changed(lambda b: b.update(model="other")), "MODEL_DRIFT")
check(SECOND, "HTTP_FAILURE", 503)
check(changed(lambda b: b.update(error={"message": "failure"})), "PROVIDER_ERROR")
check(changed(lambda b: b["choices"].append(b["choices"][0])), "AMBIGUOUS_CHOICE")
check(changed(lambda b: b["choices"][0].update(index=False)), "AMBIGUOUS_CHOICE")
check(changed(lambda b: b["choices"][0].update(finish_reason="length")), "INCOMPLETE")
check(changed(lambda b: b["choices"][0]["message"].update(tool_calls=[{}])), "TOOL_REPLY")
check(changed(lambda b: b["choices"][0]["message"].update(function_call={})), "TOOL_REPLY")
check(changed(lambda b: b["choices"][0]["message"].update(refusal="no")), "REFUSAL")
check(changed(lambda b: b["choices"][0]["message"].update(content="x"*4097)), "TEXT_LIMIT")
check(changed(lambda b: b["choices"][0]["message"].update(content="\ud800")), "INVALID_ENVELOPE")
check(SECOND[:-1] + b', "model": "other"}', "INVALID_ENVELOPE")
check(SECOND[:-1] + b', "extra": 1e999}', "INVALID_ENVELOPE")
text = ' ["X","Y"]\n'
r = check(changed(lambda b: b["choices"][0]["message"].update(content=text)), "TEXT_ONLY")
assert r["text"] == text.encode() and r["response_sha256"] == hashlib.sha256(text.encode()).hexdigest()
assert json.loads(r["text"]) == ["X", "Y"]
print("PASS_SCOPE_M02_NATIVE_RESPONSE_ADAPTER_ONLY", 16)
for name in ("m02_native_response.py", "test_m02_native_response.py"):
    b = (Path(__file__).parent / name).read_bytes()
    print("PIN", name, len(b), hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest(), hashlib.sha256(b).hexdigest())
