"""DEV adapter for an already observed, buffered no-tool B/E HTTPX exchange.

No network/send/read, retry, model, persistence, dispatch or authority. The
admitted transport must capture the request BEFORE send and retain the actual
response; the existing controller supplies independent expected pins, attempt
identity and authority. Object identity and hashes are consistency checks, not
transport authentication. Response bytes are decoded HTTP entity bytes, not
raw TCP/TLS or a reserialized JSON transcript. No header is copied or logged;
the short-lived request reference can contain headers and stays controller-only.
"""
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
import re

import httpx
from m02_native_response import completion_text, _pairs, _finite, _constant

MAX_REQUEST = 1024**2
MAX_RESPONSE = 8 * 1024**2
IDENTITY = ("mission", "run", "attempt", "arm", "scope", "turn")


def _hash(raw):
    return sha256(raw).hexdigest()


def _pin(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class RequestCapture:
    request: httpx.Request = field(repr=False)
    body: bytes = field(repr=False)
    url: str = field(repr=False)
    identity: tuple = field(repr=False)


def capture_request(request, observed_identity):
    """Existing trusted send boundary only; capturing does not authorize send."""
    if type(request) is not httpx.Request or request.method != "POST":
        raise ValueError("REQUEST_SHAPE")
    try:
        raw = request.content
    except httpx.RequestNotRead as exc:
        raise ValueError("UNBUFFERED_REQUEST") from exc
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_REQUEST:
        raise ValueError("REQUEST_SIZE")
    if (type(observed_identity) is not tuple or len(observed_identity) != 6
            or any(type(v) is not str or not v.strip() or len(v) > 256
                   for v in observed_identity[:5])
            or observed_identity[3] not in ("B", "E")
            or not _pin(observed_identity[4])
            or type(observed_identity[5]) is not int
            or observed_identity[5] not in (0, 1)):
        raise ValueError("ATTEMPT_IDENTITY")
    return RequestCapture(request, raw, str(request.url), observed_identity)


def _profile(raw, model, turn):
    body = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                      parse_float=_finite, parse_constant=_constant)
    if (type(body) is not dict or type(model) is not str or not model
            or body.get("model") != model or body.get("stream", False) is not False
            or body.get("tools", []) != [] or body.get("tool_choice", "none") != "none"
            or any(k in body for k in ("functions", "function_call", "stream_options"))):
        return False
    if "parallel_tool_calls" in body and body["parallel_tool_calls"] is not False:
        return False
    messages = body.get("messages")
    if type(messages) is not list or not 1 <= len(messages) <= 64:
        return False
    roles = {"system", "developer", "user"} | ({"assistant"} if turn == 1 else set())
    return (all(type(m) is dict and set(m) == {"role", "content"}
                and type(m["role"]) is str and m["role"] in roles
                and type(m["content"]) is str for m in messages)
            and messages[-1]["role"] == "user")


def bind_feedback_exchange(capture, response, expected, *, expected_url,
                           expected_envelope_sha256, model, well_formed,
                           allowed, dispatched):
    """Bind captured bytes to existing Astra Attempt, never construct authority.

    expected comes from controller-owned state. expected_envelope_sha256 is an
    independently retained transport receipt for this attempt; not a digest
    inferred from the response passed here. The exact expected prompt pin for
    turn 1 must bind the previous answer and feedback upstream. Session/no-tool
    policy and dispatched count are independently observed, not model reports.
    Caller still invokes feedback_turn and its native atomic consume separately.
    """
    def fail(status):
        return {"status": status, "execution_authorized": False}

    if allowed is False:
        return fail("STOP")
    if (allowed is not True or type(dispatched) is not int or dispatched != 0
            or not well_formed(expected) or not _pin(expected_envelope_sha256)
            or type(capture) is not RequestCapture or type(response) is not httpx.Response
            or type(expected_url) is not str):
        return fail("UNBOUND_EXCHANGE")
    try:
        if capture.identity != tuple(getattr(expected, name) for name in IDENTITY):
            return fail("ATTEMPT_DRIFT")
        request = capture.request
        if (type(request) is not httpx.Request or type(capture.body) is not bytes
                or not 1 <= len(capture.body) <= MAX_REQUEST
                or response.request is not request or response.history
                or request.method != "POST" or capture.url != expected_url
                or str(request.url) != capture.url or request.content != capture.body):
            return fail("EXCHANGE_DRIFT")
        if _hash(capture.body) != expected.prompt_sha256:
            return fail("REQUEST_PIN_DRIFT")
        if not _profile(capture.body, model, expected.turn):
            return fail("REQUEST_PROFILE")
        # Do not call response.read()/iter_bytes(): this adapter is IO-free.
        if not response.is_stream_consumed or not response.is_closed:
            return fail("UNBUFFERED_RESPONSE")
        raw = response.content
        if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE:
            return fail("RESPONSE_SIZE")
        if _hash(raw) != expected_envelope_sha256:
            return fail("ENVELOPE_PIN_DRIFT")
        parsed = completion_text(raw, model=model, http_status=response.status_code)
        if parsed["status"] != "TEXT_ONLY":
            return fail(parsed["status"])
        delivered = replace(expected, **dict(zip(IDENTITY, capture.identity)),
                            prompt_sha256=_hash(capture.body),
                            response_sha256=parsed["response_sha256"])
        if delivered != expected:
            return fail("RESPONSE_PIN_DRIFT")
        return {"status": "BOUND", "delivered": delivered, "text": parsed["text"],
                "envelope_sha256": parsed["envelope_sha256"],
                "execution_authorized": False}
    except (ValueError, TypeError, RecursionError, OverflowError, RuntimeError,
            AttributeError, httpx.RequestNotRead, httpx.ResponseNotRead):
        return fail("INVALID_EXCHANGE")


def check_revision_request(first_capture, first_bound, revision_capture, *,
                           feedback_text, initial_output_budget, final_output_budget):
    """DEV continuation contract: append the observed answer and exact feedback.

    feedback_text is the controller's rendering of the already consumed
    feedback_turn message (not an oracle or model-supplied value). Existing
    authority must enforce that the turn was consumed as REVISE, not terminal.
    Compare the observed bodies, not model history metadata. Output budgets
    are independently predeclared; all other fields must remain identical.
    A positive result is only consistency, never dispatch or retry permission.
    Invoke at the actual send boundary and send this same request object without
    mutation; this function does not freeze a mutable HTTPX Request after return.
    """
    def fail(status):
        return {"status": status, "execution_authorized": False}
    try:
        if (type(first_capture) is not RequestCapture
                or type(revision_capture) is not RequestCapture
                or type(first_bound) is not dict or first_bound.get("status") != "BOUND"
                or type(first_bound.get("text")) is not bytes
                or type(feedback_text) is not str or not feedback_text.strip()
                or len(feedback_text.encode("utf-8")) > 4096
                or any(type(v) is not int or v <= 0
                       for v in (initial_output_budget, final_output_budget))):
            return fail("UNBOUND_REVISION")
        first = first_bound["delivered"]
        identity = tuple(getattr(first, k) for k in IDENTITY)
        if (first_capture.identity != identity or identity[-1] != 0
                or revision_capture.identity != identity[:-1] + (1,)
                or first_capture.url != revision_capture.url
                or _hash(first_capture.body) != first.prompt_sha256
                or _hash(first_bound["text"]) != first.response_sha256):
            return fail("REVISION_ATTEMPT_DRIFT")
        a, b = (json.loads(c.body.decode("utf-8"), object_pairs_hook=_pairs,
                           parse_float=_finite, parse_constant=_constant)
                for c in (first_capture, revision_capture))
        if not (_profile(first_capture.body, a.get("model"), 0)
                and _profile(revision_capture.body, a.get("model"), 1)):
            return fail("REQUEST_PROFILE")
        if b["messages"] != a["messages"] + [
                {"role": "assistant", "content": first_bound["text"].decode("utf-8")},
                {"role": "user", "content": feedback_text}]:
            return fail("REVISION_HISTORY_DRIFT")
        # RequestCapture is frozen, but its httpx.Request remains mutable.
        # Recheck the live object immediately before the caller sends it.
        revision_request = revision_capture.request
        if (type(revision_request) is not httpx.Request
                or revision_request.method != "POST"
                or str(revision_request.url) != revision_capture.url
                or revision_request.content != revision_capture.body):
            return fail("EXCHANGE_DRIFT")
        # Same pattern as M01's exact continuation comparison, for no-tool
        # B/E only. One predeclared budget field, no hidden profile changes.
        for value, budget in ((a, initial_output_budget), (b, final_output_budget)):
            if type(value.get("max_tokens")) is not int or value["max_tokens"] != budget:
                return fail("REVISION_BUDGET_DRIFT")
            if ("max_completion_tokens" in value and
                    (type(value["max_completion_tokens"]) is not int
                     or value["max_completion_tokens"] != budget)):
                return fail("REVISION_BUDGET_DRIFT")
            if ("n_predict" in value and
                    (type(value["n_predict"]) is not int
                     or value["n_predict"] != budget)):
                return fail("REVISION_BUDGET_DRIFT")
        b["messages"] = b["messages"][:-2]
        b["max_tokens"] = initial_output_budget
        if "max_completion_tokens" in b:
            b["max_completion_tokens"] = initial_output_budget
        if "n_predict" in b:
            b["n_predict"] = initial_output_budget
        def canonical(value):
            return json.dumps(value, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":"), allow_nan=False).encode("utf-8")
        if canonical(a) != canonical(b):
            return fail("REVISION_SETTINGS_DRIFT")
        return {"status": "REVISION_BODY_MATCH", "execution_authorized": False,
                "revision_prompt_sha256": _hash(revision_capture.body)}
    except (ValueError, TypeError, RecursionError, OverflowError, KeyError,
            AttributeError, httpx.RequestNotRead):
        return fail("INVALID_REVISION")


def check_initial_budget(raw, *, expected_body_sha256, output_budget, allowed_aliases):
    """Check the planned first B/E budget before the existing caller sends.

    The budget, allowed aliases and raw pin must come independently from the
    admitted plan. This does not replace the first-body/profile, context-count,
    attempt, authority or STOP checks. In particular, accepting an alias here
    does not add it to the stricter Astra/canary profile. No I/O or permission.
    """
    def fail(status):
        return {"status": status, "execution_authorized": False}

    known = ("max_completion_tokens", "n_predict")
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_REQUEST
            or not _pin(expected_body_sha256)
            or type(output_budget) is not int or output_budget <= 0
            or type(allowed_aliases) is not tuple
            or any(type(a) is not str or a not in known for a in allowed_aliases)
            or len(set(allowed_aliases)) != len(allowed_aliases)):
        return fail("UNBOUND_INITIAL_BUDGET")
    if _hash(raw) != expected_body_sha256:
        return fail("INITIAL_REQUEST_PIN_DRIFT")
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_float=_finite, parse_constant=_constant)
        if type(body) is not dict:
            return fail("INVALID_INITIAL_REQUEST")
        if ("n_cmpl" in body
                or any(a in body and a not in allowed_aliases for a in known)):
            return fail("INITIAL_ALIAS_UNADMITTED")
        if (type(body.get("max_tokens")) is not int or body["max_tokens"] != output_budget
                or any(a in body and (type(body[a]) is not int or body[a] != output_budget)
                       for a in known)):
            return fail("INITIAL_BUDGET_DRIFT")
        return {"status": "INITIAL_BUDGET_MATCH", "execution_authorized": False,
                "body_sha256": expected_body_sha256}
    except (ValueError, TypeError, RecursionError, OverflowError):
        return fail("INVALID_INITIAL_REQUEST")
