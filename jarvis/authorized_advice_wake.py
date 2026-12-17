"""Wire the existing signed document queue to an optional private M04 companion.

The existing supervisor calls the fixture reader under its one native lease.
Only after SQLite commits the real result can this optional wake step seal
and persist the existing M04 private checkpoint. No recipient token, new
lease, source read after commit, new queue, permission, or release path.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
from types import SimpleNamespace
import time

from dev.m04.bound_advice_checkpoint import private_checkpoint_bytes
from dev.m04.bound_tool_advice import MODE, hex64, prepare_with_summary, seal_from_committed
from .authorized_advice_readback import _PINS_STAGING, _advice_epoch_is_current
from .authorized_documents import AuthorizedDocuments, validate_receipt, validate_row
from .core import Refusal, canonical, digest
from .model import strict_json
from .supervisor import Supervisor

READY = "PRIVATE_COMPANION_CHECKPOINTED"
FACTS = "COUNT_ONLY"
NONE = "COMPANION_NOT_ATTEMPTED"


def _write_once(dir_fd, name, raw):
    # No replacement, retries, or recovery of an uncertain existing file.
    fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY | os.O_CLOEXEC,
                 0o600, dir_fd=dir_fd)
    with os.fdopen(fd, "wb") as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())


def _commit_private_pair(store, directory, body, pins, may_publish):
    """Fsync the existing private pair before granting visibility to its pin."""
    def require_current():
        if may_publish() is not True:
            raise Refusal("DOCUMENT_COMPANION_EPOCH_REVOKED")
    p = Path(directory)
    base = store.path.resolve(strict=True).parent
    if not p.is_absolute() or p.resolve(strict=True) != p or not p.is_relative_to(base):
        raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
    fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        protected = os.fstat(fd)
        observed = p.lstat()
        if (protected.st_uid != os.geteuid() or protected.st_mode & 0o077
                or (protected.st_dev, protected.st_ino) != (observed.st_dev, observed.st_ino)):
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_UNAVAILABLE")
        # Do not fill the missing half of a potentially older checkpoint.
        for name in ("sealed-checkpoint", "controller-pins", _PINS_STAGING):
            try:
                os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise Refusal("DOCUMENT_COMPANION_CHECKPOINT_ALREADY_EXISTS")
        require_current()
        _write_once(fd, "sealed-checkpoint", body)
        require_current()
        _write_once(fd, _PINS_STAGING, canonical(pins).encode("utf-8"))
        # Flush staging before publication so a slow write cannot straddle
        # expiry and make the result visible. Readers refuse a pending name.
        os.fsync(fd)
        require_current()
        os.link(_PINS_STAGING, "controller-pins", src_dir_fd=fd, dst_dir_fd=fd,
                follow_symlinks=False)  # never replaces an existing pin
        require_current()
        os.unlink(_PINS_STAGING, dir_fd=fd)
        os.fsync(fd)
    finally:
        os.close(fd)


class AdviceWake:
    """Optional opt-in for one DEV document controller; never a model step.

    The server supplies a pinned reader/loader and the private local path
    before seeing any request. Use reader_factory when constructing the
    controller; use cycle() from the existing scheduler's step callback.
    """

    def __init__(self, *, checkpoint_dir, reader_factory, load_exact, maximum,
                 count_only_if_basis_missing=False, textual_evidence_request_sha256=None):
        if (not callable(reader_factory) or not callable(load_exact) or type(maximum) is not int
                or type(count_only_if_basis_missing) is not bool
                or (textual_evidence_request_sha256 is not None
                    and not hex64(textual_evidence_request_sha256))):
            raise Refusal("INVALID_DOCUMENT_COMPANION_RUNTIME")
        self._directory = checkpoint_dir
        self._reader = reader_factory
        self._loader = load_exact
        self._maximum = maximum
        self._count_only = count_only_if_basis_missing
        self._textual_request_sha256 = textual_evidence_request_sha256
        self._textual_options = {}
        if textual_evidence_request_sha256 is not None:
            # Explicit trusted fixture policy, never a request field. A
            # package with only the old reader still works in default mode;
            # opting in without the pinned parser fails before any claim.
            try:
                from dev.m04.textual_evidence_cards import PROFILE
            except ImportError as exc:
                raise Refusal("DOCUMENT_COMPANION_PROFILE_UNAVAILABLE") from exc
            self._textual_options = {"evidence_profile": PROFILE}
        self._active = False
        self._prepared = None

    def reader_factory(self, bound, running):
        if not self._active:
            raise Refusal("DOCUMENT_COMPANION_OUTSIDE_WAKE")
        reader = self._reader(bound, running)
        raw = self._loader(bound)

        def verify(request, lease, observation):
            if not self._active or self._prepared is not None or request != bound:
                raise Refusal("DOCUMENT_COMPANION_ATTEMPT_MISMATCH")
            if (self._textual_request_sha256 is not None
                    and digest(canonical(request).encode("utf-8")) != self._textual_request_sha256):
                raise Refusal("DOCUMENT_COMPANION_PROFILE_SUBJECT_MISMATCH")
            proposal, result = prepare_with_summary(request, lease, observation,
                    mode=MODE, load_exact=raw, is_running=running, max_file_bytes=self._maximum,
                    count_only_if_basis_missing=self._count_only, **self._textual_options)
            # Never keep observation bytes, raw material or a copied authority.
            self._prepared = (proposal, dict(lease), observation["observation_sha256"])
            return result
        return SimpleNamespace(read=reader.read,verify=verify)

    def cycle(self, supervisor, controller):
        if (self._active or type(supervisor) is not Supervisor
                or type(controller) is not AuthorizedDocuments):
            raise Refusal("INVALID_DOCUMENT_COMPANION_RUNTIME")
        if self._textual_request_sha256 is not None:
            request = strict_json(controller._request_wire)
            if (controller.request_sha256 != self._textual_request_sha256
                    or request["repository"] != "fixture/l06-advice"
                    or request["owner"] != "fixture-owner" or request["recipient"] != "fixture-recipient"):
                raise Refusal("DOCUMENT_COMPANION_PROFILE_SUBJECT_MISMATCH")
        self._active = True
        self._prepared = None
        try:
            cycle = supervisor.cycle(authorized_documents=controller)
            e = cycle["execution"]
            slot = self._prepared
            if (e["status"] != "DONE_VERIFIED" or e.get("task_id") != controller.task_id
                    or slot is None):
                return {**cycle,"companion":NONE}
            if slot[0] is None:
                return {**cycle,"companion":FACTS}
            try:
                self._seal(supervisor.store,controller,slot)
            except (Refusal,OSError,ValueError,TypeError):
                # The native receipt is already committed and must never be
                # rolled back, re-admitted, or replaced by a failed companion.
                return {**cycle,"companion":FACTS}
            return {**cycle,"companion":READY}
        finally:
            self._prepared = None
            self._active = False

    def _seal(self, store, controller, slot):
        candidate, lease, observed = slot
        task = controller.task_id
        with store.tx():
            controller.assert_store(store)
            row = store.db.execute("""SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop,
                     r.evidence AS private_receipt,r.generation AS receipt_generation
              FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c
              JOIN receipts r ON r.task_id=t.id WHERE t.id=? AND c.id=1""", (task,)).fetchone()
            if (row is None or row["status"] != "DONE_VERIFIED" or row["receipt_generation"] != row["generation"]
                    or row["global_stop"] or row["project_stop"]
                    or not _advice_epoch_is_current(store,task,row["generation"],controller.project)):
                raise Refusal("DOCUMENT_COMPANION_EPOCH_REVOKED")
            origin = store.provenance(task)
            request = validate_row(row,origin)
            # The worker may verify its original authorized work, never sign
            # or invent recipient authority. Authenticate the owner grant only.
            grant = controller.check_wire(canonical(origin["envelope"]).encode("utf-8"),"admit")
            receipt = strict_json(row["private_receipt"])
            validate_receipt(receipt,row,request)
            if (canonical(receipt["lease"]) != canonical(lease) or receipt["observation_sha256"] != observed
                    or lease["task_id"] != task):
                raise Refusal("DOCUMENT_COMPANION_ATTEMPT_MISMATCH")
            end=grant["claims"]["expires_at"]
            fence=store._scope_tx_cookie
            def permitted():
                controller.assert_store(store)
                return (store._scope_tx_cookie is fence and store.db.in_transaction and time.time()<end)
            pins=dict(trusted_lease=receipt["lease"],trusted_observation_sha256=receipt["observation_sha256"],
                      trusted_receipt_sha256=receipt["receipt_sha256"])
            sealed=seal_from_committed(candidate,**pins,trusted_candidate_sha256=candidate["candidate_sha256"],
                                      verified_result=receipt["result"],may_seal=permitted)
            pins["trusted_companion_sha256"]=sealed["companion_sha256"]
            body=private_checkpoint_bytes(sealed,**pins,may_checkpoint=permitted)
            _commit_private_pair(store,self._directory,body,pins,permitted)
