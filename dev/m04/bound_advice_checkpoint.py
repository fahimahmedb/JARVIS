"""Private companion byte format, not a storage service, restore job, or M03 route."""
from __future__ import annotations

from dev.m04.bound_tool_advice import (_authorized_companion, active, as_bytes, hex64, need,
                                       project_for_recipient, resolve_citation)
from jarvis.core import Refusal
from jarvis.model import strict_json

MAX_CHECKPOINT_BYTES=32768


def _finish(companion, may_checkpoint):
    raw=as_bytes(companion)
    need(0<len(raw)<=MAX_CHECKPOINT_BYTES and active(may_checkpoint))
    return raw


def checkpoint_bytes(companion, *, may_checkpoint, **authority):
    """External owner controls storage and durability; the bytes are PRIVATE."""
    need(active(may_checkpoint))
    project_for_recipient(companion,**authority)
    return _finish(companion,may_checkpoint)


def private_checkpoint_bytes(companion, *, may_checkpoint, trusted_lease, trusted_observation_sha256,
                             trusted_receipt_sha256, trusted_companion_sha256):
    """Pack an already sealed private companion under producer authority only.

    Does not authenticate a recipient, publish, or return a public view.
    """
    need(active(may_checkpoint))
    # Validation touches the exact same sealed bytes, no caller-added public status.
    _authorized_companion(companion,trusted_lease=trusted_lease,
        trusted_observation_sha256=trusted_observation_sha256,trusted_receipt_sha256=trusted_receipt_sha256,
        trusted_companion_sha256=trusted_companion_sha256,may_release=may_checkpoint)
    return _finish(companion,may_checkpoint)


def _readback_bytes(read_current_result, authority):
    """The host supplies the authenticated readback, not a result from the caller."""
    need(active(authority.get("may_release")))
    expected=authority.get("trusted_receipt_sha256")
    bound=authority.get("trusted_lease")
    try:
        current=read_current_result()
        need(type(bound) is dict and hex64(expected)
             and type(current) is dict and current.keys()=={"task_id","receipt_sha256","status","result"}
             and current.get("status")=="VERIFIED_DOCUMENT_RESULT_AVAILABLE"
             and current.get("task_id")==bound.get("task_id") and current.get("receipt_sha256")==expected
             and active(authority.get("may_release")))
        return as_bytes(current)
    except Exception:
        raise Refusal("M04_BOUND_ADVICE_REFUSED") from None


def recover_session(raw, *, read_current_result, **authority):
    """Return one public view plus its private, revocable citation selector.

    The host must bind the selector to this server-side request/view epoch.
    A coordinate alone, and any copy of a public view, is not authority.
    """
    need(type(raw) is bytes and 0<len(raw)<=MAX_CHECKPOINT_BYTES and callable(read_current_result)
         and active(authority.get("may_release")))
    try:
        private=strict_json(raw.decode("utf-8"))
        need(as_bytes(private)==raw)
    except Exception:
        raise Refusal("M04_BOUND_ADVICE_REFUSED") from None
    signed_readback=_readback_bytes(read_current_result,authority)
    view=project_for_recipient(private,**authority)
    need(_readback_bytes(read_current_result,authority)==signed_readback)

    def select(source,line):
        need(_readback_bytes(read_current_result,authority)==signed_readback)
        claim=resolve_citation(private,source=source,line=line,**authority)
        need(_readback_bytes(read_current_result,authority)==signed_readback)
        return claim

    return view,select


def recover_view(raw, *, read_current_result, **authority):
    """No old console snapshot can replace current authenticated readback."""
    view,_=recover_session(raw,read_current_result=read_current_result,**authority)
    return view
