"""DEV seam: retain a buffered entity pin at the existing trusted send return.

This is not transport authentication, a new send wrapper, a registry, or an
admission. The caller owns the independently admitted boundary and keeps the
receipt private and short-lived. The evaluator must not mint a receipt from
its later observed pair. No read, close, send, retry, logging or persistence.
"""
from dataclasses import dataclass, field
from hashlib import sha256

import httpx
from m02_feedback_exchange import (
    IDENTITY, MAX_RESPONSE, RequestCapture, capture_request,
    bind_feedback_exchange, _pin,
)


@dataclass(frozen=True, repr=False, eq=False)
class ResponseReceipt:
    request: httpx.Request = field(repr=False)
    response: httpx.Response = field(repr=False)
    identity: tuple = field(repr=False)
    request_sha256: str = field(repr=False)
    envelope_sha256: str = field(repr=False)
    status_code: int = field(repr=False)
    url: str = field(repr=False)

    def __repr__(self):
        return "<ResponseReceipt controller-only>"


def retain_send_receipt(pre_send, response, *, expected_url, expected_request_sha256):
    """Called by the existing admitted caller immediately after original send.

    pre_send was captured at that caller's pre-send guard. The request pin and
    endpoint come from prior controller state, not from either later capture.
    Only an already buffered response is admitted. Missing evidence is None;
    the caller's existing error/STOP handling and cleanup remain authoritative.
    """
    if (type(pre_send) is not RequestCapture or type(response) is not httpx.Response
            or type(expected_url) is not str or not _pin(expected_request_sha256)):
        return None
    try:
        target = httpx.URL(expected_url)
        if (target.scheme not in ("http", "https") or not target.host
                or target.username or target.password or target.query or target.fragment
                or not target.path.endswith("/chat/completions")):
            return None
        now = capture_request(pre_send.request, pre_send.identity)
        if (now.body != pre_send.body or now.url != pre_send.url
                or now.url != expected_url or sha256(now.body).hexdigest() != expected_request_sha256
                or response.request is not pre_send.request or response.history
                or type(response.status_code) is not int or response.status_code != 200
                or not response.is_stream_consumed or not response.is_closed):
            return None
        raw = response.content
        if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE:
            return None
        return ResponseReceipt(pre_send.request, response, pre_send.identity,
                               expected_request_sha256, sha256(raw).hexdigest(),
                               response.status_code, expected_url)
    except (ValueError, TypeError, RecursionError, RuntimeError, OverflowError,
            AttributeError, httpx.RequestNotRead, httpx.ResponseNotRead, httpx.InvalidURL):
        return None


def bind_with_send_receipt(capture, response, receipt, expected, *, expected_url,
                           model, well_formed, allowed, dispatched):
    """Join the existing observed pair to the earlier trusted caller receipt.

    The exact existing binder still validates the request/profile, current
    entity hash, text pin and expected Attempt. This code cannot authenticate
    a supplied receipt or attest independence of an untrusted caller. STOP,
    attempt admission, semantic evaluation and atomic consumption stay outside.
    """
    def fail(status):
        return {"status": status, "execution_authorized": False}
    if allowed is False:
        return fail("STOP")
    if (allowed is not True or type(dispatched) is not int or dispatched != 0
            or type(receipt) is not ResponseReceipt or type(capture) is not RequestCapture
            or type(response) is not httpx.Response or type(expected_url) is not str):
        return fail("UNBOUND_SEND_RECEIPT")
    try:
        if (receipt.request is not capture.request or receipt.response is not response
                or receipt.identity != capture.identity or receipt.url != expected_url
                or capture.url != receipt.url or response.status_code != receipt.status_code
                or receipt.request_sha256 != expected.prompt_sha256
                or receipt.identity != tuple(getattr(expected, key) for key in IDENTITY)):
            return fail("SEND_RECEIPT_DRIFT")
        return bind_feedback_exchange(
            capture, response, expected, expected_url=expected_url,
            expected_envelope_sha256=receipt.envelope_sha256, model=model,
            well_formed=well_formed, allowed=allowed, dispatched=dispatched,
        )
    except (ValueError, TypeError, RecursionError, RuntimeError, OverflowError,
            AttributeError, httpx.RequestNotRead, httpx.ResponseNotRead):
        return fail("INVALID_SEND_RECEIPT")
