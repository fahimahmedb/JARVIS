"""One explicitly authorized documentary request through the native queue.

The configured controller lacks any default identity/transport. Approval and
readback signatures come from separate trusted entry adapters, not model input.
The Git reader receives only the frozen request and an active lease callback.
"""
from __future__ import annotations

import json
import os
import re
import stat
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .core import MAX_BYTES, Refusal, canonical, digest

OP = "authorized_document_read"
ORIGIN = "owner-authorized-document/v1"
RECEIPT = "JARVIS-M03-AUTHORIZED-DOCUMENT-RECEIPT/1"
INPUT_NAME = "authorized-seven-files"
POLICY = "authorized-7-literal-files-v1"
DOMAIN = b"jarvis-m03-authorized-documents/v1\n"
WITHDRAW_DOMAIN = b"jarvis-m03-authorized-document-withdrawal/v1\n"
_WITHDRAW_EVENT = "M03_AUTHORIZED_DOCUMENT_WITHDRAWN"
_WITHDRAW_PENDING = "DOCUMENT_OWNER_WITHDRAWN_BEFORE_CLAIM"
_WITHDRAW_UNCERTAIN = "DOCUMENT_OWNER_WITHDRAWN_EFFECT_UNKNOWN"
M04_SUMMARY = "JARVIS-M04-LEASE-DOCUMENT-CHECK/1"
L06_PLAN_SHA256 = "81b6542546b6537788abda0eed4bea2649184db25ea0e5428b5a41814cb413b5"
HEX = {n: re.compile(r"[0-9a-f]{%d}\Z" % n) for n in (40, 64, 128)}
PRINCIPAL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_:@.-]{0,127}\Z")
PROJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
FILE_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")
MAX_WIRE = 16384
MAX_TTL = 3600
MAX_FILES = 7
LEASE_OWNER = "authorized-document-worker"
MAX_QUERIES_PER_FILE = 8
_COUNTS = {"documents", "queries", "matched_terms", "distinct_matched_lines", "total_occurrences"}


def _hex(value, size):
    return type(value) is str and HEX[size].fullmatch(value) is not None


def _match(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _copy(value):
    return json.loads(canonical(value))


def _digest(value):
    return digest(canonical(value).encode("utf-8"))


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _parse(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_WIRE:
        raise Refusal("DOCUMENT_APPROVAL_WIRE_INVALID")
    try:
        candidate = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
        if canonical(candidate).encode("utf-8") != raw or type(candidate) is not dict:
            raise ValueError("not canonical")
        return candidate
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise Refusal("DOCUMENT_APPROVAL_WIRE_INVALID") from exc


def _checked_files(files):
    if type(files) is not list or len(files) != MAX_FILES:
        raise Refusal("DOCUMENT_REQUEST_SCOPE_INVALID")
    seen = set()
    for entry in files:
        if (type(entry) is not dict or set(entry) not in (
                {"path", "blob_oid", "terms"}, {"path", "blob_oid", "terms", "sha256"})):
            raise Refusal("DOCUMENT_REQUEST_SCOPE_INVALID")
        p, b, q = entry["path"], entry["blob_oid"], entry["terms"]
        if (type(p) is not str or len(p) > 384
                or not all(_match(part, FILE_PART) for part in p.split("/"))
                or p in seen or not _hex(b, 40)
                or ("sha256" in entry and not _hex(entry["sha256"], 64))
                or type(q) is not list or not 1 <= len(q) <= MAX_QUERIES_PER_FILE
                or any(type(term) is not str or not 1 <= len(term) <= 120
                       or term != term.strip() or any(unicodedata.category(c)[0] == "C" for c in term)
                       for term in q)
                or len(set(q)) != len(q)):
            raise Refusal("DOCUMENT_REQUEST_SCOPE_INVALID")
        seen.add(p)
    return _copy(files)


def build_request(*, project, owner, repository, commit, recipient, files):
    if (not _match(project, PROJECT) or not _match(owner, PRINCIPAL)
            or not _match(recipient, PRINCIPAL) or not _match(repository, REPOSITORY)
            or len(repository) > 180
            or not _hex(commit, 40)):
        raise Refusal("DOCUMENT_REQUEST_SCOPE_INVALID")
    request = dict(owner=owner, repository=repository, commit=commit,
                   recipient=recipient, files=_checked_files(files))
    request["task_id"] = _digest([POLICY, project, request])
    return request


def request_from_pinned_plan(raw, *, expected_sha256, project, owner, recipient):
    """Project exact, previously reviewed M04 plan metadata; grants no access."""
    if type(raw) is not bytes or not _hex(expected_sha256, 64) or digest(raw) != expected_sha256:
        raise Refusal("DOCUMENT_PLAN_PIN_MISMATCH")
    try:
        plan = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
        if (type(plan) is not dict or plan["schema"] != "JARVIS-M04-DOSSIER/1"
                or plan["mode"] != "HISTORICAL_CAPTURE_ONLY"):
            raise ValueError("not a reviewed plan")
        files = []
        for source in plan["sources"]:
            if set(source) != {"path", "blob_oid", "sha256", "queries"}:
                raise ValueError("bad source")
            files.append(dict(path=source["path"], blob_oid=source["blob_oid"],
                              sha256=source["sha256"], terms=source["queries"]))
        return build_request(project=project, owner=owner, repository=plan["repository"],
                             commit=plan["commit"], recipient=recipient, files=files)
    except (KeyError, ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise Refusal("DOCUMENT_PLAN_INVALID") from exc


def _check_times(claims, now, *, historical=False):
    a, b = claims["issued_at"], claims["expires_at"]
    return (type(a) is int and type(b) is int and 0 <= a < b <= a + MAX_TTL
            and (historical or a <= now < b))


def _approval_wire(raw, action, verify, now, *, historical=False):
    envelope = _parse(raw)
    if set(envelope) != {"claims", "signature"} or not _hex(envelope["signature"], 128):
        raise Refusal("DOCUMENT_APPROVAL_REQUIRED")
    claims = envelope["claims"]
    keys = {"action", "audience", "principal", "project", "issued_at", "expires_at",
            "request" if action == "admit" else "task_id"}
    if (type(claims) is not dict or set(claims) != keys or claims["action"] != action
            or not _match(claims["audience"], PRINCIPAL) or not _match(claims["principal"], PRINCIPAL)
            or not _match(claims["project"], PROJECT)):
        raise Refusal("DOCUMENT_APPROVAL_REQUIRED")
    if not _check_times(claims, now, historical=historical):
        raise Refusal("DOCUMENT_APPROVAL_EXPIRED_OR_INVALID")
    try:
        trusted = verify(DOMAIN + canonical(claims).encode("utf-8"),
                         bytes.fromhex(envelope["signature"]))
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise Refusal("DOCUMENT_APPROVAL_REQUIRED") from exc
    if trusted is not True:
        raise Refusal("DOCUMENT_APPROVAL_REQUIRED")
    return envelope


def _withdraw_wire(raw, verify, now):
    envelope = _parse(raw)
    if set(envelope) != {"claims", "signature"} or not _hex(envelope["signature"],128):
        raise Refusal("DOCUMENT_WITHDRAWAL_REQUIRED")
    claims=envelope["claims"]
    if (type(claims) is not dict or set(claims) != {
            "action","audience","principal","project","issued_at","expires_at","task_id","origin_sha256"}
            or claims["action"] != "withdraw" or not _match(claims["project"],PROJECT)
            or not _match(claims["principal"],PRINCIPAL) or not _match(claims["audience"],PRINCIPAL)
            or not _hex(claims["task_id"],64) or not _hex(claims["origin_sha256"],64)):
        raise Refusal("DOCUMENT_WITHDRAWAL_REQUIRED")
    if not _check_times(claims,now):
        raise Refusal("DOCUMENT_WITHDRAWAL_EXPIRED")
    try:
        trusted=verify(WITHDRAW_DOMAIN + canonical(claims).encode("utf-8"),
                       bytes.fromhex(envelope["signature"]))
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise Refusal("DOCUMENT_WITHDRAWAL_REQUIRED") from exc
    if trusted is not True:
        raise Refusal("DOCUMENT_WITHDRAWAL_REQUIRED")
    return envelope


def _expected(stored_sha):
    return {"policy": POLICY, "request_sha256": stored_sha}


def _request_shape(request, project):
    if type(request) is not dict or set(request) != {
            "owner", "repository", "commit", "recipient", "files", "task_id"}:
        raise Refusal("DOCUMENT_REQUEST_SCOPE_INVALID")
    correct = build_request(project=project, **{k: v for k, v in request.items() if k != "task_id"})
    if canonical(correct) != canonical(request):
        raise Refusal("DOCUMENT_REQUEST_SCOPE_INVALID")
    return correct


def validate_row(row, origin):
    """Store structural fail-closed check, not a persisted signature trust decision."""
    if (type(origin) is not dict or set(origin) != {"kind", "envelope", "request_sha256"}
            or origin["kind"] != ORIGIN or not _hex(origin["request_sha256"], 64)):
        raise Refusal("DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH")
    env = origin["envelope"]
    if (type(env) is not dict or set(env) != {"claims", "signature"}
            or not _hex(env["signature"], 128) or type(env["claims"]) is not dict):
        raise Refusal("DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH")
    claims = env["claims"]
    if (set(claims) != {"action", "audience", "principal", "project", "issued_at", "expires_at", "request"}
            or claims["action"] != "admit" or claims["project"] != row["project"]
            or not _match(claims["audience"], PRINCIPAL)
            or not _check_times(claims, 0, historical=True)):
        raise Refusal("DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH")
    request = _request_shape(claims["request"], row["project"])
    if (claims["principal"] != request["owner"] or row["id"] != request["task_id"]
            or row["op"] != OP or row["input"] != INPUT_NAME or row["capability"] != "local"
            or origin["request_sha256"] != _digest(request) or row["source_sha"] != origin["request_sha256"]
            or row["expected"] != canonical(_expected(row["source_sha"]))):
        raise Refusal("DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH")
    return request


def _binding(row):
    return dict(task_id=row["id"], generation=row["generation"], attempt_count=row["attempts"],
                request_sha256=row["source_sha"], lease_id=_digest(
                    ["document-lease-v1", row["id"], row["generation"], row["attempts"],
                     row["owner"], row["source_sha"]]))


def _summary(summary, request):
    if (type(summary) is not dict or set(summary) != {"schema", "status", *_COUNTS}
            or summary["schema"] != M04_SUMMARY or summary["status"] != "LITERAL_FIELDS_RECOMPUTED"
            or any(type(summary[k]) is not int or not 0 <= summary[k] <= 16_777_216 for k in _COUNTS)
            or summary["documents"] != MAX_FILES
            or summary["queries"] != sum(len(f["terms"]) for f in request["files"])
            or summary["matched_terms"] > summary["queries"]
            or summary["distinct_matched_lines"] > summary["total_occurrences"]
            or summary["matched_terms"] > summary["total_occurrences"]
            or (summary["total_occurrences"] > 0) != (summary["distinct_matched_lines"] > 0)):
        raise Refusal("DOCUMENT_REVIEW_INVALID")
    return _copy(summary)


def validate_receipt(receipt, row, request):
    if (type(receipt) is not dict or set(receipt) != {
            "schema", "result", "lease", "observation_sha256", "receipt_sha256"}
            or receipt["schema"] != RECEIPT or not _hex(receipt["observation_sha256"], 64)
            or receipt["receipt_sha256"] != _digest({k: v for k, v in receipt.items() if k != "receipt_sha256"})):
        raise Refusal("DOCUMENT_RECEIPT_INVARIANT_FAILURE")
    bound = receipt["lease"]
    if (type(bound) is not dict or set(bound) != {"task_id", "generation", "attempt_count", "request_sha256", "lease_id"}
            or bound["task_id"] != row["id"] or type(bound["generation"]) is not int
            or bound["generation"] != row["generation"] or bound["generation"] != 1
            or type(bound["attempt_count"]) is not int or bound["attempt_count"] != row["attempts"]
            or bound["attempt_count"] != 1 or bound["request_sha256"] != row["source_sha"]
            or bound["lease_id"] != _binding(dict(row, owner=LEASE_OWNER))["lease_id"]):
        raise Refusal("DOCUMENT_RECEIPT_INVARIANT_FAILURE")
    _summary(receipt["result"], request)


@dataclass(frozen=True)
class DocumentSizePolicy:
    """Optional preflight using byte counts from the exact commit/path/blob.

    The provider is trusted controller configuration, not signed request
    metadata or a second grant. Its scope and limit must match the reader.
    The latter still checks actual bytes after a lease is acquired.
    """
    inspect_exact_size: Callable
    max_file_bytes: int = 524288
    max_total_bytes: int = 2097152

    def __post_init__(self):
        if (not callable(self.inspect_exact_size) or type(self.max_file_bytes) is not int
                or type(self.max_total_bytes) is not int
                or not 1 <= self.max_file_bytes <= MAX_BYTES
                or not self.max_file_bytes <= self.max_total_bytes <= 2097152):
            raise Refusal("DOCUMENT_SIZE_POLICY_INVALID")

    def check(self, request):
        total = 0
        for file in request["files"]:
            try:
                size = self.inspect_exact_size(file["path"], file["blob_oid"])
            except (Refusal, ValueError, TypeError, OSError) as exc:
                raise Refusal("DOCUMENT_SIZE_METADATA_UNAVAILABLE_BEFORE_CLAIM") from exc
            if type(size) is not int or size < 1:
                raise Refusal("DOCUMENT_SIZE_METADATA_UNAVAILABLE_BEFORE_CLAIM")
            if size > self.max_file_bytes:
                raise Refusal("DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM")
            total += size
            if total > self.max_total_bytes:
                raise Refusal("DOCUMENT_TOTAL_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM")


_ALTERNATIVE_EVENT = "M03_DOCUMENT_ALTERNATIVE_RECORDED"
_AMBIGUOUS_BLOCKS = {"STOP_EFFECT_OUTCOME_UNKNOWN", "DOCUMENT_LEASE_EXPIRED_NO_REPLAY",
                     _WITHDRAW_UNCERTAIN}


@dataclass(frozen=True)
class DocumentAlternativeBasis:
    """Proof of an ambiguous blocked task, not authorization to touch it."""
    runtime: AuthorizedDocuments
    origin_sha256: str
    generation: int
    attempts: int
    reason: str


def _blocked_document_basis(store, runtime):
    runtime.assert_store(store)
    row = store.db.execute("SELECT * FROM tasks WHERE id=?", (runtime.task_id,)).fetchone()
    if (row is None or row["project"] != runtime.project or row["source_sha"] != runtime.request_sha256
            or row["status"] != "BLOCK" or row["attempts"] != 1
            or row["generation"] != 2 or row["reason"] not in _AMBIGUOUS_BLOCKS
            or store.db.execute("SELECT 1 FROM receipts WHERE task_id=?", (runtime.task_id,)).fetchone()):
        raise Refusal("DOCUMENT_ALTERNATIVE_BASIS_NOT_AMBIGUOUS")
    origin = store.provenance(runtime.task_id)
    validate_row(row, origin)
    # Authenticating the past scope does NOT renew the expired/stopped
    # authority to work on that source. This path never opens its repository.
    original = _approval_wire(canonical(origin["envelope"]).encode("utf-8"), "admit",
                              runtime._owner_verify, int(time.time()), historical=True)
    runtime._check_claim_scope(original["claims"], "admit")
    return DocumentAlternativeBasis(runtime, _digest(origin), row["generation"],
                                    row["attempts"], row["reason"])


def capture_document_alternative_basis(store, blocked):
    """Snapshot an already known blocked scope through its trusted controller."""
    if type(blocked) is not AuthorizedDocuments:
        raise Refusal("DOCUMENT_ALTERNATIVE_BASIS_REQUIRED")
    with store.tx():
        return _blocked_document_basis(store, blocked)


def admit_document_alternative(store, approved, owner_wire, basis):
    """Record the blocked-context link while admitting independent signed work.

    No model, source reader, notification, or authority for the blocked task.
    A valid B approval is required even if A is authentically uncertain.
    """
    if (type(approved) is not AuthorizedDocuments or type(basis) is not DocumentAlternativeBasis
            or type(basis.runtime) is not AuthorizedDocuments
            or approved.project == basis.runtime.project):
        raise Refusal("DOCUMENT_ALTERNATIVE_MUST_BE_INDEPENDENT")
    return record_admission(store, approved, owner_wire, _alternative=basis)


def record_admission(store, runtime, raw, *, _alternative=None):
    runtime.assert_store(store)
    env = runtime.check_wire(raw, "admit")
    req = env["claims"]["request"]
    sha = _digest(req)
    origin = dict(kind=ORIGIN, envelope=env, request_sha256=sha)
    # This is read-only pinned object metadata, outside the queue lock.
    # A previously admitted identical request needs no size lookup to dedupe.
    preflight_refusal = None
    # STOP still has priority; the later writer repeats these checks.
    initial = store.db.execute("""SELECT c.stopped AS global_stop,
           COALESCE((SELECT stopped FROM projects WHERE id=?),0) AS project_stop,
           EXISTS(SELECT 1 FROM tasks WHERE id=?) AS already_queued
           FROM control c WHERE c.id=1""", (runtime.project, req["task_id"])).fetchone()
    if initial["global_stop"]:
        raise Refusal("GLOBAL_STOP")
    if initial["project_stop"]:
        raise Refusal("PROJECT_STOP")
    if runtime.size_policy is not None and not initial["already_queued"]:
        try:
            runtime.size_policy.check(req)
        except Refusal as exc:
            preflight_refusal = exc
    with store.tx():
        runtime.assert_store(store)
        runtime.check_wire(raw, "admit")
        if store.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
            raise Refusal("GLOBAL_STOP")
        project = runtime.project
        state = store.db.execute("SELECT stopped FROM projects WHERE id=?", (project,)).fetchone()
        if state is not None and state["stopped"]:
            raise Refusal("PROJECT_STOP")
        if project in store._fixture_catalog():
            raise Refusal("D04_CATALOG_RESERVED")
        old = store.db.execute("SELECT * FROM tasks WHERE id=?", (req["task_id"],)).fetchone()
        if old is not None:
            old_origin = store.provenance(req["task_id"])
            if validate_row(old, old_origin) != req:
                raise Refusal("CONFLICTING_ADMISSION")
            # A matching workload id is not a request to transfer an earlier
            # admission to a different configured service audience.
            runtime._check_claim_scope(old_origin["envelope"]["claims"], "admit")
            return {"status": "NO_CHANGE_REQUIRED", "task_id": req["task_id"]}
        if preflight_refusal is not None:
            raise preflight_refusal
        if _alternative is not None:
            if (type(_alternative) is not DocumentAlternativeBasis
                    or type(_alternative.runtime) is not AuthorizedDocuments
                    or runtime.project == _alternative.runtime.project
                    or _blocked_document_basis(store, _alternative.runtime) != _alternative):
                raise Refusal("DOCUMENT_ALTERNATIVE_BASIS_CHANGED")
            if not _check_times(env["claims"],time.time()):
                raise Refusal("DOCUMENT_APPROVAL_EXPIRED_OR_INVALID")
        store.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project,))
        store.db.execute(
            "INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (req["task_id"], project, OP, INPUT_NAME, sha, canonical(_expected(sha)),
             POLICY, 0, "local", "PENDING"))
        store.event("SUBMITTED", req["task_id"], origin=origin, origin_sha256=_digest(origin))
        if _alternative is not None:
            store.event(_ALTERNATIVE_EVENT, req["task_id"], blocked_task_id=_alternative.runtime.task_id,
                        blocked_origin_sha256=_alternative.origin_sha256, blocked_reason=_alternative.reason,
                        blocked_generation=_alternative.generation, blocked_attempts=_alternative.attempts,
                        approved_origin_sha256=_digest(origin), blocked_effect="UNKNOWN_NOT_REPLAYED")
        return {"status": "PENDING", "task_id": req["task_id"]}


@dataclass(frozen=True)
class DocumentClaimBlock:
    """An authenticated-document dispatch reached a refusal, never a lease."""
    execution: dict


class AuthorizedDocuments:
    """Explicit trusted composition; no default signing key, repository, or path."""
    def __init__(self, *, project, request, audience, db_path, db_identity,
                 service_uid, trusted_owner_verify: Callable, trusted_recipient_verify: Callable,
                 reader_factory: Callable, size_policy: DocumentSizePolicy | None = None):
        if (not _match(project, PROJECT) or not _match(audience, PRINCIPAL)
                or not all(callable(value) for value in (trusted_owner_verify, trusted_recipient_verify, reader_factory))
                or type(service_uid) is not int or service_uid <= 0
                or (size_policy is not None and type(size_policy) is not DocumentSizePolicy)
                or type(db_identity) is not tuple or len(db_identity) != 2
                or any(type(n) is not int or n < 0 for n in db_identity)):
            raise Refusal("DOCUMENT_RUNTIME_CONFIG_INVALID")
        self.project = project
        self.audience = audience
        self._request_wire = canonical(_request_shape(request, project))
        self.request_sha256 = digest(self._request_wire.encode("utf-8"))
        self.task_id = request["task_id"]
        self._db_path = Path(db_path).absolute()
        self._db_identity = db_identity
        self._service_uid = service_uid
        self._owner_verify = trusted_owner_verify
        self._recipient_verify = trusted_recipient_verify
        self._reader_factory = reader_factory
        self.size_policy = size_policy

    def assert_store(self, store):
        if (store.path.absolute() != self._db_path or store._scope_identity != self._db_identity):
            raise Refusal("DOCUMENT_STORE_IDENTITY_MISMATCH")
        store._scope_file_guard()
        try:
            visible = self._db_path.lstat()
            parent = self._db_path.parent.stat()
            canonical_path = self._db_path.resolve(strict=True) == self._db_path
        except OSError as exc:
            raise Refusal("DOCUMENT_STORE_IDENTITY_MISMATCH") from exc
        if (not canonical_path or not stat.S_ISREG(visible.st_mode)
                or (visible.st_dev, visible.st_ino) != self._db_identity or visible.st_nlink != 1
                or os.geteuid() != self._service_uid or visible.st_uid != self._service_uid
                or visible.st_mode & 0o077 or parent.st_uid != self._service_uid
                or parent.st_mode & 0o077):
            raise Refusal("DOCUMENT_STORE_IDENTITY_MISMATCH")

    def _check_claim_scope(self, c, action):
        request = json.loads(self._request_wire)
        principal = request["owner" if action == "admit" else "recipient"]
        if (c["principal"] != principal or c["project"] != self.project or c["audience"] != self.audience
                or (action == "admit" and canonical(c["request"]) != self._request_wire)
                or (action == "read" and c["task_id"] != self.task_id)):
            raise Refusal("DOCUMENT_APPROVAL_SCOPE_MISMATCH")

    def check_wire(self, raw, action):
        verify = self._owner_verify if action == "admit" else self._recipient_verify
        env = _approval_wire(raw, action, verify, int(time.time()))
        c = env["claims"]
        self._check_claim_scope(c, action)
        # Signature verification (often a subprocess) is not instantaneous.
        # Neither admission nor delivery may use the clock before it started.
        if not _check_times(c, time.time()):
            raise Refusal("DOCUMENT_APPROVAL_EXPIRED_OR_INVALID")
        return env

    def admit(self, store, raw):
        return record_admission(store, self, raw)

    def _checked_withdrawal(self, raw):
        env=_withdraw_wire(raw,self._owner_verify,time.time())
        c=env["claims"]
        request=json.loads(self._request_wire)
        if (c["principal"] != request["owner"] or c["project"] != self.project
                or c["audience"] != self.audience or c["task_id"] != self.task_id):
            raise Refusal("DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH")
        if not _check_times(c,time.time()):
            raise Refusal("DOCUMENT_WITHDRAWAL_EXPIRED")
        return env

    def withdraw(self, store, raw):
        """Close the exact old admission, never reauthorize time, read, or replay."""
        self.assert_store(store)
        env=self._checked_withdrawal(raw)
        c=env["claims"]
        with store.tx():
            self.assert_store(store)
            row=store.db.execute("SELECT * FROM tasks WHERE id=?", (self.task_id,)).fetchone()
            if row is None:
                raise Refusal("DOCUMENT_WITHDRAWAL_TARGET_NOT_ADMITTED")
            origin=store.provenance(self.task_id)
            req=validate_row(row,origin)
            if (row["project"] != self.project or row["source_sha"] != self.request_sha256
                    or c["origin_sha256"] != _digest(origin) or not self._is_original_audience(origin)):
                raise Refusal("DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH")
            historical=_approval_wire(canonical(origin["envelope"]).encode("utf-8"),"admit",
                                      self._owner_verify,time.time(),historical=True)
            self._check_claim_scope(historical["claims"],"admit")
            if req["task_id"] != self.task_id:
                raise Refusal("DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH")
            # Verify the live owner wire again at the actual serialization
            # point. Nothing is renewed if the withdrawal itself expired.
            if self._checked_withdrawal(raw) != env:
                raise Refusal("DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH")
            if row["status"] == "BLOCK":
                return dict(status="NO_CHANGE_REQUIRED",task_id=self.task_id,reason=row["reason"])
            if row["status"] == "DONE_VERIFIED":
                # Preserve the exact past evidence. This owner change
                # withdraws only current advice, not the historical facts.
                if store.db.execute("SELECT 1 FROM events WHERE task_id=? AND kind=? LIMIT 1",
                                    (self.task_id,_WITHDRAW_EVENT)).fetchone():
                    return dict(status="NO_CHANGE_REQUIRED",task_id=self.task_id,
                                reason="DOCUMENT_ADVICE_RETIRED")
                store.event(_WITHDRAW_EVENT,self.task_id,original_origin_sha256=c["origin_sha256"],
                            withdrawal_sha256=_digest(env),generation=row["generation"],
                            attempts=row["attempts"],effect="HISTORY_PRESERVED_ADVICE_RETIRED")
                return dict(status="RETIRED_HISTORY_PRESERVED",task_id=self.task_id,
                            reason="DOCUMENT_ADVICE_RETIRED")
            if row["status"] == "PENDING" and row["generation"] == row["attempts"] == 0:
                reason, result = _WITHDRAW_PENDING, "WITHDRAWN_BEFORE_CLAIM"
                terminal=row
            elif row["status"] == "LEASED" and row["generation"] == row["attempts"] == 1:
                reason, result = _WITHDRAW_UNCERTAIN, "WITHDRAWN_EFFECT_UNKNOWN"
                terminal={"id":self.task_id,"generation":row["generation"]+1}
                store.db.execute("UPDATE tasks SET generation=generation+1 WHERE id=?", (self.task_id,))
            else:
                raise Refusal("DOCUMENT_ATTEMPT_IDENTITY_MISMATCH")
            store._terminal(terminal,"BLOCK",reason)
            store.event(_WITHDRAW_EVENT,self.task_id,original_origin_sha256=c["origin_sha256"],
                        withdrawal_sha256=_digest(env),generation=terminal["generation"],
                        attempts=row["attempts"],effect="NOT_STARTED" if reason==_WITHDRAW_PENDING else "UNKNOWN")
            return dict(status=result,task_id=self.task_id,reason=reason)

    def _is_original_audience(self, origin):
        # A caller validates the stored row against this origin first.
        # Service configuration can drift on reopen without changing task ID.
        return origin["envelope"]["claims"]["audience"] == self.audience

    @staticmethod
    def _owner_grant_is_current(origin, now):
        return _check_times(origin["envelope"]["claims"], now)

    def _before_claim_refusal(self, origin):
        expired = "DOCUMENT_APPROVAL_EXPIRED_BEFORE_CLAIM"
        if not self._owner_grant_is_current(origin, time.time()):
            return expired
        try:
            self.check_wire(canonical(origin["envelope"]).encode("utf-8"), "admit")
        except Refusal as exc:
            if str(exc) == "DOCUMENT_APPROVAL_EXPIRED_OR_INVALID":
                return expired
            return "DOCUMENT_APPROVAL_REFUSED_BEFORE_CLAIM"
        return None  # check_wire also rechecks time after signature verification

    def _pending_size_check(self, store, schedule=None):
        # Account for a changed limit/cache after admission/reopen. An
        # expired or untrusted persisted grant doesn't even enter the size
        # inspector. Store.claim repeats current authority under its lock.
        pending_sql = """SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                     CROSS JOIN control c WHERE t.id=? AND t.project=? AND t.source_sha=?
                     AND t.op=? AND t.status='PENDING' AND p.stopped=0 AND c.id=1 AND c.stopped=0"""
        if self.size_policy is None:
            return None
        args = (self.task_id, self.project, self.request_sha256, OP)
        row = store.db.execute(pending_sql, args).fetchone()
        if row is None:
            return None
        origin = store.provenance(self.task_id)
        req = validate_row(row, origin)
        if not self._is_original_audience(origin):
            return None
        reason = self._before_claim_refusal(origin)
        if reason is None:
            try:
                self.size_policy.check(req)
            except Refusal as exc:
                reason = str(exc)
        if reason is None:
            return None
        with store.tx():
            self.assert_store(store)
            current = store.db.execute(pending_sql, args).fetchone()
            if (current is None or store.provenance(self.task_id) != origin
                    or not self._is_original_audience(origin)):
                return None
            if schedule is not None:
                schedule._assert_selected_locked(store, self)
            if current["generation"] != 0 or current["attempts"] != 0:
                raise Refusal("DOCUMENT_ATTEMPT_IDENTITY_MISMATCH")
            # Authority has priority over configuration errors before a lease.
            if not self._owner_grant_is_current(origin, time.time()):
                reason = "DOCUMENT_APPROVAL_EXPIRED_BEFORE_CLAIM"
            return store._terminal(current, "BLOCK", reason)

    def cycle(self, store, approval=None, *, _schedule=None):
        if _schedule is not None and (type(_schedule) is not AuthorizedDocumentSchedule or approval is not None):
            raise Refusal("DOCUMENT_ROUTE_CONFLICT")
        self.assert_store(store)
        admission = ({"status": "NO_NEW_REQUEST"} if approval is None else self.admit(store, approval))
        size_block = (None if admission["status"] == "PENDING" else self._pending_size_check(store, _schedule))
        if size_block is not None:
            return dict(admission=admission, execution=size_block)
        lease = store.claim(LEASE_OWNER, available=("local",),
                            allowed_projects=(self.project,), _authorized_documents=self,
                            _authorized_schedule=_schedule)
        if type(lease) is DocumentClaimBlock:
            return dict(admission=admission, execution=lease.execution)
        if lease is None:
            return dict(admission=admission, execution={"status":
                "STOP" if store.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]
                else "IDLE_NO_ADMISSIBLE_WORK"})
        try:
            execution = self._complete(store, lease)
        except Refusal as exc:
            if str(exc) != "STALE_OR_STOPPED_LEASE":
                raise
            with store.tx():
                row = store.db.execute("SELECT * FROM tasks WHERE id=?", (lease["id"],)).fetchone()
                if (row["status"] == "LEASED" and row["generation"] == lease["generation"]
                        and row["owner"] == lease["owner"] and row["lease_until"] <= time.time()):
                    return dict(admission=admission, execution=store._quarantine_authorized_document(row))
                if (row["status"] != "BLOCK" or row["generation"] != lease["generation"] + 1
                        or row["reason"] not in _AMBIGUOUS_BLOCKS):
                    raise
                execution = {"status": "BLOCK", "task_id": lease["id"], "reason": row["reason"]}
        return dict(admission=admission, execution=execution)

    def _complete(self, store, lease):
        origin = store.provenance(lease["id"])
        req = validate_row(lease, origin)
        bound = _binding(lease)
        scope = store.scope_for_lease(lease, expected_project=self.project)

        def running(candidate):
            return (candidate == bound and _check_times(origin["envelope"]["claims"], time.time())
                    and scope.is_running())

        rec = None
        reason = "DOCUMENT_REVIEW_OR_SOURCE_REFUSED"
        try:
            # Recheck the approved bytes/signature after reopen. Unavailable,
            # changed or newly expired approval does not grant renewed work.
            self.check_wire(canonical(origin["envelope"]).encode("utf-8"), "admit")
            if not running(bound):
                raise Refusal("STALE_OR_STOPPED_LEASE")
            adapter = self._reader_factory(_copy(req), running)
            obs = adapter.read(_copy(req), _copy(bound))
            if (type(obs) is not dict or type(obs.get("lease")) is not dict
                    or canonical(obs["lease"]) != canonical(bound)
                    or not _hex(obs.get("observation_sha256"), 64)
                    or obs["observation_sha256"] != _digest(
                        {k: v for k, v in obs.items() if k != "observation_sha256"})):
                raise Refusal("DOCUMENT_OBSERVATION_LEASE_MISMATCH")
            if not running(bound):
                raise Refusal("STALE_OR_STOPPED_LEASE")
            observation_sha256 = obs["observation_sha256"]
            verified = _summary(adapter.verify(_copy(req), _copy(bound), _copy(obs)), req)
            rec = dict(schema=RECEIPT, result=verified, lease=bound,
                       observation_sha256=observation_sha256)
            rec["receipt_sha256"] = _digest(rec)
        except (Refusal, ValueError, TypeError, KeyError, OSError) as exc:
            if isinstance(exc, Refusal) and str(exc) == "DOCUMENT_APPROVAL_EXPIRED_OR_INVALID":
                reason = "DOCUMENT_APPROVAL_EXPIRED_BEFORE_FINISH"
        # Readers work outside the write transaction. STOP and lease identity
        # are checked again under its writer lock before a result becomes durable.
        with store.tx():
            self.assert_store(store)
            row = store._active(lease, time.time())
            if _binding(row) != bound or store.provenance(row["id"]) != origin:
                raise Refusal("DOCUMENT_ATTEMPT_IDENTITY_MISMATCH")
            if not _check_times(origin["envelope"]["claims"], time.time()):
                return store._terminal(row, "BLOCK", "DOCUMENT_APPROVAL_EXPIRED_BEFORE_FINISH")
            if rec is None:
                return store._terminal(row, "BLOCK", reason)
            validate_receipt(rec, row, req)
            return store._terminal(row, "DONE_VERIFIED", "AUTHORIZED_DOCUMENT_LITERAL_REVIEW", rec)

    def read_result(self, store, raw):
        # Private channel authenticates recipient separately. Exposes only
        # the expurgated result, never path, term, signature or lease internals.
        self.assert_store(store)
        self.check_wire(raw, "read")
        store.db.execute("BEGIN")
        try:
            row = store.db.execute("SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop "
                "FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c "
                "WHERE t.id=? AND c.id=1", (self.task_id,)).fetchone()
            if row is None or row["status"] != "DONE_VERIFIED" or row["project_stop"] or row["global_stop"]:
                raise Refusal("DOCUMENT_RESULT_NOT_AVAILABLE")
            origin = store.provenance(self.task_id)
            req = validate_row(row, origin)
            original = _approval_wire(canonical(origin["envelope"]).encode("utf-8"), "admit",
                                      self._owner_verify, int(time.time()), historical=True)
            # Ignore elapsed production authority, not its signed scope. A
            # service restart may change configuration without changing the
            # workload id, DB inode, recipient key or the recorded result.
            self._check_claim_scope(original["claims"], "admit")
            receipt = store.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (self.task_id,)).fetchone()
            rec = json.loads(receipt["evidence"])
            validate_receipt(rec, row, req)
            self.assert_store(store)
            self.check_wire(raw, "read")
            store.db.execute("COMMIT")
            return {"status": "VERIFIED_DOCUMENT_RESULT_AVAILABLE", "task_id": self.task_id,
                    "receipt_sha256": rec["receipt_sha256"], "result": rec["result"]}
        except BaseException:
            store.db.execute("ROLLBACK")
            raise


class _DocumentScheduleChanged(Refusal):
    """The selected request changed before a writer could claim or refuse it."""


class AuthorizedDocumentSchedule:
    """One wake through a bounded set of configured, individually signed requests.

    This is trusted DEV worker configuration, never a request from a client.
    It has no admission/recipient API and doesn't supply a grant. Selection and
    expiry use the same Store; native claim still checks the exact controller.
    """
    def __init__(self, controllers):
        if (type(controllers) is not tuple or not 1 <= len(controllers) <= 10
                or any(type(ctrl) is not AuthorizedDocuments for ctrl in controllers)
                or len({ctrl.task_id for ctrl in controllers}) != len(controllers)):
            raise Refusal("DOCUMENT_SCHEDULE_CONFIG_INVALID")
        self._controllers = {ctrl.task_id: ctrl for ctrl in controllers}

    def _lane(self):
        ids = tuple(self._controllers)
        return ("t.op=? AND t.capability='local' AND t.id IN ("+",".join("?" for _ in ids)+")",
                (OP, *ids))

    def _bound_runtime(self, store, row):
        ctrl = self._controllers[row["id"]]
        origin = store.provenance(row["id"])
        validate_row(row, origin)
        if (row["project"] == ctrl.project and row["source_sha"] == ctrl.request_sha256
                and ctrl._is_original_audience(origin)):
            return ctrl
        return None

    def _head_locked(self, store):
        if not store.db.in_transaction or not store._scope_tx_active:
            raise Refusal("DOCUMENT_SCHEDULE_REQUIRES_WRITER")
        where, args = self._lane()
        for row in store._fair_pending(where, args):
            ctrl = self._bound_runtime(store, row)
            if ctrl is not None:
                return ctrl
        return None

    def _assert_selected_locked(self, store, runtime):
        if self._head_locked(store) is not runtime:
            raise _DocumentScheduleChanged("DOCUMENT_SCHEDULE_SELECTION_CHANGED")

    def _reap_locked(self, store):
        if not store.db.in_transaction or not store._scope_tx_active:
            raise Refusal("DOCUMENT_SCHEDULE_REQUIRES_WRITER")
        where, args = self._lane()
        expired = store.db.execute("SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id "
            "WHERE t.status='LEASED' AND p.stopped=0 AND t.lease_until<=? AND "+where,
            (time.time(), *args)).fetchall()
        for row in expired:
            ctrl = self._bound_runtime(store, row)
            if ctrl is not None:
                ctrl.assert_store(store)
                store._quarantine_authorized_document(row)

    def cycle(self, store):
        admission = {"status": "NO_NEW_REQUEST"}
        # Reject foreign DB configurations before any maintenance/claim,
        # including a foreign controller that wouldn't win this wake.
        for ctrl in self._controllers.values():
            ctrl.assert_store(store)
        # Another process may commit during the selected request's metadata
        # preflight. Compare under the claim transaction and bound retries.
        for _ in range(max(2, len(self._controllers))):
            with store.tx():
                if store.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                    return dict(admission=admission, execution={"status":"STOP"})
                self._reap_locked(store)
                selected = self._head_locked(store)
            if selected is None:
                return dict(admission=admission, execution={"status":"IDLE_NO_ADMISSIBLE_WORK"})
            try:
                return selected.cycle(store, _schedule=self)
            except _DocumentScheduleChanged:
                continue
        return dict(admission=admission, execution={"status":"IDLE_NO_ADMISSIBLE_WORK",
                                                     "reason":"DOCUMENT_SCHEDULE_CONTENDED"})
