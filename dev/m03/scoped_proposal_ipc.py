"""Fixture-only protocol for one handoff to a separate proposal process.

The worker gets an expurgated question view, not authority, source, a receipt,
or a path. Only the controller keeps the existing in-memory question basis.
There is no launcher, configured provider, listener or retry in this module.
"""
from __future__ import annotations

import secrets
import threading

from dev.m03.scoped_signed_question import (
    capture_signed_question_basis, check_deferred_scoped_proposal, view_for_signed_question,
)
from jarvis.authorized_documents import _parse
from jarvis.core import Refusal, canonical, digest

REQUEST = "JARVIS-M03-SCOPED-PROPOSAL-WORKER-REQUEST/1"
REPLY = "JARVIS-M03-SCOPED-PROPOSAL-WORKER-REPLY/1"
MAX_FRAME = 4096


class ProposalTicket:
    """One local IPC attempt, not a stored job, execution or read grant."""
    __slots__ = ("_basis", "_frame", "_digest", "_issued", "_closed", "_lock")

    def __init__(self, basis, frame):
        self._basis = basis
        self._frame = frame
        self._digest = digest(frame)
        self._issued = self._closed = False
        self._lock = threading.Lock()

    def take_worker_request(self):
        with self._lock:
            if self._issued or self._closed:
                return None
            self._issued = True
            return self._frame

    def _close_once(self):
        with self._lock:
            if self._closed:
                return False
            self._closed = True
            return self._issued


def prepare_worker_proposal(controller,view,fence,*,signed_read,current_readback,signed_question,
        checkpoint_dir,may_release,textual_evidence_request_sha256,authority_revision,common_marker_pilot=False):
    """Prepare a bounded IPC input inside the existing authorization fence."""
    read = dict(signed_read=signed_read,current_readback=current_readback,signed_question=signed_question,
                checkpoint_dir=checkpoint_dir,may_release=may_release,
                textual_evidence_request_sha256=textual_evidence_request_sha256,common_marker_pilot=common_marker_pilot)
    facts = view_for_signed_question(controller,view,fence,**read)
    if facts is None:
        return None
    basis = capture_signed_question_basis(controller,view,fence,**read,authority_revision=authority_revision)
    if basis is None:
        return None
    public = {"tool":facts["outil"],"archived_state":facts["etat_du_test"],
              "observed_use":facts["usage_observe"],"references":facts["justifications"]}
    # No proposed action, identity or signature is shared with the subprocess.
    # A new nonce separates successive exchanges about even identical facts.
    wire = canonical({"schema":REQUEST,"exchange":secrets.token_hex(16),"facts":public}).encode("utf-8")
    if len(wire) > MAX_FRAME:
        return None
    return ProposalTicket(basis,wire)


def finish_worker_proposal(ticket,controller,view,fence,*,worker_reply,signed_read,current_readback,
        signed_question,checkpoint_dir,may_release,textual_evidence_request_sha256,authority_revision,common_marker_pilot=False):
    """Finish once under a fresh fence. An absent reply closes this attempt.

    The transport caller supplies one bounded frame or None, never retries a
    failed attempt. Its digest correlates bytes, not their truth or any grant.
    The actual proposal still must pass the signed M03 and verified M02 path.
    """
    if type(ticket) is not ProposalTicket or not ticket._close_once():
        return None
    try:
        if type(worker_reply) is not bytes or not 1 <= len(worker_reply) <= MAX_FRAME:
            return None
        envelope = _parse(worker_reply)
        if (envelope.keys() != {"schema","request_sha256","proposal"} or envelope["schema"] != REPLY
                or envelope["request_sha256"] != ticket._digest or type(envelope["proposal"]) is not dict):
            return None
        return check_deferred_scoped_proposal(ticket._basis,controller,view,fence,signed_read=signed_read,
                current_readback=current_readback,signed_question=signed_question,checkpoint_dir=checkpoint_dir,
                may_release=may_release,textual_evidence_request_sha256=textual_evidence_request_sha256,
                authority_revision=authority_revision,proposal=canonical(envelope["proposal"]),
                common_marker_pilot=common_marker_pilot)
    except (Refusal,ValueError,RuntimeError,TypeError,OSError):
        return None
