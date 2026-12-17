"""Opt-in synthetic controller seam for M04's existing one-tool projection.

A signed question is not admission, a read grant or permission to run a tool.
The caller supplies a separate current signed read under the original Store
fence. No HTTP route, signer, task or browser input is registered here.
"""
from __future__ import annotations

import threading
import time

from dev.m04.bound_tool_advice import TOOLS
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion, for_admitted_tool
from jarvis.authorized_advice_readback import advice_for_current, check_textual_advice_scope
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


def view_for_signed_question(controller, view, fence, *, signed_read, current_readback, signed_question,
                             checkpoint_dir, may_release, textual_evidence_request_sha256):
    """Return at most an expurgated view for one explicitly signed question.

    All arguments originate at the trusted fixture server, not the browser.
    The return is for this live fence only; a caller cannot save/re-emit it
    under another read. Without a question, old counts remain a separate view.
    """
    if (signed_question is None or type(controller) is not AuthorizedDocuments
            or type(view) is not Store or type(fence) is not Store or view.db is fence.db
            or not callable(may_release) or textual_evidence_request_sha256 is None):
        return None
    cookie, thread = fence._scope_tx_cookie, threading.current_thread()
    if cookie is None:
        return None
    def alive():
        return (threading.current_thread() is thread and fence._scope_tx_cookie is cookie
                and fence.db.in_transaction and may_release() is True)
    try:
        if not alive():
            return None
        check_textual_advice_scope(controller,textual_evidence_request_sha256)
        if (type(current_readback) is not dict or not _hex(current_readback.get("receipt_sha256"),64)
                or type(signed_read) is not bytes):
            return None
        state = strict_json(controller._request_wire)
        claims = _authorized_question(controller,state,signed_question,signed_read,current_readback)
        def current():
            return alive() and _current(claims)
        # The native seam independently rereads and compares the actual result.
        # Its receipt, not a supplied dict, is the M04 question subject.
        admitted = advice_for_current(controller,view,fence,signed_read=signed_read,
                current_readback=current_readback,checkpoint_dir=checkpoint_dir,may_release=current,
                textual_evidence_request_sha256=textual_evidence_request_sha256)
        verified = admitted.readback
        scoped = AdmittedToolQuestion(claims["tool"], verified["task_id"], verified["receipt_sha256"])
        packet = for_admitted_tool(admitted,verified,question=scoped,may_release=current)
        if (packet is None or not current()
                or _authorized_question(controller,state,signed_question,signed_read,verified) != claims):
            return None
        controller.assert_store(fence)
        controller.assert_store(view)
        controller.check_wire(signed_read,"read")
        return packet if current() else None
    except (Refusal,ValueError,RuntimeError,TypeError,OSError):
        return None
