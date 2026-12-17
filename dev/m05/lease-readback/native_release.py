"""DEV only: native signed document readback -> read-only response release fence.

No listener/auth broker. Caller owns the current authenticated session, its
mutex, and a synchronous one-shot local frame handoff. No claimed iOS/HTTPS.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import hmac
import json
import math
from pathlib import Path
import runpy
import sqlite3
import threading
import time

from jarvis.authorized_documents import AuthorizedDocuments, validate_row
from jarvis.core import Store, Refusal, canonical

HERE = Path(__file__).resolve().parent
RENDER = runpy.run_path(str(HERE/"render_lease_document_check.py"))["render_document_check"]
SAFE_HEADERS = runpy.run_path(str(HERE.parent/"mobile_readback_response.py"))["SAFE_HEADERS"]
HEADERS = SAFE_HEADERS + (("Content-Type","text/html; charset=utf-8"),)
UNAVAILABLE = RENDER(None,expected_task_id=None,expected_receipt=None,authorized=False,decision_first=True)

class AlreadyHandedOff(RuntimeError):
    """Previous emission may have reached the consumer; never replay it."""

@dataclass(frozen=True)
class Grant:
    """Current SERVER grant; never instantiate from an unverified request."""
    recipient: str = field(repr=False)
    task_id: str = field(repr=False)
    receipt_sha256: str = field(repr=False)
    revision: int
    signed_read: bytes = field(repr=False)

@dataclass(frozen=True)
class Snapshot:
    grant: Grant = field(repr=False)
    # Entries from the verified native store, not from caller headers.
    stop_epoch: int
    generation: int
    attempt: int
    created: float
    signature_expires: int
    wire: str = field(repr=False)
    advice: object = field(default=None,repr=False)

class Prepared:
    """In-process attempt; cannot be consumed twice after uncertain output."""
    def __init__(self, owner, snapshot, html, deadline):
        self._owner=owner
        self._snap=snapshot
        self._html=html
        self._deadline=deadline
        self._pending=True
        self._use=threading.Lock()

    def consume(self, owner):
        with self._use:
            if owner is not self._owner or not self._pending:
                raise AlreadyHandedOff("mobile frame already consumed or outside request")
            self._pending=False
            return self._snap,self._html,self._deadline

def _same_hex(a,b):
    return (type(a) is str and type(b) is str and len(a)==len(b)==64
            and all(c in "0123456789abcdef" for c in a+b) and hmac.compare_digest(a,b))

class NativeRelease:
    def __init__(self, controller, view_store, fence_store, *, locked_authority,
                 max_receipt_age, max_prepared_age, wall_time=time.time, ticks=time.monotonic,
                 advice_for_current=None, decision_rule=None):
        if (type(controller) is not AuthorizedDocuments or type(view_store) is not Store
                or type(fence_store) is not Store or fence_store.db is view_store.db
                or not callable(locked_authority) or (advice_for_current is not None and not callable(advice_for_current)) or
                (decision_rule is not None and (advice_for_current is None or not callable(decision_rule))) or
                not all(type(n) in (float,int) and math.isfinite(n) and 0<n<=3600
                        for n in (max_receipt_age,max_prepared_age))):
            raise ValueError("invalid DEV release configuration")
        controller.assert_store(fence_store)
        controller.assert_store(view_store)
        self.ctrl,self.view,self.fence=controller,view_store,fence_store
        self.authority=locked_authority
        self.max_receipt_age,self.max_prepared_age=max_receipt_age,max_prepared_age
        self.wall,self.ticks=wall_time,ticks
        self.advice_reader=advice_for_current
        self.decision_rule=decision_rule
        self.advice_impl=(runpy.run_path(str(HERE/"documentary_advice_view.py")) if advice_for_current is not None else None)

    def _fresh(self, created):
        now=self.wall()
        return (type(created) in (int,float) and type(now) in (int,float)
                and math.isfinite(now) and math.isfinite(created)
                and 0<=now-created<self.max_receipt_age)

    def _snapshot(self, grant, recipient):
        # The caller holds its authorization lock AND the SQLite reservation
        # on the very same Store. No mutating controller entry point is called.
        if (type(grant) is not Grant or not self.fence.db.in_transaction
                or type(recipient) is not str or grant.recipient!=recipient
                or not _same_hex(grant.task_id,self.ctrl.task_id)
                or not _same_hex(grant.receipt_sha256,grant.receipt_sha256)
                or type(grant.revision) is not int or grant.revision<1
                or type(grant.signed_read) is not bytes):
            return None
        self.ctrl.assert_store(self.fence)
        db=self.fence.db
        row=db.execute("""SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop,
                    r.created AS receipt_created,r.generation AS receipt_generation
                FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c
                JOIN receipts r ON r.task_id=t.id WHERE t.id=? AND c.id=1""",(grant.task_id,)).fetchone()
        if (row is None or row["project"]!=self.ctrl.project or row["status"]!="DONE_VERIFIED"
                or row["project_stop"] or row["global_stop"] or row["attempts"]<1
                or row["receipt_generation"]!=row["generation"] or not self._fresh(row["receipt_created"])):
            return None
        request=validate_row(row,self.fence.provenance(grant.task_id))
        if request["recipient"]!=recipient:
            return None
        epoch=db.execute("""SELECT COALESCE(MAX(seq),0) FROM events
            WHERE kind IN ('STOP','RESUME')
              AND (json_type(detail,'$.project')='null' OR json_extract(detail,'$.project')=?)""",
            (self.ctrl.project,)).fetchone()[0]
        # M03 does its own signed recipient check and verifies the actual native
        # result. A second connection is used because read_result begins a read tx.
        e=self.ctrl.read_result(self.view,grant.signed_read)
        if not (_same_hex(e["task_id"],grant.task_id)
                and _same_hex(e["receipt_sha256"],grant.receipt_sha256)
                and self._fresh(row["receipt_created"])):
            return None
        # M03 has already parsed and authenticated this same signed envelope.
        expiry=json.loads(grant.signed_read)["claims"]["expires_at"]
        if type(expiry) is not int or time.time()>=expiry:
            return None

        wire=canonical(e)
        choice=None
        completion=db.execute("""SELECT COALESCE(MAX(seq),0) FROM events
                                  WHERE kind='DONE_VERIFIED' AND task_id=?""",(grant.task_id,)).fetchone()[0] if self.advice_reader is not None else 0
        # A fresh visit after STOP -> RESUME may still read the old native
        # counts. The V2 companion has no newly admitted decision epoch: it
        # cannot become the current advice again just because STOP is lifted.
        if self.advice_reader is not None and type(completion) is int and completion>epoch:
            def may_release():
                return (self.fence.db.in_transaction and self._fresh(row["receipt_created"])
                        and time.time()<expiry)
            # The authority API alone turns missing/stale OPTIONAL advice into
            # COUNT_ONLY. An authority Refusal is never converted to old counts.
            option=self.advice_reader(self.ctrl,self.view,self.fence,signed_read=grant.signed_read,
                                      current_readback=json.loads(wire),may_release=may_release)
            choice=self.advice_impl["present"](option,json.loads(wire),
                      decision_rule=self.decision_rule,current=may_release)
            # Citation lookup may conclude that the read grant is no longer
            # current. Do not retain counts from the pre-citation check.
            self.ctrl.assert_store(self.fence)
            self.ctrl.assert_store(self.view)
            self.ctrl.check_wire(grant.signed_read,"read")
            if not may_release():
                return None
        return Snapshot(grant,epoch,row["generation"],row["attempts"],row["receipt_created"],expiry,wire,choice)

    def _capture(self, grant, recipient):
        try:
            return self._snapshot(grant,recipient)
        except (Refusal, ValueError, OSError, sqlite3.Error, KeyError, TypeError):
            return None


    def _render_snapshot(self,snap,*,facts_only=False):
        e=json.loads(snap.wire)
        lead=None if self.advice_reader is None else self.advice_impl["render_lead"](None if facts_only else snap.advice)
        return RENDER(e,expected_task_id=snap.grant.task_id,
                      expected_receipt=snap.grant.receipt_sha256,authorized=True,
                      decision_first=True,advice_lead=lead)

    def prepare(self, recipient):
        snap=None
        start=self.ticks()
        try:
            with self.authority() as grant:
                if type(grant) is Grant and grant.recipient==recipient:
                    with self.fence.tx():
                        snap=self._capture(grant,recipient)
        except (Refusal, OSError, sqlite3.Error, RuntimeError):
            snap=None
        body=UNAVAILABLE
        if snap is not None:
            body=self._render_snapshot(snap)
        return Prepared(self,snap,body,start+self.max_prepared_age)

    def handoff(self, recipient, prepared, emit):
        """One application-frame handoff. Exceptions after emit are not retried."""
        if type(prepared) is not Prepared:
            raise AlreadyHandedOff("mobile preparation not valid")
        prev,body,deadline=prepared.consume(self)
        if prev is None:
            return emit(200,HEADERS,UNAVAILABLE)
        emitted=False
        try:
            with self.authority() as grant, self.fence.tx():
                new=self._capture(grant,recipient)
                ticks=self.ticks()
                if (new is None or replace(new,advice=None)!=replace(prev,advice=None)
                        or not self._fresh(new.created) or time.time()>=new.signature_expires
                        or not math.isfinite(ticks) or ticks>=deadline):
                    body=UNAVAILABLE
                elif new.advice!=prev.advice:
                    # Same verified, authorized document, but a different or
                    # unavailable advisory version. Old advice never crosses.
                    body=self._render_snapshot(new,facts_only=True)
                emitted=True
                return emit(200,HEADERS,body)
        except (Refusal, OSError, sqlite3.Error, RuntimeError):
            if emitted:
                raise
            # Before an emission certain to not have started, one safe response.
            return emit(200,HEADERS,UNAVAILABLE)
