"""M04/F04 file acceptance: a receipt digest that mismatches the committed file fails closed after restart.

A producer commits a file, then a separate step writes the acceptance receipt
that carries the digest of the committed bytes.  A crash can land between those
two writes, and the surviving receipt can also be truncated, tampered with or
written for a file that never made it to disk.  :class:`FileAcceptDigestRestartGate`
reconciles that state after a restart and applies one rule: *the digest in the
receipt must match the digest of the committed file bytes, otherwise nothing is
accepted and nothing is overwritten*.

Guarantees provided by this component:

* a receipt whose digest does not match the committed file is rejected and
  leaves no accepted marker behind;
* a matching receipt digest is read back exactly once - the acceptance marker
  short-circuits every later reconciliation, so repeated restarts are
  idempotent and never re-consume the receipt;
* a tampered, truncated, mis-shaped or foreign receipt fails closed: no
  accepted state, no silent overwrite of the committed file, the receipt or a
  pre-existing marker;
* a committed file without a receipt is never treated as accepted; it surfaces
  as a recoverable ``MISSING_RECEIPT`` error and can still be accepted once a
  well-formed matching receipt is written.

Only the caller-supplied store is read or written; the directory store confines
itself to the caller-provided root.  There is no network access, no wall clock,
no secret, no production mutation and no product-qualification claim.  This is
an isolated DEV component for PRODUCT:F04.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

__all__ = [
    "FILE_SCHEMA",
    "RECEIPT_SCHEMA",
    "MARKER_SCHEMA",
    "REPORT_SCHEMA",
    "STATUS_ACCEPTED",
    "STATUS_REJECTED",
    "STATUS_PENDING",
    "STATUS_UNKNOWN",
    "ERR_MISSING_RECEIPT",
    "ERR_COMMITTED_FILE_MISSING",
    "ERR_RECEIPT_MALFORMED",
    "ERR_RECEIPT_DIGEST_MALFORMED",
    "ERR_DIGEST_MISMATCH",
    "ERR_RECEIPT_ID_MISMATCH",
    "ERR_MARKER_MALFORMED",
    "FileAcceptDigestError",
    "StoreWriteConflict",
    "ReceiptConflictError",
    "CommitConflictError",
    "UnknownFileError",
    "MemoryStore",
    "DirectoryStore",
    "FileOutcome",
    "ReconciliationReport",
    "FileAcceptDigestRestartGate",
    "reconcile_after_restart",
]

FILE_SCHEMA = "jarvis.m04.file-accept-digest.file.v1"
RECEIPT_SCHEMA = "jarvis.m04.file-accept-digest.receipt.v1"
MARKER_SCHEMA = "jarvis.m04.file-accept-digest.accepted.v1"
REPORT_SCHEMA = "jarvis.m04.file-accept-digest.report.v1"

STATUS_ACCEPTED = "ACCEPTED"
STATUS_REJECTED = "REJECTED"
STATUS_PENDING = "PENDING"
STATUS_UNKNOWN = "UNKNOWN"

ERR_MISSING_RECEIPT = "MISSING_RECEIPT"
ERR_COMMITTED_FILE_MISSING = "COMMITTED_FILE_MISSING"
ERR_RECEIPT_MALFORMED = "RECEIPT_MALFORMED"
ERR_RECEIPT_DIGEST_MALFORMED = "RECEIPT_DIGEST_MALFORMED"
ERR_DIGEST_MISMATCH = "DIGEST_MISMATCH"
ERR_RECEIPT_ID_MISMATCH = "RECEIPT_ID_MISMATCH"
ERR_MARKER_MALFORMED = "MARKER_MALFORMED"

MAX_FILE_BYTES = 1_048_576
MAX_RECEIPT_BYTES = 65_536
MAX_MARKER_BYTES = 65_536

_FILE_FIELDS = frozenset({"file_id", "file_sha256", "size"})
_RECEIPT_FIELDS = frozenset({"schema", "receipt_id", "file_id", "file_sha256"})
_MARKER_FIELDS = frozenset({"schema", "file_id", "file_sha256", "receipt_id", "acceptance_count"})

_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_KEY = re.compile(r"[a-z0-9][a-z0-9._/-]*\Z")

# code -> (status, fail_closed, recoverable).  A missing receipt is an
# incomplete transfer (still not accepted, but a later receipt can complete
# it); every digest or record fault closes the door on that file id.
_ERROR_CATALOGUE = {
    ERR_MISSING_RECEIPT: (STATUS_PENDING, False, True),
    ERR_COMMITTED_FILE_MISSING: (STATUS_REJECTED, True, False),
    ERR_RECEIPT_MALFORMED: (STATUS_REJECTED, True, False),
    ERR_RECEIPT_DIGEST_MALFORMED: (STATUS_REJECTED, True, False),
    ERR_DIGEST_MISMATCH: (STATUS_REJECTED, True, False),
    ERR_RECEIPT_ID_MISMATCH: (STATUS_REJECTED, True, False),
    ERR_MARKER_MALFORMED: (STATUS_REJECTED, True, False),
}


class FileAcceptDigestError(Exception):
    """Base class for caller-visible errors of this component."""


class StoreWriteConflict(FileAcceptDigestError):
    """A store write would overwrite existing data (never done silently)."""


class ReceiptConflictError(FileAcceptDigestError):
    """A receipt already exists for this file id; it is never overwritten."""


class CommitConflictError(FileAcceptDigestError):
    """A different file is already committed under this file id."""


class UnknownFileError(FileAcceptDigestError):
    """A receipt was requested for a file id that is not committed."""


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _json_bytes(value) -> bytes:
    return (_canonical(value) + "\n").encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_key(key: str) -> str:
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise ValueError(f"unsafe store key: {key!r}")
    for segment in key.split("/"):
        if segment in ("", ".", ".."):
            raise ValueError(f"unsafe store key: {key!r}")
    return key


def _check_file_id(file_id: str) -> str:
    if not isinstance(file_id, str) or not _ID.fullmatch(file_id):
        raise ValueError(f"invalid file_id: {file_id!r}")
    return file_id


def _check_digest(digest: str) -> str:
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        raise ValueError(f"invalid sha256 digest: {digest!r}")
    return digest


def file_key(file_id: str) -> str:
    return "files/" + _check_file_id(file_id) + ".bin"


def receipt_key(file_id: str) -> str:
    return "receipts/" + _check_file_id(file_id) + ".json"


def marker_key(file_id: str) -> str:
    return "accepted/" + _check_file_id(file_id) + ".json"


def _strip_suffix(key: str, suffix: str) -> Optional[str]:
    name = key.rsplit("/", 1)[-1]
    if not name.endswith(suffix):
        return None
    return name[: -len(suffix)]


# --------------------------------------------------------------------------
# Stores.  ``read`` counts successful reads so "read back exactly once" stays
# observable across gate restarts; ``write`` refuses to overwrite unless the
# caller explicitly asks for it (tests use that to simulate corruption).
# --------------------------------------------------------------------------


class MemoryStore:
    """Dict-backed store used for restart simulation without touching disk."""

    def __init__(self) -> None:
        self._data: Dict[str, bytes] = {}
        self._reads: Dict[str, int] = {}
        self._attempts: Dict[str, int] = {}
        self._writes: Dict[str, int] = {}

    def read(self, key: str) -> Optional[bytes]:
        key = _check_key(key)
        self._attempts[key] = self._attempts.get(key, 0) + 1
        data = self._data.get(key)
        if data is not None:
            self._reads[key] = self._reads.get(key, 0) + 1
        return data

    def write(self, key: str, data: bytes, *, overwrite: bool = False) -> None:
        key = _check_key(key)
        if not isinstance(data, bytes):
            raise TypeError("store values must be bytes")
        if key in self._data and not overwrite:
            raise StoreWriteConflict(f"refusing to overwrite {key}")
        self._data[key] = bytes(data)
        self._writes[key] = self._writes.get(key, 0) + 1

    def exists(self, key: str) -> bool:
        return _check_key(key) in self._data

    def keys(self, prefix: str = "") -> List[str]:
        return sorted(k for k in self._data if k.startswith(prefix))

    def read_count(self, key: str) -> int:
        return self._reads.get(_check_key(key), 0)

    def read_attempts(self, key: str) -> int:
        return self._attempts.get(_check_key(key), 0)

    def write_count(self, key: str) -> int:
        return self._writes.get(_check_key(key), 0)


class DirectoryStore:
    """Store confined to a caller-provided scratch root (atomic writes only)."""

    def __init__(self, root) -> None:
        self.root = os.path.abspath(os.fspath(root))
        self._reads: Dict[str, int] = {}
        self._attempts: Dict[str, int] = {}
        self._writes: Dict[str, int] = {}

    def _path(self, key: str) -> str:
        key = _check_key(key)
        path = os.path.abspath(os.path.join(self.root, *key.split("/")))
        if not path.startswith(self.root + os.sep):
            raise ValueError(f"key escapes store root: {key!r}")
        return path

    def read(self, key: str) -> Optional[bytes]:
        path = self._path(key)
        self._attempts[key] = self._attempts.get(key, 0) + 1
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except FileNotFoundError:
            return None
        self._reads[key] = self._reads.get(key, 0) + 1
        return data

    def write(self, key: str, data: bytes, *, overwrite: bool = False) -> None:
        path = self._path(key)
        if not isinstance(data, bytes):
            raise TypeError("store values must be bytes")
        if os.path.exists(path) and not overwrite:
            raise StoreWriteConflict(f"refusing to overwrite {key}")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(bytes(data))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        self._writes[key] = self._writes.get(key, 0) + 1

    def exists(self, key: str) -> bool:
        return os.path.exists(self._path(key))

    def keys(self, prefix: str = "") -> List[str]:
        found = []
        for dirpath, _dirnames, filenames in os.walk(self.root):
            for name in filenames:
                if name.startswith(".tmp-"):
                    continue
                full = os.path.join(dirpath, name)
                key = os.path.relpath(full, self.root).replace(os.sep, "/")
                if key.startswith(prefix):
                    found.append(key)
        return sorted(found)

    def read_count(self, key: str) -> int:
        return self._reads.get(_check_key(key), 0)

    def read_attempts(self, key: str) -> int:
        return self._attempts.get(_check_key(key), 0)

    def write_count(self, key: str) -> int:
        return self._writes.get(_check_key(key), 0)


# --------------------------------------------------------------------------
# Reconciliation results.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class FileOutcome:
    """Outcome of reconciling one file id."""

    file_id: str
    status: str
    error_code: Optional[str] = None
    fail_closed: bool = False
    recoverable: bool = False
    file_sha256: Optional[str] = None
    receipt_digest: Optional[str] = None
    receipt_reads: int = 0
    acceptance_count: int = 0
    marker_written: bool = False

    @property
    def accepted(self) -> bool:
        return self.status == STATUS_ACCEPTED

    def to_dict(self) -> dict:
        return {
            "file_id": self.file_id,
            "status": self.status,
            "error_code": self.error_code,
            "fail_closed": self.fail_closed,
            "recoverable": self.recoverable,
            "file_sha256": self.file_sha256,
            "receipt_digest": self.receipt_digest,
            "receipt_reads": self.receipt_reads,
            "acceptance_count": self.acceptance_count,
            "marker_written": self.marker_written,
        }


def _error_outcome(file_id: str, code: str, *, file_sha256=None,
                   receipt_digest=None, receipt_reads=0) -> FileOutcome:
    status, fail_closed, recoverable = _ERROR_CATALOGUE[code]
    return FileOutcome(
        file_id=file_id,
        status=status,
        error_code=code,
        fail_closed=fail_closed,
        recoverable=recoverable,
        file_sha256=file_sha256,
        receipt_digest=receipt_digest,
        receipt_reads=receipt_reads,
        acceptance_count=0,
        marker_written=False,
    )


@dataclass(frozen=True)
class ReconciliationReport:
    """Deterministic, ordered result of one restart reconciliation pass."""

    entries: Sequence[FileOutcome] = field(default_factory=tuple)
    schema: str = REPORT_SCHEMA

    def outcome_for(self, file_id: str) -> Optional[FileOutcome]:
        for entry in self.entries:
            if entry.file_id == file_id:
                return entry
        return None

    def status_of(self, file_id: str) -> str:
        entry = self.outcome_for(file_id)
        return STATUS_UNKNOWN if entry is None else entry.status

    def is_accepted(self, file_id: str) -> bool:
        entry = self.outcome_for(file_id)
        return bool(entry is not None and entry.accepted)

    def accepted_ids(self) -> List[str]:
        return [e.file_id for e in self.entries if e.accepted]

    def errors(self) -> List[dict]:
        return [{"file_id": e.file_id, "error_code": e.error_code,
                 "status": e.status, "fail_closed": e.fail_closed,
                 "recoverable": e.recoverable}
                for e in self.entries if e.error_code]

    def to_dict(self) -> dict:
        return {
            "schema": self.schema,
            "entries": [e.to_dict() for e in self.entries],
            "accepted_ids": self.accepted_ids(),
            "error_count": len(self.errors()),
        }


# --------------------------------------------------------------------------
# The gate.
# --------------------------------------------------------------------------


class FileAcceptDigestRestartGate:
    """Restart reconciliation of committed files against their receipts."""

    def __init__(self, store, *, max_file_bytes: int = MAX_FILE_BYTES) -> None:
        self._store = store
        self._max_file_bytes = int(max_file_bytes)

    # -- commit / receipt producers ----------------------------------------

    def commit_file(self, file_id: str, content: bytes) -> dict:
        """Persist the committed file bytes (the first crash window opens here)."""
        _check_file_id(file_id)
        if not isinstance(content, bytes):
            raise TypeError("content must be bytes")
        if len(content) > self._max_file_bytes:
            raise ValueError(
                f"content of {len(content)} bytes exceeds max_file_bytes="
                f"{self._max_file_bytes}")
        key = file_key(file_id)
        digest = _sha256_hex(content)
        record = {"file_id": file_id, "file_sha256": digest, "size": len(content)}
        existing = self._store.read(key)
        if existing is not None:
            if _sha256_hex(existing) == digest:
                return record  # idempotent replay of the identical file
            raise CommitConflictError(
                f"different content already committed as {file_id}")
        self._store.write(key, content)
        return record

    def write_receipt(self, file_id: str, receipt_id: str,
                      file_sha256: str) -> dict:
        """Persist the acceptance receipt (the second crash window opens here).

        The claimed digest is validated for shape here, but reconciliation
        re-validates everything because the stored bytes can still be corrupted
        or truncated on disk before the restart.
        """
        _check_file_id(file_id)
        _check_file_id(receipt_id)
        _check_digest(file_sha256)
        if self._store.read(file_key(file_id)) is None:
            raise UnknownFileError(f"no committed file for {file_id}")
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "receipt_id": receipt_id,
            "file_id": file_id,
            "file_sha256": file_sha256,
        }
        key = receipt_key(file_id)
        if self._store.exists(key):
            raise ReceiptConflictError(f"receipt already written for {file_id}")
        self._store.write(key, _json_bytes(receipt))
        return receipt

    # -- restart reconciliation --------------------------------------------

    def reconcile(self) -> ReconciliationReport:
        """Reconcile every known file id after a restart; never raises on data faults."""
        ids = set()
        for key in self._store.keys("files/"):
            file_id = _strip_suffix(key, ".bin")
            if file_id:
                ids.add(file_id)
        for key in self._store.keys("receipts/"):
            file_id = _strip_suffix(key, ".json")
            if file_id:
                ids.add(file_id)
        for key in self._store.keys("accepted/"):
            file_id = _strip_suffix(key, ".json")
            if file_id:
                ids.add(file_id)
        entries = [self._reconcile_one(file_id, record=True) for file_id in sorted(ids)]
        return ReconciliationReport(entries=tuple(entries))

    def _reconcile_one(self, file_id: str, *, record: bool) -> FileOutcome:
        rkey = receipt_key(file_id)
        receipt_reads = self._store.read_count(rkey)

        # An existing acceptance marker short-circuits: the receipt digest was
        # already read back once and must never be consumed again.
        raw_marker = self._store.read(marker_key(file_id))
        if raw_marker is not None:
            marker, bad = _parse_marker(raw_marker, file_id)
            if bad:
                return _error_outcome(file_id, bad, receipt_reads=receipt_reads)
            return FileOutcome(
                file_id=file_id,
                status=STATUS_ACCEPTED,
                error_code=None,
                fail_closed=False,
                recoverable=False,
                file_sha256=marker["file_sha256"],
                receipt_digest=marker["file_sha256"],
                receipt_reads=receipt_reads,
                acceptance_count=marker["acceptance_count"],
                marker_written=False,
            )

        content = self._store.read(file_key(file_id))
        if content is None:
            # Receipt without a committed file, or a file lost in the crash.
            raw_receipt = self._store.read(rkey)
            digest = None
            if raw_receipt is not None:
                receipt, _bad = _parse_receipt(raw_receipt, file_id)
                if receipt is not None:
                    digest = receipt["file_sha256"]
            return _error_outcome(
                file_id, ERR_COMMITTED_FILE_MISSING,
                receipt_digest=digest,
                receipt_reads=self._store.read_count(rkey))

        file_sha256 = _sha256_hex(content)
        raw_receipt = self._store.read(rkey)
        if raw_receipt is None:
            return _error_outcome(
                file_id, ERR_MISSING_RECEIPT,
                file_sha256=file_sha256,
                receipt_reads=self._store.read_count(rkey))

        receipt, bad = _parse_receipt(raw_receipt, file_id)
        receipt_reads = self._store.read_count(rkey)
        if bad:
            return _error_outcome(
                file_id, bad, file_sha256=file_sha256,
                receipt_digest=_peek_digest(raw_receipt),
                receipt_reads=receipt_reads)

        claimed = receipt["file_sha256"]
        if claimed != file_sha256:
            return _error_outcome(
                file_id, ERR_DIGEST_MISMATCH, file_sha256=file_sha256,
                receipt_digest=claimed, receipt_reads=receipt_reads)

        marker = {
            "schema": MARKER_SCHEMA,
            "file_id": file_id,
            "file_sha256": file_sha256,
            "receipt_id": receipt["receipt_id"],
            "acceptance_count": 1,
        }
        wrote = False
        if record:
            self._store.write(marker_key(file_id), _json_bytes(marker))
            wrote = True
        return FileOutcome(
            file_id=file_id,
            status=STATUS_ACCEPTED,
            error_code=None,
            fail_closed=False,
            recoverable=False,
            file_sha256=file_sha256,
            receipt_digest=claimed,
            receipt_reads=self._store.read_count(rkey),
            acceptance_count=1,
            marker_written=wrote,
        )

    # -- read-only accessors -----------------------------------------------

    def acceptance_state(self, file_id: str) -> str:
        """Reconciliation outcome for one file id, without writing anything."""
        _check_file_id(file_id)
        known = any(self._store.exists(key) for key in (
            file_key(file_id), receipt_key(file_id), marker_key(file_id)))
        if not known:
            return STATUS_UNKNOWN
        return self._reconcile_one(file_id, record=False).status

    def is_accepted(self, file_id: str) -> bool:
        """Durable accepted state: a valid acceptance marker exists.

        Acceptance is only ever established by :meth:`reconcile`, so a matching
        receipt that has not been reconciled yet is not accepted.
        """
        raw = self._store.read(marker_key(file_id))
        if raw is None:
            return False
        marker, bad = _parse_marker(raw, file_id)
        return bad is None and marker["acceptance_count"] == 1

    def accepted_marker(self, file_id: str) -> Optional[dict]:
        raw = self._store.read(marker_key(file_id))
        if raw is None:
            return None
        marker, bad = _parse_marker(raw, file_id)
        return None if bad else marker

    def receipt_read_count(self, file_id: str) -> int:
        return self._store.read_count(receipt_key(file_id))

    def committed_digest(self, file_id: str) -> Optional[str]:
        content = self._store.read(file_key(file_id))
        return None if content is None else _sha256_hex(content)


def reconcile_after_restart(store) -> ReconciliationReport:
    """Fresh gate over an existing store = restart, then reconcile."""
    return FileAcceptDigestRestartGate(store).reconcile()


# --------------------------------------------------------------------------
# Strict record parsing (fail closed on every deviation).
# --------------------------------------------------------------------------


def _peek_digest(raw: bytes) -> Optional[str]:
    """Best-effort view of a claimed digest for reporting; never trusted."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if isinstance(doc, dict):
        value = doc.get("file_sha256")
        if isinstance(value, str):
            return value
    return None


def _parse_receipt(raw: bytes, file_id: str) -> Tuple[Optional[dict], Optional[str]]:
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, ERR_RECEIPT_MALFORMED
    if not isinstance(doc, dict) or set(doc) != _RECEIPT_FIELDS:
        return None, ERR_RECEIPT_MALFORMED
    if doc["schema"] != RECEIPT_SCHEMA:
        return None, ERR_RECEIPT_MALFORMED
    if not isinstance(doc["receipt_id"], str) or not _ID.fullmatch(doc["receipt_id"]):
        return None, ERR_RECEIPT_MALFORMED
    if not isinstance(doc["file_id"], str) or not _ID.fullmatch(doc["file_id"]):
        return None, ERR_RECEIPT_MALFORMED
    if doc["file_id"] != file_id:
        return None, ERR_RECEIPT_ID_MISMATCH
    digest = doc["file_sha256"]
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        return None, ERR_RECEIPT_DIGEST_MALFORMED
    return doc, None


def _parse_marker(raw: bytes, file_id: str) -> Tuple[Optional[dict], Optional[str]]:
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, ERR_MARKER_MALFORMED
    if not isinstance(doc, dict) or set(doc) != _MARKER_FIELDS:
        return None, ERR_MARKER_MALFORMED
    if doc["schema"] != MARKER_SCHEMA:
        return None, ERR_MARKER_MALFORMED
    if doc["file_id"] != file_id:
        return None, ERR_MARKER_MALFORMED
    if not isinstance(doc["receipt_id"], str) or not _ID.fullmatch(doc["receipt_id"]):
        return None, ERR_MARKER_MALFORMED
    digest = doc["file_sha256"]
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        return None, ERR_MARKER_MALFORMED
    if doc["acceptance_count"] != 1 or isinstance(doc["acceptance_count"], bool):
        return None, ERR_MARKER_MALFORMED
    return doc, None
