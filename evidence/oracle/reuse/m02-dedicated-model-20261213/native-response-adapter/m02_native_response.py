"""M02 evaluator adapter for a single non-streaming, text-only native reply.
No network, model, dispatch, retry, authority, persistence or semantic verdict.
The caller must bind the response to its actually transmitted request and
existing attempt state. An archive JSON representation is not the raw wire.
"""
from hashlib import sha256
import json
from math import isfinite


def _pairs(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


def _finite(value):
    v = float(value)
    if not isfinite(v):
        raise ValueError("nonfinite number")
    return v


def _constant(_):
    raise ValueError("nonfinite constant")


def completion_text(raw, *, model, http_status):
    """Return exact UTF-8 content bytes for Astra feedback_turn (max 4096 B).
    The envelope hash is of the supplied bytes, NOT necessarily original HTTP.
    STOP and transport/attempt provenance are external, not inferred here.
    Refuse tool replies, incomplete responses, refusals and ambiguous choices.
    A successful extraction is neither a correct answer nor dispatch authority.
    """
    def fail(status):
        return dict(status=status, execution_authorized=False)

    if type(raw) is not bytes or not 1 <= len(raw) <= 8 * 1024**2:
        return fail("INVALID_ENVELOPE")
    if type(http_status) is not int or http_status != 200:
        return fail("HTTP_FAILURE")
    if type(model) is not str or not model:
        return fail("UNKNOWN_MODEL")
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_float=_finite, parse_constant=_constant)
        if type(body) is not dict or body.get("object") != "chat.completion":
            return fail("INVALID_ENVELOPE")
        if "error" in body and body["error"] is not None:
            return fail("PROVIDER_ERROR")
        if body.get("model") != model:
            return fail("MODEL_DRIFT")
        choices = body.get("choices")
        if type(choices) is not list or len(choices) != 1:
            return fail("AMBIGUOUS_CHOICE")
        choice = choices[0]
        if type(choice) is not dict or type(choice.get("index")) is not int or choice["index"] != 0:
            return fail("AMBIGUOUS_CHOICE")
        message = choice.get("message")
        if type(message) is not dict or message.get("role") != "assistant":
            return fail("INVALID_MESSAGE")
        if ("tool_calls" in message and message["tool_calls"] != []) or message.get("function_call") is not None or choice.get("finish_reason") == "tool_calls":
            return fail("TOOL_REPLY")
        if message.get("refusal") not in (None, ""):
            return fail("REFUSAL")
        if choice.get("finish_reason") != "stop":
            return fail("INCOMPLETE")
        content = message.get("content")
        if type(content) is not str or not content.strip():
            return fail("INVALID_TEXT")
        text = content.encode("utf-8")
        if len(text) > 4096:
            return fail("TEXT_LIMIT")
        return dict(status="TEXT_ONLY", text=text,
                    envelope_sha256=sha256(raw).hexdigest(),
                    response_sha256=sha256(text).hexdigest(),
                    execution_authorized=False)
    except (ValueError, TypeError, RecursionError, OverflowError):
        return fail("INVALID_ENVELOPE")
