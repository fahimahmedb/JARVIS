"""M03 server-side release seam for a V2 private M04 companion.

Composes the existing signed document receipt and private checkpoint without
changing either schema, opening a second writer, or creating execution or
delivery authority. Nothing here may be populated from browser-controlled
pins. A caller holds its recipient authority and Store.tx() through the
one-shot local handoff, or repeats this read under a fresh fence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import stat
import threading
from typing import Callable

from dev.m04.bound_advice_checkpoint import MAX_CHECKPOINT_BYTES, recover_session
from dev.m04.bound_tool_advice import hex64
from .authorized_documents import AuthorizedDocuments, _WITHDRAW_EVENT, validate_receipt, validate_row
from .core import Refusal, Store, canonical, digest
from .model import strict_json

BOUND = "BOUND_M04_ADVICE"
COUNT_ONLY = "COUNT_ONLY"
_NO_RESULT = "DOCUMENT_RESULT_NOT_AVAILABLE"
_MAX_PINS = 4096
_PINS_STAGING = "controller-pins.pending"
# Rule lineage for the optional fixture-only textual evidence. Keep this
# separate from the signed native receipt and from default marker evidence.
TEXTUAL_ADVICE_POLICY = "ad446375f3be52e7cd0c94e1799bcc3f653b43fa"


def check_textual_advice_scope(controller, textual_evidence_request_sha256):
    if textual_evidence_request_sha256 is not None:
        request = strict_json(controller._request_wire)
        if (not hex64(textual_evidence_request_sha256)
                or controller.request_sha256 != textual_evidence_request_sha256
                or request["repository"] != "fixture/l06-advice"
                or request["owner"] != "fixture-owner" or request["recipient"] != "fixture-recipient"):
            raise Refusal("DOCUMENT_COMPANION_PROFILE_SUBJECT_MISMATCH")


@dataclass(frozen=True)
class AdviceReadback:
    """Trusted in-process result, not a wire format or a receipt."""
    readback: dict = field(repr=False)
    advice: dict | None
    status: str
    resolve: Callable | None = field(repr=False)
    version: str | None = field(repr=False)


def _identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_ctime_ns, st.st_mtime_ns


def _read_private(fd, name, maximum):
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                           dir_fd=fd), "rb") as src:
        before = os.fstat(src.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
                or before.st_nlink != 1 or before.st_mode & 0o077
                or not 1 <= before.st_size <= maximum):
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
        raw = src.read(maximum+1)
        if (len(raw) != before.st_size or _identity(before) != _identity(os.fstat(src.fileno()))
                or _identity(before) != _identity(os.stat(name, dir_fd=fd, follow_symlinks=False))):
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
        return raw


def _checkpoint(directory):
    # Fixed local files in the *existing* private M04 checkpoint location.
    # No path from a request, model, proof body or URL is admitted here.
    p = Path(directory)
    if not p.is_absolute() or p.resolve(strict=True) != p:
        raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
    fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        observed = p.lstat()
        if (st.st_uid != os.geteuid() or st.st_mode & 0o077
                or (st.st_dev, st.st_ino) != (observed.st_dev, observed.st_ino)):
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
        # A writer interrupted during publication has no trusted sidecar.
        # This also fails closed if a snapshot copied the two hardlinks as
        # separate files and lost their relationship.
        try:
            os.stat(_PINS_STAGING, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
        private = _read_private(fd, "sealed-checkpoint", MAX_CHECKPOINT_BYTES)
        evidence = _read_private(fd, "controller-pins", _MAX_PINS)
        sidecar = strict_json(evidence.decode("utf-8"))
        if canonical(sidecar).encode("utf-8") != evidence or type(sidecar) is not dict:
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
        return private, sidecar
    finally:
        os.close(fd)


def _advice_epoch_is_current(fence_store, task_id, generation, project):
    """The same before-publication epoch check for wake and delivery."""
    epoch = fence_store.db.execute("""SELECT (
           SELECT seq FROM events WHERE kind='DONE_VERIFIED' AND task_id=?
             AND json_extract(detail,'$.generation')=? ORDER BY seq DESC LIMIT 1
        ) AS done, (
           SELECT COALESCE(max(seq),0) FROM events WHERE kind IN ('STOP','RESUME')
             AND (json_type(detail,'$.project')='null' OR json_extract(detail,'$.project')=?)
        ) AS stopped_after, EXISTS(
            SELECT 1 FROM events WHERE kind=? AND task_id=?
        ) AS retired
        """, (task_id,generation,project,_WITHDRAW_EVENT,task_id)).fetchone()
    return (epoch["done"] is not None and epoch["stopped_after"] <= epoch["done"]
            and not epoch["retired"])


def advice_for_current(controller, view_store, fence_store, *, signed_read, current_readback,
                       checkpoint_dir, may_release, textual_evidence_request_sha256=None):
    """Use private V2 bytes only on the current, independently verified attempt.

    current_readback is the already-obtained M03 public shape. Recheck it using
    the real reader; never trust its metric values as a subject or advice.
    A count remains a count if its optional companion is torn, absent or
    out of scope. An old resolver never regains authority after the fence.
    """
    if (type(controller) is not AuthorizedDocuments or type(view_store) is not Store
            or type(fence_store) is not Store or fence_store.db is view_store.db
            or not callable(may_release)):
        raise Refusal(_NO_RESULT)
    token = fence_store._scope_tx_cookie
    request_thread = threading.current_thread()
    if token is None:
        raise Refusal(_NO_RESULT)
    controller.assert_store(fence_store)
    controller.assert_store(view_store)
    # This is the server's previously admitted fixture profile, never a
    # read-wire field or the sidecar's own claim to a newer rule.
    check_textual_advice_scope(controller,textual_evidence_request_sha256)

    def alive():
        try:
            if (threading.current_thread() is not request_thread
                    or fence_store._scope_tx_cookie is not token or not fence_store.db.in_transaction
                    or view_store.db.in_transaction or may_release() is not True):
                return False
            controller.assert_store(fence_store)
            controller.assert_store(view_store)
            return True
        except Exception:
            return False

    def current():
        if not alive():
            raise Refusal(_NO_RESULT)
        now = controller.read_result(view_store, signed_read)
        if not alive() or type(current_readback) is not dict or canonical(now) != canonical(current_readback):
            raise Refusal(_NO_RESULT)
        return now

    def finish_check():
        if not alive():
            raise Refusal(_NO_RESULT)
        controller.check_wire(signed_read, "read")
        if not alive():
            raise Refusal(_NO_RESULT)

    verified = current()
    task_id = controller.task_id
    row = fence_store.db.execute("""SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop,
                    r.generation AS receipt_generation,r.evidence AS private_receipt
           FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c
           JOIN receipts r ON r.task_id=t.id WHERE t.id=? AND c.id=1""", (task_id,)).fetchone()
    if (row is None or row["project_stop"] or row["global_stop"] or row["status"] != "DONE_VERIFIED"
            or row["receipt_generation"] != row["generation"]):
        raise Refusal(_NO_RESULT)
    request = validate_row(row, fence_store.provenance(task_id))
    receipt = strict_json(row["private_receipt"])
    validate_receipt(receipt, row, request)
    if (verified["task_id"] != task_id or verified["receipt_sha256"] != receipt["receipt_sha256"]
            or canonical(verified["result"]) != canonical(receipt["result"])):
        raise Refusal(_NO_RESULT)
    # Facts can survive STOP/RESUME or retirement, old advice cannot.
    if not _advice_epoch_is_current(fence_store,task_id,row["generation"],controller.project):
        finish_check()
        return AdviceReadback(verified,None,COUNT_ONLY,None,None)
    # The receipt, not a sidecar, supplies the independently proven identity.
    facts = dict(trusted_lease=receipt["lease"],
                 trusted_observation_sha256=receipt["observation_sha256"],
                 trusted_receipt_sha256=receipt["receipt_sha256"])
    def read_fenced_snapshot():
        # The receipt is frozen by this Store reservation. Refresh current
        # recipient authority (including expiry), not the document or worker.
        finish_check()
        return verified

    projected = select = version = None
    try:
        raw, side = _checkpoint(checkpoint_dir)
        expected = {*facts, "trusted_companion_sha256"}
        if textual_evidence_request_sha256 is not None:
            expected.add("trusted_textual_policy")
            if side.get("trusted_textual_policy") != TEXTUAL_ADVICE_POLICY:
                raise Refusal("DOCUMENT_COMPANION_POLICY_SUPERSEDED")
        # No guessing which rule produced an unlabelled checkpoint. The
        # default path also can't adopt one tagged for the textual profile.
        if (set(side) != expected
                or any(canonical(side[k]) != canonical(v) for k,v in facts.items())
                or not hex64(side["trusted_companion_sha256"])):
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_SCOPE")
        version = side["trusted_companion_sha256"]
        args = {**facts,"trusted_companion_sha256":version,"may_release":alive}
        projected, select = recover_session(raw,read_current_result=read_fenced_snapshot,**args)
    except (Refusal, OSError, ValueError, TypeError, RecursionError):
        # This is not a negative decision, missing evidence is just missing.
        projected = select = version = None

    finish_check()   # A revoked or expired recipient cannot keep just the counts.
    if select is None:
        return AdviceReadback(verified,None,COUNT_ONLY,None,None)

    def resolve(source, line):
        # The selector refreshes authentication and matches the original
        # snapshot around lookup, with alive() bound to the exact fence.
        if not alive():
            raise Refusal(_NO_RESULT)
        return select(source,line)

    return AdviceReadback(verified,projected,BOUND,resolve,version)


@dataclass(frozen=True, repr=False)
class AdviceBasis:
    """Opaque in-process identity for work outside the release transaction.

    Not a wire, a receipt, a resolver, or a grant. Nothing here authorizes
    a model call, an effect, or a response. The server, not the client,
    supplies every capture/revalidation input.
    """

    _capture_cookie: object
    _database: tuple
    _scope: tuple
    _receipt: str
    _companion: str
    _wire_sha256: str
    _authority_revision: int
    _textual_request: str | None


def _advice_scope(controller):
    return controller.project, controller.task_id, controller.request_sha256


def capture_advice_basis(controller, view_store, fence_store, *, authority_revision,
                         signed_read, current_readback, checkpoint_dir, may_release,
                         textual_evidence_request_sha256=None):
    """Capture pins for verified advice while the caller holds a live fence.

    The caller must close that fence *before* doing the optional calculation.
    Do not carry a citation resolver or the caller's authority callback into
    the long calculation. No basis exists for a facts-only result.
    """
    if type(authority_revision) is not int or authority_revision<1:
        raise Refusal(_NO_RESULT)
    result = advice_for_current(controller,view_store,fence_store,signed_read=signed_read,
                                current_readback=current_readback,checkpoint_dir=checkpoint_dir,
                                may_release=may_release,textual_evidence_request_sha256=textual_evidence_request_sha256)
    if result.status != BOUND:
        return None
    return AdviceBasis(fence_store._scope_tx_cookie,fence_store._scope_identity,
                       _advice_scope(controller),result.readback["receipt_sha256"],
                       result.version,digest(signed_read),authority_revision,textual_evidence_request_sha256)


def revalidate_advice_basis(basis, controller, view_store, fence_store, *, authority_revision,
                            signed_read, current_readback, checkpoint_dir, may_release,
                            textual_evidence_request_sha256=None):
    """Revalidate the same subject and advice in a *fresh* release fence.

    Missing/revoked current read authority is still refused. If the signed
    result is available but this old computation has no current basis, give
    only the existing verified counts. This validates no model proposal;
    its facts and decision still belong to the independent consumer.
    """
    if (type(basis) is not AdviceBasis or type(controller) is not AuthorizedDocuments
            or type(fence_store) is not Store or type(authority_revision) is not int
            or authority_revision<1 or basis._capture_cookie is fence_store._scope_tx_cookie
            or basis._database != fence_store._scope_identity or basis._scope != _advice_scope(controller)):
        raise Refusal(_NO_RESULT)
    result = advice_for_current(controller,view_store,fence_store,signed_read=signed_read,
                                current_readback=current_readback,checkpoint_dir=checkpoint_dir,
                                may_release=may_release,textual_evidence_request_sha256=textual_evidence_request_sha256)
    if result.readback["receipt_sha256"] != basis._receipt:
        raise Refusal(_NO_RESULT)
    if (result.status != BOUND or result.version != basis._companion
            or authority_revision != basis._authority_revision or digest(signed_read) != basis._wire_sha256
            or textual_evidence_request_sha256 != basis._textual_request):
        return AdviceReadback(result.readback,None,COUNT_ONLY,None,None)
    return result
