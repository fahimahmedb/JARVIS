"""Opt-in synthetic controller seam for M04's existing one-tool projection.

A signed question is not admission, a read grant or permission to run a tool.
The caller supplies a separate current signed read under the original Store
fence. No HTTP route, signer, task or browser input is registered here.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading
import time

from dev.m04.bound_tool_advice import TOOLS
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion, for_admitted_tool
from jarvis.authorized_advice_readback import (
    AdviceBasis, advice_for_current, capture_advice_basis, check_textual_advice_scope,
    revalidate_advice_basis,
)
from jarvis.authorized_documents import AuthorizedDocuments, _hex, _parse
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.model import strict_json

QUESTION_DOMAIN = b"jarvis-m03-fixture-scoped-question/v1\n"
QUESTION_ACTION = "focus_documentary_advice"
QUESTION_TTL = 120
QUESTION_MAX = 2048


def _current(claims):
    issued, until = claims["issued_at"], claims["expires_at"]
    return (type(issued) is int and type(until) is int
            and 0 <= issued <= time.time() < until <= issued + QUESTION_TTL)


def _authorized_question(controller, state, raw, signed_read, verified):
    if type(raw) is not bytes or not 1 <= len(raw) <= QUESTION_MAX:
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    env = _parse(raw)
    if env.keys() != {"claims", "signature"} or not _hex(env["signature"],128):
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    c = env["claims"]
    expected = {
        "action": QUESTION_ACTION, "owner": state["owner"], "recipient": state["recipient"],
        "project": controller.project, "audience": controller.audience,
        "task_id": controller.task_id, "request_sha256": controller.request_sha256,
        "receipt_sha256": verified["receipt_sha256"], "signed_read_sha256": digest(signed_read),
    }
    if (type(c) is not dict or c.keys() != expected.keys() | {"tool","issued_at","expires_at"}
            or any(c[k] != v for k,v in expected.items())
            or type(c["tool"]) is not str or c["tool"] not in TOOLS or not _current(c)):
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    if (controller._owner_verify(QUESTION_DOMAIN + canonical(c).encode(), bytes.fromhex(env["signature"])) is not True
            or not _current(c)):
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    return c


@dataclass(frozen=True, repr=False)
class SignedQuestionBasis:
    """Opaque pins, not a question token, result, resolver or model authority."""

    _native: AdviceBasis
    _question_sha256: str
    _tool: str


def _prepare(controller,view,fence,*,signed_read,current_readback,signed_question,may_release,
             textual_evidence_request_sha256):
    if (signed_question is None or type(controller) is not AuthorizedDocuments
            or type(view) is not Store or type(fence) is not Store or view.db is fence.db
            or not callable(may_release) or textual_evidence_request_sha256 is None
            or type(signed_read) is not bytes or type(current_readback) is not dict
            or not _hex(current_readback.get("receipt_sha256"),64)):
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    cookie, thread = fence._scope_tx_cookie, threading.current_thread()
    def alive():
        return (cookie is not None and threading.current_thread() is thread
                and fence._scope_tx_cookie is cookie and fence.db.in_transaction and may_release() is True)
    if not alive():
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    check_textual_advice_scope(controller,textual_evidence_request_sha256)
    state = strict_json(controller._request_wire)
    claims = _authorized_question(controller,state,signed_question,signed_read,current_readback)
    def current():
        return alive() and _current(claims)
    return state, claims, current


def _finish(controller,view,fence,*,state,claims,current,signed_question,signed_read,verified):
    if (not current() or
            _authorized_question(controller,state,signed_question,signed_read,verified) != claims):
        return False
    controller.assert_store(fence)
    controller.assert_store(view)
    controller.check_wire(signed_read,"read")
    return current()


def _project(admitted,claims,current):
    verified = admitted.readback
    q = AdmittedToolQuestion(claims["tool"],verified["task_id"],verified["receipt_sha256"])
    return for_admitted_tool(admitted,verified,question=q,may_release=current)


def view_for_signed_question(controller, view, fence, *, signed_read, current_readback, signed_question,
                             checkpoint_dir, may_release, textual_evidence_request_sha256):
    """Return at most an expurgated view for one explicitly signed question.

    All arguments originate at the trusted fixture server, not the browser.
    The return is for this live fence only; a caller cannot save/re-emit it
    under another read. Without a question, old counts remain a separate view.
    """
    try:
        state, claims, current = _prepare(controller,view,fence,signed_read=signed_read,
            current_readback=current_readback,signed_question=signed_question,may_release=may_release,
            textual_evidence_request_sha256=textual_evidence_request_sha256)
        admitted = advice_for_current(controller,view,fence,signed_read=signed_read,
            current_readback=current_readback,checkpoint_dir=checkpoint_dir,may_release=current,
            textual_evidence_request_sha256=textual_evidence_request_sha256)
        packet = _project(admitted,claims,current)
        if packet is not None and _finish(controller,view,fence,state=state,claims=claims,current=current,
                signed_question=signed_question,signed_read=signed_read,verified=admitted.readback):
            return packet
        return None
    except (Refusal,ValueError,RuntimeError,TypeError,OSError):
        return None


def capture_signed_question_basis(controller,view,fence,*,signed_read,current_readback,signed_question,
        checkpoint_dir,may_release,textual_evidence_request_sha256,authority_revision):
    """Capture only identity before analysis outside the original transaction."""
    try:
        state, claims, current = _prepare(controller,view,fence,signed_read=signed_read,
            current_readback=current_readback,signed_question=signed_question,may_release=may_release,
            textual_evidence_request_sha256=textual_evidence_request_sha256)
        native = capture_advice_basis(controller,view,fence,signed_read=signed_read,
            current_readback=current_readback,checkpoint_dir=checkpoint_dir,may_release=current,
            textual_evidence_request_sha256=textual_evidence_request_sha256,
            authority_revision=authority_revision)
        if native is not None and _finish(controller,view,fence,state=state,claims=claims,current=current,
                signed_question=signed_question,signed_read=signed_read,verified=current_readback):
            return SignedQuestionBasis(native,digest(signed_question),claims["tool"])
        return None
    except (Refusal,ValueError,RuntimeError,TypeError,OSError):
        return None


def _resume(basis,controller,view,fence,*,signed_read,current_readback,signed_question,
        checkpoint_dir,may_release,textual_evidence_request_sha256,authority_revision):
    if (type(basis) is not SignedQuestionBasis or type(signed_question) is not bytes
            or not 1 <= len(signed_question) <= QUESTION_MAX
            or digest(signed_question) != basis._question_sha256):
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    state, claims, current = _prepare(controller,view,fence,signed_read=signed_read,
        current_readback=current_readback,signed_question=signed_question,may_release=may_release,
        textual_evidence_request_sha256=textual_evidence_request_sha256)
    if claims["tool"] != basis._tool:
        raise Refusal("DOCUMENT_QUESTION_UNAVAILABLE")
    admitted = revalidate_advice_basis(basis._native,controller,view,fence,signed_read=signed_read,
        current_readback=current_readback,checkpoint_dir=checkpoint_dir,may_release=current,
        textual_evidence_request_sha256=textual_evidence_request_sha256,
        authority_revision=authority_revision)
    return state, claims, current, admitted


def revalidate_signed_question_basis(basis,controller,view,fence,*,signed_read,current_readback,signed_question,
        checkpoint_dir,may_release,textual_evidence_request_sha256,authority_revision):
    """Reopen the same question's evidence under a fresh read transaction."""
    try:
        state, claims, current, admitted = _resume(basis,controller,view,fence,signed_read=signed_read,
            current_readback=current_readback,signed_question=signed_question,checkpoint_dir=checkpoint_dir,
            may_release=may_release,textual_evidence_request_sha256=textual_evidence_request_sha256,
            authority_revision=authority_revision)
        packet = _project(admitted,claims,current)
        if packet is not None and _finish(controller,view,fence,state=state,claims=claims,current=current,
                signed_question=signed_question,signed_read=signed_read,verified=admitted.readback):
            return packet
        return None
    except (Refusal,ValueError,RuntimeError,TypeError,OSError):
        return None


def check_deferred_scoped_proposal(basis,controller,view,fence,*,signed_read,current_readback,signed_question,
        checkpoint_dir,may_release,textual_evidence_request_sha256,authority_revision,proposal):
    """Use the existing M02 verifier, never its no-proposal fallback.

    Target and citations are governed by the refreshed signed question, not
    by the proposed JSON. A matching proposal is read-only advice, not an
    order. This function neither calls a model nor delivers the result.
    """
    from dev.m02.authorized_closed_advice import after_authorized_readback

    if type(proposal) is not str or not 1 <= len(proposal) <= 2048:
        return None
    try:
        state, claims, current, admitted = _resume(basis,controller,view,fence,signed_read=signed_read,
            current_readback=current_readback,signed_question=signed_question,checkpoint_dir=checkpoint_dir,
            may_release=may_release,textual_evidence_request_sha256=textual_evidence_request_sha256,
            authority_revision=authority_revision)
        checked = after_authorized_readback(admitted,admitted.readback,tool=claims["tool"],
                                             may_release=current,proposal=proposal)
        if (checked.get("status") != "NON_AUTHORIZING_ADVICE"
                or checked.get("origin") != "CHECKED_PROPOSAL"
                or checked.get("authority_granted") is not False
                or type(checked.get("advice")) is not dict):
            return None
        if _finish(controller,view,fence,state=state,claims=claims,current=current,
                   signed_question=signed_question,signed_read=signed_read,verified=admitted.readback):
            return checked
        return None
    except (Refusal,ValueError,RuntimeError,TypeError,OSError):
        return None
