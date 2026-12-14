"""M04 DEV execution-side observation, not M06 literal visibility evaluation.

Reuse the existing projection validator and D02 capture contract. Observe one
page/find/find_many result within the last direct tool-call batch. Never read
spill files, store captures, issue a request, grant authority or infer attention.
The caller must independently associate and pin authentic captures.
"""
import hashlib

from jarvis.core import Refusal, canonical
from jarvis.hermes_document import TOOL_NAME, _request, _checked_projection
from jarvis.model import strict_json


def _identity(value):
    return type(value) is tuple and len(value) == 5 and all(
        type(x) is str and 0 < len(x) <= 256 and bool(x.strip()) for x in value)


def _pinned(raw, pin, maximum):
    return (type(raw) is bytes and 0 < len(raw) <= maximum
            and type(pin) is str and hashlib.sha256(raw).hexdigest() == pin)


def _id(value):
    return type(value) is str and 0 < len(value) <= 256 and bool(value.strip())


class _BodyRefusal(Exception):
    pass


def _parse_batch(grant, body):
    request = strict_json(body.decode("utf-8"))
    if type(request) is not dict:
        raise _BodyRefusal("BODY_INVALID")
    messages = request.get("messages")
    if (type(messages) is not list or not 2 <= len(messages) <= 4096
            or any(type(m) is not dict for m in messages)):
        raise _BodyRefusal("BODY_INVALID")
    # Only the last assistant followed by a contiguous, complete tool batch.
    start = len(messages) - 1
    while start >= 0 and messages[start].get("role") == "tool":
        start -= 1
    if start < 0 or messages[start].get("role") != "assistant":
        raise _BodyRefusal("CURRENT_BATCH_MISSING")
    calls = messages[start].get("tool_calls")
    tail = messages[start + 1:]
    if (type(calls) is not list or not 1 <= len(calls) <= 128
            or len(tail) != len(calls)):
        raise _BodyRefusal("CURRENT_BATCH_INCOMPLETE")
    parsed = {}
    for call, result in zip(calls, tail):
        if type(call) is not dict or not _id(call.get("id")):
            raise _BodyRefusal("CALL_INVALID")
        cid, function = call["id"], call.get("function")
        if (cid in parsed or call.get("type") != "function" or type(function) is not dict
                or function.get("name") != TOOL_NAME
                or type(function.get("arguments")) is not str
                or result.get("tool_call_id") != cid
                or result.get("name", TOOL_NAME) != TOOL_NAME):
            raise _BodyRefusal("CURRENT_BATCH_AMBIGUOUS")
        arguments = strict_json(function["arguments"])
        _request(grant, arguments)
        parsed[cid] = (arguments, result)
    return messages, parsed


def _check_history(messages, parsed):
    # Any duplicate current ID, including one in older history, is ambiguous.
    id_set = set(parsed)
    call_counts = dict.fromkeys(parsed, 0)
    result_counts = dict.fromkeys(parsed, 0)
    for message in messages:
        old = message.get("tool_calls", [])
        if type(old) is not list or any(type(c) is not dict for c in old):
            raise _BodyRefusal("BODY_INVALID")
        for call in old:
            cid = call.get("id")
            if type(cid) is str and cid in id_set:
                call_counts[cid] += 1
        cid = message.get("tool_call_id")
        if type(cid) is str and cid in id_set:
            result_counts[cid] += 1
    if any(n != 1 for n in (*call_counts.values(), *result_counts.values())):
        raise _BodyRefusal("CALL_AMBIGUOUS_OR_REPLAYED")


def _projection_observer(*, grant, body, body_sha256, expected_exchange, body_exchange):
    """Private, invocation-local sharing of a single immutable body and grant.

    Never accept a prepared index from a caller or reuse it across exchanges.
    Validate each receipt separately. Keep the original refusal ordering, and
    discard the parsed history once its uniqueness check has succeeded.
    """
    body_verified = False
    batch = None
    history_verified = False

    def observe(*, args, call_id, receipt, receipt_sha256,
                receipt_exchange, provenance_confirmed):
        nonlocal body_verified, batch, history_verified

        def unknown(reason):
            return ({"status": "UNKNOWN", "reason": reason,
                     "interpretation": "UNKNOWN", "authority_granted": False}, None)

        if (provenance_confirmed is not True or not _identity(expected_exchange)
                or not _identity(receipt_exchange) or not _identity(body_exchange)
                or expected_exchange != receipt_exchange or expected_exchange != body_exchange):
            return unknown("EXCHANGE_UNBOUND")
        if not _id(call_id):
            return unknown("CALL_INVALID")
        if not _pinned(receipt, receipt_sha256, 104857):
            return unknown("CAPTURE_DRIFT")
        if not body_verified:
            if not _pinned(body, body_sha256, 4 * 1024 * 1024):
                return unknown("CAPTURE_DRIFT")
            body_verified = True
        try:
            _request(grant, args)
            row = strict_json(receipt.decode("utf-8"))
            if _checked_projection(grant, args, row).encode("utf-8") != receipt:
                return unknown("RECEIPT_DRIFT")
            if batch is None:
                batch = _parse_batch(grant, body)
            messages, parsed = batch
            if call_id not in parsed:
                return unknown("CALL_NOT_CURRENT")
            if not history_verified:
                _check_history(messages, parsed)
                history_verified = True
                batch = (None, parsed)
            # Keep typed/canonical comparison and exact receipt bytes per call.
            arguments, tool = parsed[call_id]
            if canonical(arguments) != canonical(args):
                return unknown("CALL_DRIFT")
            if type(tool.get("content")) is not str or tool["content"].encode("utf-8") != receipt:
                return unknown("PROJECTION_NOT_REINJECTED_EXACTLY")
            return ({"status": "EXACT_PROJECTION_IN_OBSERVED_OUTBOUND",
                     "kind": "PAGE" if "index" in args else "FIND_MANY" if "find_many" in args else "FIND",
                     "interpretation": "UNKNOWN", "authority_granted": False}, row)
        except _BodyRefusal as exc:
            return unknown(str(exc))
        except (Refusal, ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
            return unknown("INVALID_PROJECTION_OR_BODY")

    return observe


def observe_document_projection(*, grant, args, call_id, receipt, body,
                                receipt_sha256, body_sha256, expected_exchange,
                                receipt_exchange, body_exchange, provenance_confirmed):
    """Only exact unchanged projection in an observed outbound tool message.

    UNKNOWN on unsupported or ambiguous shape, without invalidating independent
    evidence for other purposes. No model coverage/visibility or mission verdict.
    A complete contiguous final batch of direct document calls is required for
    association; other results in that batch need not have identical contents.
    """
    observe = _projection_observer(grant=grant, body=body, body_sha256=body_sha256,
                                   expected_exchange=expected_exchange, body_exchange=body_exchange)
    verdict, _ = observe(args=args, call_id=call_id, receipt=receipt, receipt_sha256=receipt_sha256,
                         receipt_exchange=receipt_exchange, provenance_confirmed=provenance_confirmed)
    return verdict
