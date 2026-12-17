"""SABLE's in-memory consumer seam. No launcher, provider, files or host authority.

The caller supplies the pinned private transport and actual Hermes class only
after separate admission. Valid wire shape means *captured*, never correct.
"""
import base64
from copy import deepcopy
from hashlib import sha256
import json
import re
from threading import RLock

import httpx
from client_witness import BASE, KEY, MODEL, MAX_REPLY, require
from hermes_tool_turn import _bind
from tool_witness import _json

INPUT_SHA256 = "459de0af0c37c1989b15f949486b3d924cbc81d5dd008e673ec57f6f742905b3"
CASE_IDS = ("sable_nord", "sable_est")
NAME = "jarvis_sable_facts"
TOOLSET = "jarvis_sable_decision_experiment"
REFERENCE = "sable-pinned-facts"
SCHEMA = {
    "name": NAME,
    "description": "Returns the exact pinned synthetic facts, in memory. No other access.",
    "parameters": {
        "type": "object",
        "properties": {"reference": {"type": "string", "enum": [REFERENCE]}},
        "required": ["reference"],
        "additionalProperties": False,
    },
}
MAX_TOOL_CHARS = 2000
MAX_OUTPUT_TOKENS = 192
WATCHDOG_SECONDS = 295
# Keep the hard cap of the verified Unix transport from the pinned kit.
WIRE_SECONDS = 195
HERMES_BUDGET_SECONDS = 660
SUPERVISOR_SECONDS = 760


def _compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _sha(value):
    return sha256(value).hexdigest()


def _surface(tools, *, name=NAME, schema=SCHEMA):
    require(type(tools) is list and len(tools) == 1, "wrong tool surface")
    entry = tools[0]
    require(type(entry) is dict and entry.get("type") == "function", "not a function surface")
    fn = entry.get("function")
    require(type(fn) is dict and fn.get("name") == name
            and fn.get("parameters") == schema["parameters"], "wrong tool or arguments")


def frozen_input(input_bytes):
    require(type(input_bytes) is bytes and _sha(input_bytes) == INPUT_SHA256,
            "not the exact SABLE input")
    doc = _json(input_bytes)
    require(doc["scope"] == "FICTION_DEV_ONLY_READ_ONLY"
            and tuple(row["id"] for row in doc["cases"]) == CASE_IDS, "wrong scope or cases")
    # Do not put expected answers, records or a prior response in this prompt.
    prompt = (
        f"Appelle exactement une fois {NAME} avec reference={REFERENCE}. "
        "Puis réponds en appliquant strictement ce contrat :\n"
        + _compact({key: doc[key] for key in ("objective", "instructions", "output_contract")})
    )
    tool_value = _compact({"cases": doc["cases"]})
    require(len(tool_value) <= MAX_TOOL_CHARS, "synthetic facts exceed registry return limit")
    return prompt, tool_value


class DecisionCapture(httpx.BaseTransport):
    tool_name = NAME
    toolset = TOOLSET
    tool_schema = SCHEMA
    reference = REFERENCE
    input_sha256 = INPUT_SHA256
    capture_schema = "JARVIS-M02-SABLE-NATIVE-CAPTURE/1"
    input_profile = staticmethod(frozen_input)

    def __init__(self, transport, input_bytes):
        self.transport = transport
        self.prompt, self.tool_value = self.input_profile(input_bytes)
        self.lock = RLock()
        self.state = "start"
        self.attempts = self.calls = 0
        self.pending = False
        self.call_id = None
        self.received = []
        self.native_final = None

    def close(self):
        self.transport.close()

    def lookup(self, args):
        # The complete tool has no other behavior, file handles or network access.
        with self.lock:
            if self.pending or self.state != "requested_tool" or args != {"reference": self.reference}:
                self.state = "invalid"
                require(False, "wrong state or reference")
            self.calls += 1
            self.state = "handled"
            return self.tool_value

    def _call(self, calls, *, match_id=False):
        require(type(calls) is list and len(calls) == 1 and type(calls[0]) is dict,
                "not a single tool call")
        c = calls[0]
        cid, fn = c.get("id"), c.get("function")
        require(c.get("type") == "function" and isinstance(cid, str)
                and re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", cid) and type(fn) is dict
                and fn.get("name") == self.tool_name
                and _json(fn.get("arguments")) == {"reference": self.reference}, "wrong call")
        require(not match_id or cid == self.call_id, "tool call identifier changed")
        return cid

    def _request(self, request, step):
        require(str(request.url) == BASE + "/chat/completions" and request.method == "POST"
                and request.headers.get("authorization") == "Bearer " + KEY, "wrong route")
        raw = request.read()
        require(len(raw) <= MAX_REPLY, "request too large")
        body = _json(raw)
        require(type(body) is dict and body.get("model") == MODEL
                and body.get("stream", False) is False and type(body.get("n", 1)) is int
                and body.get("n", 1) == 1
                and type(body.get("max_tokens")) is int and body["max_tokens"] == MAX_OUTPUT_TOKENS
                and not (body.get("max_completion_tokens") or body.get("max_output_tokens"))
                and not (body.get("functions") or body.get("function_call")), "wrong request budget")
        _surface(body.get("tools"), name=self.tool_name, schema=self.tool_schema)
        messages = body.get("messages")
        require(type(messages) is list and all(type(msg) is dict for msg in messages), "bad messages")
        i = 0
        while i < len(messages) and messages[i].get("role") in ("system", "developer"):
            require(type(messages[i].get("content")) is str
                    and self.tool_value not in messages[i]["content"], "facts leaked into prompt")
            i += 1
        tail = messages[i:]
        require([msg.get("role") for msg in tail] == (
            ["user"] if step == 1 else ["user", "assistant", "tool"]
        ) and tail[0].get("content") == self.prompt, "wrong conversation history")
        if step == 2:
            self._call(tail[1].get("tool_calls"), match_id=True)
            require(tail[1].get("content") in ("", None)
                    and tail[2].get("tool_call_id") == self.call_id
                    and tail[2].get("name", self.tool_name) == self.tool_name
                    and tail[2].get("content") == self.tool_value, "wrong/stale fact payload")
        return raw

    def handle_request(self, request):
        with self.lock:
            self.attempts += 1
            step = self.attempts
            if self.pending or (self.state, step) not in (("start", 1), ("handled", 2)):
                self.state = "invalid"
                require(False, "unexpected wire step")
            self.pending = True
        try:
            raw = self._request(request, step)
            reply = self.transport.handle_request(request)
            try:
                body = reply.read()
                require(len(body) <= MAX_REPLY, "response too large")
                # Freeze exact responses even if refused, malformed, incomplete or incorrect.
                with self.lock:
                    self.received.append((step, _sha(raw), reply.status_code, body))
                require(reply.status_code == 200 and
                        reply.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "application/json",
                        "unexpected HTTP reply")
                result = _json(body)
                require(type(result) is dict and result.get("model") == MODEL, "wrong response model")
                choices = result.get("choices")
                require(type(choices) is list and len(choices) == 1 and type(choices[0]) is dict,
                        "unexpected choices")
                row = choices[0]
                msg = row.get("message")
                require(type(msg) is dict and msg.get("role") == "assistant"
                        and not msg.get("function_call"), "unexpected response shape")
                if step == 1:
                    require(row.get("finish_reason") == "tool_calls" and msg.get("content") in ("", None),
                            "first turn did not request the tool")
                    self.call_id = self._call(msg.get("tool_calls"))
                else:
                    require(row.get("finish_reason") == "stop" and not msg.get("tool_calls")
                            and type(msg.get("content")) is str and msg["content"] != "",
                            "incomplete final turn or second tool call")
                    self.native_final = msg["content"]
                headers = reply.headers
            finally:
                reply.close()
            with self.lock:
                require(self.pending and self.state in ("start", "handled"), "invalidated episode")
                self.state = "requested_tool" if step == 1 else "final"
                self.pending = False
            return httpx.Response(200, headers=headers, content=body)
        except BaseException:
            with self.lock:
                self.pending = False
                self.state = "invalid"
            raise

    def freeze(self, agent_result=None):
        """Freeze only the observation; a distinct witness must score the decision."""
        with self.lock:
            consumed = (
                self.state == "final" and self.attempts == 2 and self.calls == 1
                and isinstance(agent_result, dict) and agent_result.get("completed") is True
                and agent_result.get("api_calls") == 2
                and agent_result.get("final_response") == self.native_final
            )
            return {
                "schema": self.capture_schema,
                "status": "CAPTURED_NOT_SCORED" if consumed else "INCOMPLETE_NOT_SCORED",
                "input_sha256": self.input_sha256,
                "tool_payload_sha256": _sha(self.tool_value.encode("utf-8")),
                "request_attempts": self.attempts,
                "tool_calls": self.calls,
                "raw_replies": [
                    {"step": step, "request_sha256": request_sha, "status": status,
                     "response_sha256": _sha(raw), "response_base64": base64.b64encode(raw).decode("ascii")}
                    for step, request_sha, status, raw in self.received
                ],
                "native_final": self.native_final,
                "score": None,
                "authority_granted": False,
            }


def capture_with_hermes(agent_class, registry, witness):
    """Use only the pinned AIAgent supplied by the separately admitted caller."""
    require(type(witness) is DecisionCapture, "wrong SABLE witness profile")
    return _capture_structured(agent_class, registry, witness)


def _capture_structured(agent_class, registry, witness):
    require(witness.state == "start" and witness.attempts == 0, "expected one clean witness")
    name, toolset, schema = witness.tool_name, witness.toolset, witness.tool_schema
    require(registry.get_entry(name) is None and not registry.get_tool_names_for_toolset(toolset),
            "reserved tool surface already occupied")
    handler = witness.lookup
    registry.register(name, toolset, deepcopy(schema), handler, max_result_size_chars=MAX_TOOL_CHARS)
    agent = None
    try:
        require(getattr(registry.get_entry(name), "handler", None) is handler,
                "native registry did not grant the exact handler")
        agent = _bind(agent_class, witness)(
            base_url=BASE, api_key=KEY, provider="custom", api_mode="chat_completions", model=MODEL,
            max_iterations=2, max_tokens=MAX_OUTPUT_TOKENS, run_budget_seconds=HERMES_BUDGET_SECONDS,
            enabled_toolsets=[toolset], skip_context_files=True, load_soul_identity=False,
            skip_memory=True, skip_background_review=True, save_trajectories=False, quiet_mode=True,
            fallback_model={}, credential_pool=None, checkpoints_enabled=False,
            session_id="jv-sable-" + sha256(witness.tool_value.encode()).hexdigest()[:24],
        )
        _surface(agent.tools, name=name, schema=schema)
        require(agent.valid_tool_names == {name} and agent._disable_streaming is True
                and agent._fallback_chain == [] and agent.provider == "custom"
                and agent.api_mode == "chat_completions" and agent.model == MODEL, "wrong effective agent surface")
        return witness.freeze(agent.run_conversation(witness.prompt, conversation_history=[]))
    finally:
        try:
            if agent is not None:
                agent.close()
        finally:
            try:
                if getattr(registry.get_entry(name), "handler", None) is handler:
                    registry.deregister(name)
            finally:
                witness.close()


def capture_on_admitted_fixture(process, identity, agent_class, registry, log_path, input_bytes):
    """Use a caller-owned fresh server, never start one or confer admission.

    The caller still owes independent process/socket cleanup. The returned bytes
    are an unscored snapshot to freeze before the independent expected is opened.
    """
    return _capture_admitted(process, identity, agent_class, registry, log_path, input_bytes,
                             DecisionCapture, capture_with_hermes)


def _capture_admitted(process, identity, agent_class, registry, log_path, input_bytes, factory, consume):
    import os
    from native_tool_evidence import read_server_log
    from server_generation_witness import reduce_generation
    from server_identity import LiveIdentity
    from verified_unix_transport import IdentifiedFixtureTransport

    require(type(identity) is LiveIdentity, "unexpected model provenance")
    require(os.environ.get("HERMES_API_CALL_STALE_TIMEOUT") == str(WATCHDOG_SECONDS),
            "non-stream watchdog was not set to the frozen value")
    identity.same_process(process)
    initial_log = read_server_log(identity.pid, log_path)
    require(b"| processing task, is_child" not in initial_log, "expected a fresh dedicated fixture")
    transport = IdentifiedFixtureTransport(identity, process, os.geteuid(), count=2, timeout=WIRE_SECONDS)
    witness = factory(transport, input_bytes)
    try:
        frozen = consume(agent_class, registry, witness)
    except Exception as exc:
        # Keep test output even when a refusal/invalid response aborts Hermes.
        # Error messages can include process data, so only a class is projected.
        return {"capture": witness.freeze(), "outcome": "ABORTED_NOT_SCORED",
                "error_class": type(exc).__name__, "cleanup_attested": False}
    try:
        require(frozen["status"] == "CAPTURED_NOT_SCORED", "missing full conversation result")
        pairs = [[row["request_sha256"], row["response_sha256"]] for row in frozen["raw_replies"]]
        require(pairs == transport.verified_pairs(), "output is not bound to the two actual sockets")
        terminal_log = read_server_log(identity.pid, log_path)
        require(terminal_log.startswith(initial_log), "model log reset")
        observed_server = reduce_generation(terminal_log, 2)
        require(len({gen["slot"] for gen in observed_server["generations"]}) == 1, "server slots changed")
        observed_identity = identity.same_process(process)
    except Exception as exc:
        return {"capture": frozen, "outcome": "UNATTESTED_OUTPUT_NOT_SCORED",
                "error_class": type(exc).__name__, "cleanup_attested": False}
    return {"capture": frozen, "outcome": "ATTESTED_OUTPUT_NOT_SCORED",
            "identity": observed_identity, "server": observed_server,
            "cleanup_attested": False}
