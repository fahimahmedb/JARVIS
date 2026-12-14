"""DEV D02 mono-find adapter; observational only, no transport, state or authority.

The evaluator must supply the pinned Astra visibility callable and independent
capture provenance for both the callback receipt and the next outbound body.
A matching hash is not itself proof of capture, delivery or execution.
"""
import hashlib

from jarvis.hermes_document import TOOL_NAME, _checked_projection
from jarvis.model import strict_json
from jarvis.core import Refusal


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _identity(value):
    # mission, run, attempt, scope, transition: existing observer identifiers
    return type(value) is tuple and len(value) == 5 and all(
        type(x) is str and 0 < len(x) <= 256 and bool(x.strip()) for x in value
    )


def observed_find_visibility(*, grant, args, call_id, receipt, body,
                             receipt_sha256, body_sha256, expected_exchange,
                             receipt_exchange, body_exchange, provenance_confirmed,
                             required, visibility):
    """Measure excerpt exposure only for a complete, unchanged direct mono-find.

    This is deliberately not a replacement evaluator, runtime gate, or proof
    of semantic correctness. UNKNOWN for transformed, wrapped, missing or
    ambiguous history; never read a persisted output path to infer exposure.
    Caller owns capture association and keeps body/receipt/oracle evaluator-only.
    """
    def unknown(reason):
        return dict(status="UNKNOWN", reason=reason, visible=None,
                    interpretation="UNKNOWN", authority_granted=False)

    if (provenance_confirmed is not True or not _identity(expected_exchange)
            or not _identity(receipt_exchange) or not _identity(body_exchange)
            or receipt_exchange != expected_exchange or body_exchange != expected_exchange):
        return unknown("EXCHANGE_UNBOUND")
    if (type(call_id) is not str or not 0 < len(call_id) <= 256
            or type(args) is not dict or set(args) != {"path", "commit", "find"}
            or not callable(visibility)):
        return unknown("UNSUPPORTED_SCOPE")
    if (type(receipt) is not bytes or not 0 < len(receipt) <= 104857
            or type(body) is not bytes or not 0 < len(body) <= 4 * 1024 * 1024
            or type(receipt_sha256) is not str or type(body_sha256) is not str
            or _hash(receipt) != receipt_sha256 or _hash(body) != body_sha256):
        return unknown("CAPTURE_DRIFT")
    try:
        row = strict_json(receipt.decode("utf-8"))
        canonical = _checked_projection(grant, args, row)
        if canonical.encode("utf-8") != receipt:
            return unknown("RECEIPT_DRIFT")
        request = strict_json(body.decode("utf-8"))
        if type(request) is not dict:
            return unknown("BODY_INVALID")
        messages = request.get("messages")
        if (type(messages) is not list or not 2 <= len(messages) <= 4096
                or any(type(m) is not dict for m in messages)):
            return unknown("BODY_INVALID")
        # Exactly one assistant call and one tool result with this ID, at the
        # end of the next body. Older matching history is not new exposure.
        call_positions, result_positions = [], []
        for i, message in enumerate(messages):
            calls = message.get("tool_calls", [])
            if type(calls) is not list or any(type(c) is not dict for c in calls):
                return unknown("BODY_INVALID")
            for call in calls:
                if call.get("id") == call_id:
                    call_positions.append((i, call))
            if message.get("tool_call_id") == call_id:
                result_positions.append(i)
        if (len(call_positions) != 1 or call_positions[0][0] != len(messages) - 2
                or result_positions != [len(messages) - 1]):
            return unknown("CALL_AMBIGUOUS_OR_MISSING")
        assistant, tool = messages[-2:]
        call = call_positions[0][1]
        function = call.get("function")
        if (assistant.get("role") != "assistant" or len(assistant["tool_calls"]) != 1
                or call.get("type") != "function" or type(function) is not dict
                or function.get("name") != TOOL_NAME
                or type(function.get("arguments")) is not str
                or strict_json(function["arguments"]) != args
                or tool.get("role") != "tool" or tool.get("name", TOOL_NAME) != TOOL_NAME):
            return unknown("CALL_DRIFT")
        if type(tool.get("content")) is not str or tool["content"].encode("utf-8") != receipt:
            return unknown("RECEIPT_NOT_REINJECTED_EXACTLY")
        result = visibility(row["search"], required)
        if type(result) is not dict or type(result.get("visible")) is not bool:
            return unknown("EVALUATOR_INVALID")
        return dict(status="VISIBLE_IN_OBSERVED_TOOL_MESSAGE" if result["visible"]
                    else "MISSING_LITERAL_IN_OBSERVED_TOOL_MESSAGE",
                    visible=result["visible"], interpretation="UNKNOWN", authority_granted=False)
    except (Refusal, ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        return unknown("INVALID_PROJECTION_OR_BODY")
