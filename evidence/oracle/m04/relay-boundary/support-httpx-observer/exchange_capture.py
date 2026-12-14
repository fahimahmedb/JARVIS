"""Optional DEV observer for one existing synchronous HTTPX invocation.

Use only with a caller-proven dedicated client and an already admitted, exact
endpoint. No request is sent by this module; no headers, URLs or content are
logged. It observes a buffered Request, not network bytes, model receipt,
attention, authority, or independent association with a mission. The caller
owns the exchange identity and provenance of any callback receipt.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from threading import get_ident

import httpx

_MAX = 4 * 1024 * 1024  # existing M04/D02 observation bound
_MARK = "_jarvis_dev_exchange_observer"


@dataclass(frozen=True)
class FeedbackPair:
    """Controller-only references; no body, URL or header in repr."""
    request_capture: object = field(repr=False)
    response: object = field(repr=False)


class _Observation:
    def __init__(self):
        self._closed = False
        self._reason = None
        self._body = None
        self._feedback_pair = None
        self._taken = False

    def _invalidate(self, reason):
        if self._reason is None:
            self._reason = reason
        self._body = None
        self._feedback_pair = None

    def take(self):
        """One read, after detach. Raw body belongs only to the scoped evaluator."""
        if not self._closed:
            return {"status": "UNKNOWN", "reason": "SCOPE_OPEN"}
        if self._taken:
            return {"status": "UNKNOWN", "reason": "ALREADY_TAKEN"}
        self._taken = True
        body, self._body = self._body, None
        pair, self._feedback_pair = self._feedback_pair, None
        if self._reason is not None or body is None:
            return {"status": "UNKNOWN", "reason": self._reason or "NO_COMPLETE_PAIR"}
        if pair is not None:
            return {"status": "OBSERVED_BUFFERED_FEEDBACK_PAIR", "pair": pair,
                    "interpretation": "UNKNOWN", "authority_granted": False}
        return {"status": "OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE",
                "body": body, "body_sha256": sha256(body).hexdigest(),
                "interpretation": "UNKNOWN", "authority_granted": False}


def _eligible(request, endpoint):
    # Inspect already buffered content only; never read or replace a stream.
    if (request.method != "POST" or request.url != endpoint
            or request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json"
            or request.headers.get("content-encoding", "identity").lower() != "identity"
            or type(request.stream) is not httpx.ByteStream):
        return None
    body = request.content
    if type(body) is not bytes or not 0 < len(body) <= _MAX:
        return None
    return body


@contextmanager
def observe_one_http_exchange(client, *, endpoint, dedicated=False,
                              feedback_identity=None):
    """Attach to an existing plain HTTPX client for one caller-owned invocation.

    Dedicated is a caller precondition, not a proof or a lock. Reject nested
    observation. Any extra request, response, redirect/retry, wrong thread,
    exception, client-hook drift or missing pair makes observation UNKNOWN.
    Hook errors are contained; caller errors retain normal semantics. Does not
    add a retry, change timeout, consume response, or modify request payload.
    Optional B/E mode retains the actual request/response pair only if the
    existing invocation already buffered and closed it. The caller supplies
    attempt identity and independent pins; observation does not authenticate.
    """
    obs = _Observation()
    if dedicated is not True or type(client) is not httpx.Client:
        obs._invalidate("CLIENT_NOT_ADMITTED_FOR_OBSERVATION")
        try:
            yield obs
        finally:
            obs._closed = True
        return
    try:
        target = httpx.URL(endpoint)
        if (target.scheme not in ("http", "https") or not target.host
                or target.username or target.password or target.query or target.fragment
                or not target.path.endswith("/chat/completions")):
            raise ValueError("unsupported endpoint")
        original = {key: list(value) for key, value in client.event_hooks.items()}
        nested = [getattr(hook, _MARK, None) for hooks in original.values() for hook in hooks]
        if any(nested):
            for previous in nested:
                if type(previous) is _Observation:
                    previous._invalidate("NESTED_OBSERVATION")
            raise ValueError("nested observation")
    except Exception:
        obs._invalidate("OBSERVER_UNAVAILABLE")
        try:
            yield obs
        finally:
            obs._closed = True
        return

    owner = get_ident()
    requests = responses = 0
    pending = stream = initial = None
    feedback_request = feedback_response = feedback_status = None
    installed = False

    def on_request(request):
        nonlocal requests, pending, stream, initial, feedback_request
        requests += 1
        try:
            if requests != 1 or get_ident() != owner or obs._reason is not None:
                obs._invalidate("REQUEST_SCOPE_DRIFT")
                return
            initial = _eligible(request, target)
            if initial is None:
                obs._invalidate("UNSUPPORTED_REQUEST")
                return
            pending, stream = request, request.stream
            if feedback_identity is not None:
                # REUSE the existing B/E identity/size validator at pre-send.
                from m02_feedback_exchange import capture_request
                feedback_request = capture_request(request, feedback_identity)
        except Exception:
            obs._invalidate("REQUEST_UNOBSERVABLE")

    def on_response(response):
        nonlocal responses, feedback_response, feedback_status
        responses += 1
        try:
            if (responses != 1 or requests != 1 or get_ident() != owner
                    or obs._reason is not None or response.request is not pending
                    or not 200 <= response.status_code < 300):
                obs._invalidate("RESPONSE_SCOPE_DRIFT")
                return
            if response.request.stream is not stream or _eligible(response.request, target) != initial:
                obs._invalidate("BUFFER_DRIFT")
                return
            obs._body = initial
            if feedback_identity is not None:
                feedback_response, feedback_status = response, response.status_code
        except Exception:
            obs._invalidate("RESPONSE_UNOBSERVABLE")

    for hook in (on_request, on_response):
        setattr(hook, _MARK, obs)
    expected = {**original, "request": [*original.get("request", ()), on_request],
                "response": [on_response, *original.get("response", ())]}
    try:
        try:
            client.event_hooks = expected
            installed = True
        except Exception:
            obs._invalidate("HOOK_INSTALL_FAILED")
        try:
            yield obs
        except BaseException:
            obs._invalidate("CALL_FAILED")
            raise
    finally:
        # Never overwrite concurrent changes to hooks: remove only our pair.
        try:
            current = client.event_hooks
            if installed and (current != expected or get_ident() != owner):
                obs._invalidate("HOOK_SCOPE_DRIFT")
            if any(h is on_request or h is on_response for hooks in current.values() for h in hooks):
                client.event_hooks = {key: [h for h in hooks if h is not on_request and h is not on_response]
                                      for key, hooks in current.items()}
            if any(h is on_request or h is on_response for hooks in client.event_hooks.values() for h in hooks):
                obs._invalidate("HOOK_CLEANUP_UNPROVEN")
        except Exception:
            obs._invalidate("HOOK_CLEANUP_UNPROVEN")
        if requests != 1 or responses != 1:
            obs._invalidate("NO_SINGLE_COMPLETE_PAIR")
        if obs._reason is None:
            try:
                if pending.stream is not stream or _eligible(pending, target) != initial:
                    obs._invalidate("BUFFER_DRIFT_AT_SCOPE_EXIT")
            except Exception:
                obs._invalidate("BUFFER_DRIFT_AT_SCOPE_EXIT")
        if obs._reason is None and feedback_identity is not None:
            try:
                # Response hooks run before HTTPX's ordinary non-streaming
                # read. Do not read, iterate, close or copy the entity here.
                from m02_feedback_exchange import MAX_RESPONSE
                if (feedback_request is None or feedback_request.request is not pending
                        or feedback_request.body != initial
                        or type(feedback_response) is not httpx.Response
                        or feedback_response.request is not pending
                        or feedback_response.status_code != feedback_status
                        or feedback_response.history
                        or not feedback_response.is_stream_consumed
                        or not feedback_response.is_closed):
                    obs._invalidate("FEEDBACK_PAIR_UNBOUND")
                else:
                    raw = feedback_response.content
                    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE:
                        obs._invalidate("FEEDBACK_RESPONSE_SIZE")
                    else:
                        obs._feedback_pair = FeedbackPair(feedback_request, feedback_response)
            except Exception:
                obs._invalidate("FEEDBACK_PAIR_UNOBSERVABLE")
        pending = stream = initial = None
        feedback_request = feedback_response = feedback_status = None
        obs._closed = True
