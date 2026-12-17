"""Two-POST tool causality witness for the JARVIS DEV fixture, no real data or launcher.

All information exists in memory. This does not read files, open sockets, or enable tools
on Oracle. A caller may use MockTransport (as tested). Provenance of a future live model
and host isolation are independent prerequisites, not properties of this module.
"""
from hashlib import sha256
import json
import re
import secrets
from threading import RLock

import httpx
from client_witness import BASE, KEY, MODEL, MAX_REPLY, WitnessError, require

NAME = "jarvis_fixture_lookup"
TOOLSET = "jarvis_dev_canary"
REFERENCE = "m04-observed-count"
SCHEMA = {
    "name": NAME,
    "description": "Returns only one in-memory synthetic fixture line. No file or network access.",
    "parameters": {
        "type": "object",
        "properties": {"reference": {"type": "string", "enum": [REFERENCE]}},
        "required": ["reference"],
        "additionalProperties": False,
    },
}


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate JSON key")
        out[key] = value
    return out


def _json(raw):
    try:
        return json.loads(raw, object_pairs_hook=_unique_pairs)
    except (ValueError, TypeError) as exc:
        raise WitnessError("invalid or ambiguous JSON") from exc


def _sha(data):
    return sha256(data).hexdigest()


def validate_tool_schema(tools):
    require(isinstance(tools, list) and len(tools) == 1, "wrong tool surface")
    entry = tools[0]
    require(isinstance(entry, dict) and entry.get("type") == "function", "not a function surface")
    fn = entry.get("function")
    require(isinstance(fn, dict) and fn.get("name") == NAME, "unexpected tool")
    p = fn.get("parameters")
    require(isinstance(p, dict) and p.get("type") == "object" and p.get("additionalProperties") is False
            and p.get("required") == ["reference"] and p.get("properties") == SCHEMA["parameters"]["properties"],
            "unexpected tool arguments")


class ToolTurnWitness(httpx.BaseTransport):
    """Only START→request1→tool_call→handler→request2→final→observed is a pass."""
    def __init__(self, transport, count):
        require(type(count) is int and count in (3, 8), "fixture count must be 3 or 8")
        self.transport = transport
        self.lock = RLock()
        self.prompt = (
            f"Call {NAME} exactly once with reference={REFERENCE}. "
            "After the tool reply, return only its content value exactly as text."
        )
        self.fixture = {
            "reference": REFERENCE,
            "content": f"VERIFIE={count} TEMOIN={secrets.token_hex(16)}",
        }
        self.fixture["sha256"] = _sha(self.fixture["content"].encode())
        self.state = "start"
        self.attempts = self.calls = 0
        self.call_id = None
        self.wire = []
        self.pending = False

    def close(self):
        self.transport.close()

    def _fail(self):
        self.state = "invalid"
        self.pending = False

    def lookup(self, args):
        # Intended for Hermes's normal registry handler in the isolated fixture process.
        # Fail before touching anything on an unobserved, duplicate or wrong call.
        with self.lock:
            if self.state != "requested_tool" or args != {"reference": REFERENCE}:
                self._fail()
                raise WitnessError("tool not authorized for this exact step")
            self.calls += 1
            self.state = "handled"
            return json.dumps(self.fixture, sort_keys=True, separators=(",", ":"))

    def _call(self, calls, *, match_id):
        require(isinstance(calls, list) and len(calls) == 1 and isinstance(calls[0], dict),
                "not one tool call")
        c = calls[0]
        fn = c.get("function")
        cid = c.get("id")
        require(c.get("type") == "function" and isinstance(cid, str)
                and re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", cid) and isinstance(fn, dict)
                and fn.get("name") == NAME and _json(fn.get("arguments")) == {"reference": REFERENCE},
                "unexpected tool call, reference, or ID")
        require(not match_id or cid == self.call_id, "tool call identifier changed")
        return cid

    def _request(self, request, step):
        require(str(request.url) == BASE + "/chat/completions" and request.method == "POST"
                and request.headers.get("authorization") == "Bearer " + KEY, "route/credential mismatch")
        raw = request.read()
        require(len(raw) <= MAX_REPLY, "request too large")
        b = _json(raw)
        require(isinstance(b, dict) and b.get("model") == MODEL and b.get("stream", False) is False
                and type(b.get("n", 1)) is int and b.get("n", 1) == 1
                and not (b.get("functions") or b.get("function_call")), "not one JSON completion")
        validate_tool_schema(b.get("tools"))
        m = b.get("messages")
        require(isinstance(m, list) and all(isinstance(v, dict) for v in m), "invalid messages")
        prefix_roles = {"system", "developer"}
        prefix = 0
        while prefix < len(m) and m[prefix].get("role") in prefix_roles:
            require(isinstance(m[prefix].get("content"), str)
                    and self.fixture["content"].split("TEMOIN=", 1)[1] not in m[prefix]["content"],
                    "system context includes a secret fixture value")
            prefix += 1
        tail = m[prefix:]
        expected = ["user"] if step == 1 else ["user", "assistant", "tool"]
        require([v.get("role") for v in tail] == expected and tail[0].get("content") == self.prompt,
                "unexpected conversation history")
        if step == 1:
            require(self.fixture["content"].split("TEMOIN=", 1)[1].encode() not in raw,
                    "fixture secret appeared before the tool call")
        else:
            self._call(tail[1].get("tool_calls"), match_id=True)
            require(tail[1].get("content") in (None, "")
                    and tail[2].get("tool_call_id") == self.call_id
                    and tail[2].get("name", NAME) == NAME
                    and _json(tail[2].get("content")) == self.fixture, "wrong or stale tool result")
        return raw

    def _response(self, response, step):
        require(response.status_code == 200 and
                response.headers.get("content-type", "").split(";")[0].strip().lower() == "application/json"
                and response.headers.get("content-encoding", "identity") == "identity", "unexpected HTTP reply")
        chunks = bytearray()
        for chunk in response.stream:
            require(len(chunks) + len(chunk) <= MAX_REPLY, "reply too large")
            chunks.extend(chunk)
        data = bytes(chunks)
        payload = _json(data)
        require(isinstance(payload, dict) and payload.get("model") == MODEL, "response model alias mismatch")
        c = payload.get("choices")
        require(isinstance(c, list) and len(c) == 1 and isinstance(c[0], dict)
                and c[0].get("finish_reason") == ("tool_calls" if step == 1 else "stop"), "wrong finish reason")
        msg = c[0].get("message")
        require(isinstance(msg, dict) and msg.get("role") == "assistant"
                and not msg.get("function_call"), "incorrect assistant response")
        if step == 1:
            require(msg.get("content") in (None, ""), "interim output not expected")
            self.call_id = self._call(msg.get("tool_calls"), match_id=False)
        else:
            require(not msg.get("tool_calls") and msg.get("content") == self.fixture["content"],
                    "final answer did not use this tool result")
        return data

    def handle_request(self, request):
        with self.lock:
            self.attempts += 1
            step = self.attempts
            if (self.state, step) not in (("start", 1), ("handled", 2)) or self.pending:
                self._fail()
                raise WitnessError("unexpected wire step")
            self.pending = True
        try:
            raw = self._request(request, step)
            response = self.transport.handle_request(request)
            try:
                data = self._response(response, step)
                headers = response.headers
            finally:
                response.close()
            with self.lock:
                require(self.pending, "a concurrent operation invalidated this canary")
                self.wire.append([_sha(raw), _sha(data)])
                self.state = "requested_tool" if step == 1 else "final"
                self.pending = False
            return httpx.Response(200, headers=headers, content=data)
        except BaseException:
            with self.lock:
                self._fail()
            raise

    def observe(self, result):
        with self.lock:
            require(self.state == "final" and self.attempts == 2 and self.calls == 1 and len(self.wire) == 2,
                    "missing two coherent POSTs and their single local handler result")
            require(isinstance(result, dict) and result.get("completed") is True
                    and result.get("api_calls") == 2 and result.get("final_response") == self.fixture["content"],
                    "Hermes final differs from this tool result")
            return {"scope": "tool canary observations only", "wire_calls": 2, "tool_calls": 1,
                    "final_equals_tool_result": True, "fixture_sha256": self.fixture["sha256"],
                    "wire_sha256": [list(x) for x in self.wire]}
