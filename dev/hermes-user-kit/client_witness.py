"""Private-UDS, one-request client seam for Hermes @750c82d8. Not an OCI launcher.
Requires an independently admitted user-space fixture; never creates a socket or model.
The receipt attests client observations only, not the server executable/weights or job.
"""
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import threading

import httpx

MODEL = "jarvis-qwen35-4b"
BASE = "http://jarvis.invalid/v1"
KEY = "jarvis-local-fixture"
MAX_REPLY = 256 * 1024


class WitnessError(ValueError):
    pass


def require(ok, msg):
    if not ok:
        raise WitnessError(msg)


def uds_transport(path):
    """For an existing, exclusively owned fixture; no TCP fallback."""
    p = Path(path)
    require(p.is_absolute() and p == p.resolve(strict=True), "socket path not canonical")
    directory, sock = p.parent.stat(), p.lstat()
    require(stat.S_ISDIR(directory.st_mode) and directory.st_uid == os.geteuid()
            and directory.st_mode & 0o077 == 0, "socket parent is not private")
    require(stat.S_ISSOCK(sock.st_mode) and sock.st_uid == os.geteuid(), "not the user's socket")
    return httpx.HTTPTransport(uds=str(p), retries=0, trust_env=False)


class Witness(httpx.BaseTransport):
    """Observe exactly one non-streamed/no-tool OpenAI-compatible exchange."""
    def __init__(self, transport):
        self.transport = transport
        self.marker = "JARVIS_" + secrets.token_hex(12)
        self.prompt = "Return only this exact text: " + self.marker
        self.attempts = 0
        self.invalid = False
        self.hashes = None

    def close(self):
        self.transport.close()

    def handle_request(self, request):
        self.attempts += 1
        require(not self.invalid and self.attempts == 1, "more than one request")
        self.invalid = True
        require(str(request.url) == BASE + "/chat/completions" and request.method == "POST",
                "unexpected endpoint or method")
        require(request.headers.get("authorization") == "Bearer " + KEY, "non-fixture credential")
        raw = request.read()
        require(len(raw) <= 256 * 1024, "request too large")
        body = json.loads(raw)
        require(isinstance(body, dict) and body.get("model") == MODEL, "wrong or missing model")
        require(body.get("stream", False) is False and body.get("n", 1) == 1, "not one JSON completion")
        require(not any(body.get(k) for k in ("tools", "functions", "function_call")) and
                body.get("tool_choice") in (None, "none"), "tools requested")
        messages = body.get("messages")
        require(isinstance(messages, list) and bool(messages)
                and isinstance(messages[-1], dict) and messages[-1].get("role") == "user"
                and messages[-1].get("content") == self.prompt, "fresh synthetic prompt absent")
        require(all(isinstance(m, dict) and m.get("role") in ("developer", "system")
                    and isinstance(m.get("content"), str) for m in messages[:-1]), "nonempty conversation history")
        response = self.transport.handle_request(request)
        try:
            require(response.status_code == 200 and
                    response.headers.get("content-type", "").split(";")[0].strip().lower() == "application/json",
                    "unexpected HTTP reply")
            require(response.headers.get("content-encoding", "identity") == "identity", "encoded reply not supported")
            chunks = bytearray()
            for chunk in response.stream:
                require(len(chunks) + len(chunk) <= MAX_REPLY, "reply too large")
                chunks.extend(chunk)
            data = bytes(chunks)
            payload = json.loads(data)
            require(isinstance(payload, dict) and payload.get("model") == MODEL, "response model alias mismatch")
            choices = payload.get("choices")
            require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict)
                    and choices[0].get("finish_reason") == "stop", "incomplete/ambiguous completion")
            msg = choices[0].get("message")
            require(isinstance(msg, dict) and msg.get("role") == "assistant" and
                    msg.get("content") == self.marker and not msg.get("tool_calls") and
                    not msg.get("function_call"), "response is not the expected no-tool marker")
            self.hashes = [hashlib.sha256(v).hexdigest() for v in (raw, data)]
            self.invalid = False
            return httpx.Response(200, headers=response.headers, content=data)
        finally:
            response.close()

    def observe_hermes(self, agent, result):
        require(not self.invalid and self.attempts == 1 and self.hashes is not None, "no single verified exchange")
        require(getattr(agent, "tools", None) == [] and getattr(agent, "valid_tool_names", None) in ([], set(), ()),
                "agent not a no-tool fixture")
        require(isinstance(result, dict) and result.get("completed") is True
                and type(result.get("api_calls")) is int and result["api_calls"] == 1
                and result.get("final_response") == self.marker, "Hermes final differs from wire result")
        return {"scope": "client observations only", "wire_calls": 1, "final_equals_wire": True,
                "request_sha256": self.hashes[0], "response_sha256": self.hashes[1]}


def bind_primary_client(agent_cls, witness):
    """Hermes custom-provider constructor seam; not a sandbox or permission grant."""
    lock = threading.Lock()
    phases = set()

    class BoundAgent(agent_cls):
        def _create_openai_client(self, client_kwargs, *, reason, shared):
            require(getattr(self, "provider", None) == "custom", "alternative provider")
            phase = (reason, shared)
            init = ("agent_init", True)
            request = ("chat_completion_request", False)
            require(phase in (init, request), "no retry/rebuild or alternate request type")
            require(str(client_kwargs.get("base_url", "")).rstrip("/") == BASE
                    and client_kwargs.get("api_key") == KEY and "http_client" not in client_kwargs,
                    "foreign client configuration")
            # Pinned Hermes normally allocates a separate request-local SDK client.
            # Both clients are constrained by the exact same one-wire-call witness.
            with lock:
                require(phase not in phases and (phase == init or init in phases),
                        "duplicate client/retry or uninitialized primary client")
                phases.add(phase)
            client = httpx.Client(transport=witness, trust_env=False, follow_redirects=False,
                                  timeout=httpx.Timeout(120, connect=5))
            try:
                return super()._create_openai_client(
                    {**client_kwargs, "http_client": client, "max_retries": 0}, reason=reason, shared=shared)
            except BaseException:
                client.close()
                raise
    return BoundAgent
