"""M01 rollback receipt retention gate consumed by M06 digest readback (DEV).

M01 rollback evidence chain, retained locally and consumed read-only by an
M06-style readback:

* :func:`RollbackReceiptGate.emit_rollback` emits one **retained rollback
  receipt** per ``(release_id, stage, step)`` carrying an exact
  ``receipt_sha256`` (SHA-256 over the canonical JSON of the receipt content)
  and persists it in a caller-designated ledger file. Replay of the *same*
  rollback is idempotent (same receipt, no new record); a **duplicate append**
  with a different payload is refused and retained as negative evidence
  (digest-only fingerprint of the refused payload, never its content).
* The ledger survives process restart: it is reloaded and fully re-validated
  (schema, fields, key binding and digest recomputation) at construction, and
  every mutation is an atomic ``mkstemp`` + ``fsync`` + ``os.replace`` write.
* :func:`readback_receipt` is the M06 consumption surface. It loads the
  retained ledger read-only and restitutes the exact digest and retained
  count. A missing, truncated or malformed expected digest, a digest
  mismatch, a count mismatch or an unreadable ledger yields an honest
  negative report at the schema boundary -- and **never deletes or mutates**
  the M01 rollback evidence: the readback performs no write of any kind.

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, deterministic, local. The only filesystem write is the
  caller-designated ledger path given to :class:`RetainedReceiptStore`.
  No network, no production mutations, no secrets, no live system.
* Negative evidence is retained, never waived: refusals are recorded (once,
  idempotently) beside the receipts they tried to displace.
* Honest scope: a positive readback means "the retained receipt matches this
  exact digest and count in this local DEV ledger". It is not product
  qualification and claims no rollback was executed on any live system.

References: PRODUCT:F01 (rollback/recovery evidence), PRODUCT:F02 (receipt
digest discipline). Family patterns reused from the qualified C1078
``v27_m01_m06_rollback_evidence_retention_gate`` (atomic retained store) and
the M06 ``owner_1227d_review_receipt_digest_readback`` (honest readback
report). DEV candidate only: not product-qualified.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

SCHEMA = "v27.m01.m06.rollback_receipt_retention_gate.v1"
RECEIPT_SCHEMA = "v27.m01.m06.rollback_receipt.v1"
NEGATIVE_SCHEMA = "v27.m01.m06.rollback_negative_evidence.v1"
READBACK_SCHEMA = "v27.m01.m06.rollback_receipt_readback.v1"

READBACK_SCOPE = "DEV_LOCAL_READBACK_NOT_PRODUCT_QUALIFICATION"

STAGES = ("M01", "M02", "M03", "M04", "M05", "M06")

SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

# Gate refusal reasons.
REASON_INVALID_RELEASE_ID = "INVALID_RELEASE_ID"
REASON_INVALID_STAGE = "INVALID_STAGE"
REASON_INVALID_STEP = "INVALID_STEP"
REASON_INVALID_PAYLOAD = "INVALID_PAYLOAD"
REASON_INVALID_STORE = "INVALID_STORE"
REASON_INVALID_SOURCE = "INVALID_SOURCE"
REASON_INVALID_RECORD = "INVALID_RECORD"
REASON_INVALID_DIGEST = "INVALID_DIGEST"
REASON_DUPLICATE_APPEND = "DUPLICATE_APPEND"
REASON_CORRUPT_SNAPSHOT = "CORRUPT_SNAPSHOT"
REASON_NOT_FOUND = "NOT_FOUND"
REASON_IO_WRITE_FAILED = "IO_WRITE_FAILED"

NEGATIVE_REASONS = (REASON_DUPLICATE_APPEND,)

# Readback (M06 schema boundary) reasons.
READBACK_CORRUPT_LEDGER = "CORRUPT_LEDGER"
READBACK_MISSING_RECEIPT = "MISSING_RECEIPT"
READBACK_INTEGRITY_MISMATCH = "INTEGRITY_MISMATCH"
READBACK_MISSING_DIGEST = "MISSING_DIGEST"
READBACK_TRUNCATED_DIGEST = "TRUNCATED_DIGEST"
READBACK_MALFORMED_DIGEST = "MALFORMED_DIGEST"
READBACK_DIGEST_MISMATCH = "DIGEST_MISMATCH"
READBACK_MISSING_COUNT = "MISSING_COUNT"
READBACK_MALFORMED_COUNT = "MALFORMED_COUNT"
READBACK_COUNT_MISMATCH = "COUNT_MISMATCH"

_HEX64 = re.compile(r"[0-9a-f]{64}")
_HEX = re.compile(r"[0-9a-f]+")


class RollbackReceiptError(RuntimeError):
    """Typed refusal with a stable ``reason`` for a rejected rollback receipt."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt_content(release_id: str, stage: str, step: str, payload: dict) -> dict:
    """The exact canonical projection covered by the receipt digest."""
    return {"release_id": release_id, "stage": stage, "step": step, "payload": payload}


def receipt_digest(release_id: str, stage: str, step: str, payload: dict) -> str:
    """Exact digest of a rollback receipt (canonical JSON, SHA-256)."""
    return _sha256(_canonical(receipt_content(release_id, stage, step, payload)).encode("utf-8"))


def payload_digest(payload: dict) -> str:
    """Digest of a rollback payload alone (used for negative-evidence fingerprints)."""
    return _sha256(_canonical(payload).encode("utf-8"))


def ledger_key(release_id: str, stage: str, step: str) -> str:
    """Stable ledger key for one rollback receipt slot."""
    return _canonical({"release_id": release_id, "stage": stage, "step": step})


def _require_text(value, reason: str, label: str) -> str:
    if not isinstance(value, str) or value == "":
        raise RollbackReceiptError(reason, f"{label} must be a non-empty string, got {value!r}")
    return value


def _require_stage(stage) -> str:
    if stage not in STAGES:
        raise RollbackReceiptError(REASON_INVALID_STAGE, f"stage must be one of {STAGES}, got {stage!r}")
    return stage


def _require_payload(payload) -> dict:
    if not isinstance(payload, dict):
        raise RollbackReceiptError(
            REASON_INVALID_PAYLOAD, f"rollback payload must be a dict, got {type(payload).__name__}")
    try:
        _canonical(payload)
    except (TypeError, ValueError) as exc:
        raise RollbackReceiptError(
            REASON_INVALID_PAYLOAD, f"rollback payload is not canonical-JSON-serializable: {exc}") from exc
    return payload


def _validate_receipt_shape(record) -> None:
    """Structural validation of a receipt record.

    Used on ledger reload and before persistence; every failure is a
    ``CORRUPT_SNAPSHOT`` refusal -- malformed retained evidence is never
    silently repaired, coerced or dropped.
    """
    if not isinstance(record, dict):
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, "receipt record is not a dict")
    if record.get("schema") != RECEIPT_SCHEMA:
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"unexpected receipt schema: {record.get('schema')!r}")
    if not isinstance(record.get("release_id"), str) or record["release_id"] == "":
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid release_id in record: {record.get('release_id')!r}")
    if record.get("stage") not in STAGES:
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid stage in record: {record.get('stage')!r}")
    if not isinstance(record.get("step"), str) or record["step"] == "":
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid step in record: {record.get('step')!r}")
    payload = record.get("payload")
    if not isinstance(payload, dict):
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid payload in record: {type(payload).__name__}")
    try:
        _canonical(payload)
    except (TypeError, ValueError) as exc:
        raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"unserializable payload in record: {exc}") from exc
    if not isinstance(record.get("receipt_sha256"), str) or not _HEX64.fullmatch(record["receipt_sha256"]):
        raise RollbackReceiptError(
            REASON_CORRUPT_SNAPSHOT, f"invalid receipt_sha256 in record: {record.get('receipt_sha256')!r}")


class RetainedReceiptStore:
    """File-backed ledger of retained rollback receipts and negative evidence.

    The ledger survives process restart via disk persistence at the exact
    caller-designated ``path``. Every reload re-validates the whole snapshot
    (schema, fields, key binding, digest recomputation); any drift is a
    :class:`RollbackReceiptError` with reason ``CORRUPT_SNAPSHOT`` -- corrupt
    evidence is refused, never silently repaired or dropped.
    """

    def __init__(self, path):
        self._path = os.fspath(path)
        self._records: dict = {}
        self._negative: list = []
        self._load()

    @property
    def path(self) -> str:
        return self._path

    @property
    def count(self) -> int:
        """Total number of retained rollback receipts."""
        return len(self._records)

    def release_count(self, release_id: str) -> int:
        """Number of retained rollback receipts for one release."""
        return sum(1 for rec in self._records.values() if rec.get("release_id") == release_id)

    def receipts(self) -> dict:
        """Read-only snapshot copy of all retained receipts."""
        return copy.deepcopy(self._records)

    @property
    def negative_count(self) -> int:
        """Number of retained negative-evidence records."""
        return len(self._negative)

    def negative(self) -> tuple:
        """Read-only snapshot copy of retained negative evidence."""
        return tuple(copy.deepcopy(rec) for rec in self._negative)

    def has(self, key: str) -> bool:
        return key in self._records

    def get(self, key: str):
        record = self._records.get(key)
        return None if record is None else copy.deepcopy(record)

    def put(self, key: str, record: dict) -> None:
        """Validate and persist one receipt record at ``key`` (atomic flush)."""
        try:
            _validate_receipt_shape(record)
        except RollbackReceiptError as exc:
            raise RollbackReceiptError(REASON_INVALID_RECORD, f"receipt record rejected: {exc}") from exc
        expected_key = ledger_key(record["release_id"], record["stage"], record["step"])
        if key != expected_key:
            raise RollbackReceiptError(REASON_INVALID_RECORD, f"ledger key does not bind the receipt fields: {key!r}")
        expected_digest = receipt_digest(record["release_id"], record["stage"], record["step"], record["payload"])
        if record["receipt_sha256"] != expected_digest:
            raise RollbackReceiptError(REASON_INVALID_RECORD, "receipt_sha256 does not bind the receipt content")
        self._records[key] = copy.deepcopy(record)
        self._flush()

    def append_negative(self, release_id: str, stage: str, step: str, reason: str,
                        conflict_payload_sha256: str, retained_receipt_sha256: str) -> bool:
        """Retain one negative-evidence record; idempotent per exact refusal.

        Returns True when the record is newly retained, False when the same
        refusal (same slot, reason and refused-payload fingerprint) is already
        retained. The refused payload itself is never stored -- only its
        digest fingerprint.
        """
        if reason not in NEGATIVE_REASONS:
            raise RollbackReceiptError(REASON_INVALID_RECORD, f"negative reason not retainable: {reason!r}")
        for value, label in ((conflict_payload_sha256, "conflict_payload_sha256"),
                             (retained_receipt_sha256, "retained_receipt_sha256")):
            if not isinstance(value, str) or not _HEX64.fullmatch(value):
                raise RollbackReceiptError(REASON_INVALID_RECORD, f"invalid {label}: {value!r}")
        record = {
            "schema": NEGATIVE_SCHEMA,
            "release_id": release_id,
            "stage": stage,
            "step": step,
            "reason": reason,
            "conflict_payload_sha256": conflict_payload_sha256,
            "retained_receipt_sha256": retained_receipt_sha256,
        }
        fingerprint = _canonical({k: record[k] for k in
                                  ("release_id", "stage", "step", "reason", "conflict_payload_sha256")})
        for existing in self._negative:
            seen = _canonical({k: existing.get(k) for k in
                               ("release_id", "stage", "step", "reason", "conflict_payload_sha256")})
            if seen == fingerprint:
                return False
        self._negative.append(record)
        self._flush()
        return True

    def _validate_loaded_negative(self, entry) -> None:
        if not isinstance(entry, dict):
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, "negative-evidence record is not a dict")
        if entry.get("schema") != NEGATIVE_SCHEMA:
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"unexpected negative schema: {entry.get('schema')!r}")
        if not isinstance(entry.get("release_id"), str) or entry["release_id"] == "":
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid negative release_id: {entry.get('release_id')!r}")
        if entry.get("stage") not in STAGES:
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid negative stage: {entry.get('stage')!r}")
        if not isinstance(entry.get("step"), str) or entry["step"] == "":
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid negative step: {entry.get('step')!r}")
        if entry.get("reason") not in NEGATIVE_REASONS:
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid negative reason: {entry.get('reason')!r}")
        for field in ("conflict_payload_sha256", "retained_receipt_sha256"):
            value = entry.get(field)
            if not isinstance(value, str) or not _HEX64.fullmatch(value):
                raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"invalid {field} in negative record: {value!r}")

    def _load(self) -> None:
        if not os.path.isfile(self._path):
            return
        try:
            raw = Path(self._path).read_text(encoding="utf-8")
            parsed = json.loads(raw)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as exc:
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"retained ledger unreadable: {exc}") from exc
        if not isinstance(parsed, dict):
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, "retained ledger is not a JSON object")
        if parsed.get("schema") != SCHEMA:
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"unexpected ledger schema: {parsed.get('schema')!r}")
        receipts = parsed.get("receipts", {})
        negative = parsed.get("negative", [])
        if not isinstance(receipts, dict) or not isinstance(negative, list):
            raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, "retained ledger sections have invalid types")
        for key, record in receipts.items():
            _validate_receipt_shape(record)
            expected_key = ledger_key(record["release_id"], record["stage"], record["step"])
            if key != expected_key:
                raise RollbackReceiptError(REASON_CORRUPT_SNAPSHOT, f"ledger key does not bind its receipt: {key!r}")
            expected_digest = receipt_digest(record["release_id"], record["stage"], record["step"], record["payload"])
            if record["receipt_sha256"] != expected_digest:
                raise RollbackReceiptError(
                    REASON_CORRUPT_SNAPSHOT, f"retained receipt digest drift for key {key}")
        for entry in negative:
            self._validate_loaded_negative(entry)
        self._records = receipts
        self._negative = negative

    def _flush(self) -> None:
        payload = _canonical({"schema": SCHEMA, "receipts": self._records, "negative": self._negative})
        dir_name = os.path.dirname(self._path) or "."
        fd = None
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(dir=dir_name, prefix=".rb_receipt_", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                fd = None
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self._path)
            tmp_path = None
        except OSError as exc:
            raise RollbackReceiptError(
                REASON_IO_WRITE_FAILED, f"cannot persist retained ledger to {self._path}: {exc}") from exc
        finally:
            if fd is not None:
                os.close(fd)
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass


def _coerce_store(source):
    if isinstance(source, RetainedReceiptStore):
        return source
    if isinstance(source, (str, os.PathLike)):
        return RetainedReceiptStore(os.fspath(source))
    raise RollbackReceiptError(
        REASON_INVALID_SOURCE,
        f"readback source must be a RetainedReceiptStore or a ledger path, got {type(source).__name__}")


class RollbackReceiptGate:
    """Idempotent M01 rollback receipt emission keyed per (release, stage, step)."""

    def __init__(self, store):
        if isinstance(store, (str, os.PathLike)):
            store = RetainedReceiptStore(os.fspath(store))
        if not isinstance(store, RetainedReceiptStore):
            raise RollbackReceiptError(
                REASON_INVALID_STORE,
                f"store must be a RetainedReceiptStore or a ledger path, got {type(store).__name__}")
        self._store = store

    @property
    def store(self) -> RetainedReceiptStore:
        return self._store

    def emit_rollback(self, release_id: str, stage: str, step: str, payload: dict) -> dict:
        """Emit (or idempotently replay) one retained rollback receipt.

        Same payload for the same slot returns the existing retained receipt
        unchanged. A different payload for a slot that already holds a
        retained receipt is a **duplicate append**: it is refused with
        reason ``DUPLICATE_APPEND`` and retained as negative evidence before
        the refusal is raised, leaving the original receipt intact.
        """
        _require_text(release_id, REASON_INVALID_RELEASE_ID, "release_id")
        _require_stage(stage)
        _require_text(step, REASON_INVALID_STEP, "step")
        _require_payload(payload)
        key = ledger_key(release_id, stage, step)
        digest = receipt_digest(release_id, stage, step, payload)
        existing = self._store.get(key)
        if existing is not None:
            if existing["receipt_sha256"] == digest:
                return existing
            self._store.append_negative(
                release_id, stage, step, REASON_DUPLICATE_APPEND, payload_digest(payload),
                existing["receipt_sha256"])
            raise RollbackReceiptError(
                REASON_DUPLICATE_APPEND,
                f"a retained rollback receipt already exists for {release_id}/{stage}/{step}; duplicate append refused")
        record = {
            "schema": RECEIPT_SCHEMA,
            "release_id": release_id,
            "stage": stage,
            "step": step,
            "payload": payload,
            "receipt_sha256": digest,
        }
        self._store.put(key, record)
        return copy.deepcopy(record)

    def get_receipt(self, release_id: str, stage: str, step: str) -> dict:
        """Return a copy of the retained receipt for the slot, or refuse."""
        _require_text(release_id, REASON_INVALID_RELEASE_ID, "release_id")
        _require_stage(stage)
        _require_text(step, REASON_INVALID_STEP, "step")
        record = self._store.get(ledger_key(release_id, stage, step))
        if record is None:
            raise RollbackReceiptError(REASON_NOT_FOUND, f"no retained receipt for {release_id}/{stage}/{step}")
        return record

    def verify_digest(self, release_id: str, stage: str, step: str, expected_digest) -> bool:
        """True only when the retained receipt digest equals ``expected_digest``."""
        record = self.get_receipt(release_id, stage, step)
        if not isinstance(expected_digest, str) or not _HEX64.fullmatch(expected_digest):
            raise RollbackReceiptError(REASON_INVALID_DIGEST, "expected_digest must be 64 lowercase hex chars")
        return record["receipt_sha256"] == expected_digest


def _classify_expected_digest(expected_digest):
    """Schema-boundary classification of an expected digest claim.

    Returns (reason_or_None, valid_bool). A valid claim is exactly 64
    lowercase hex chars. A proper lowercase-hex prefix shorter than 64 is
    reported as truncated; anything else malformed is reported as such.
    """
    if expected_digest is None or expected_digest == "":
        return READBACK_MISSING_DIGEST, False
    if not isinstance(expected_digest, str):
        return READBACK_MALFORMED_DIGEST, False
    if _HEX64.fullmatch(expected_digest):
        return None, True
    if len(expected_digest) < 64 and _HEX.fullmatch(expected_digest):
        return READBACK_TRUNCATED_DIGEST, False
    return READBACK_MALFORMED_DIGEST, False


def _classify_expected_count(expected_count):
    """Schema-boundary classification of an expected retained-count claim."""
    if expected_count is None:
        return READBACK_MISSING_COUNT, False
    if isinstance(expected_count, bool) or not isinstance(expected_count, int) or expected_count < 0:
        return READBACK_MALFORMED_COUNT, False
    return None, True


def readback_receipt(source, *, release_id: str, stage: str, step: str,
                     expected_digest, expected_count=None) -> dict:
    """M06-style read-only consumption of one retained M01 rollback receipt.

    Positive only when the retained receipt exists, its stored digest
    recomputes exactly (integrity), the expected digest claim is a full
    64-lowercase-hex value equal to it, and the expected count claim equals
    the number of receipts retained for that release. Every other outcome is
    an honest negative report carrying the blocking reason -- and this
    function performs **no write of any kind**: M01 rollback evidence is
    never deleted or altered by a readback, whatever its outcome.

    ``source`` is a :class:`RetainedReceiptStore` or a ledger path (a fresh
    read-only consumer view). Malformed ``source``/``release_id``/``stage``/
    ``step`` raise typed errors; malformed *claims* (digest, count) are
    negative outcomes, not exceptions.
    """
    _require_text(release_id, REASON_INVALID_RELEASE_ID, "release_id")
    _require_stage(stage)
    _require_text(step, REASON_INVALID_STEP, "step")
    base = {
        "schema": READBACK_SCHEMA,
        "scope": READBACK_SCOPE,
        "source_refs": list(SOURCE_REFS),
        "positive": False,
        "reason": None,
        "detail": None,
        "release_id": release_id,
        "stage": stage,
        "step": step,
        "expected_digest": expected_digest,
        "observed_digest": None,
        "expected_count": expected_count,
        "observed_release_count": None,
        "retained_count": None,
        "negative_evidence_count": None,
        "digest_match": None,
        "count_match": None,
        "evidence_retained": False,
        "receipt": None,
        "product_qualified": False,
    }
    try:
        store = _coerce_store(source)
    except RollbackReceiptError as exc:
        if exc.reason == REASON_CORRUPT_SNAPSHOT:
            return dict(base, reason=READBACK_CORRUPT_LEDGER, detail=exc.detail, evidence_retained=False)
        raise
    base["retained_count"] = store.count
    base["negative_evidence_count"] = store.negative_count
    base["observed_release_count"] = store.release_count(release_id)

    record = store.get(ledger_key(release_id, stage, step))
    if record is None:
        return dict(base, reason=READBACK_MISSING_RECEIPT,
                    detail=f"no retained receipt for {release_id}/{stage}/{step}",
                    evidence_retained=False)
    base["observed_digest"] = record["receipt_sha256"]
    base["evidence_retained"] = True

    recomputed = receipt_digest(record["release_id"], record["stage"], record["step"], record["payload"])
    if recomputed != record["receipt_sha256"]:
        return dict(base, reason=READBACK_INTEGRITY_MISMATCH,
                    detail="retained receipt digest does not recompute from its content")

    digest_reason, digest_valid = _classify_expected_digest(expected_digest)
    if digest_valid:
        base["digest_match"] = record["receipt_sha256"] == expected_digest
    count_reason, count_valid = _classify_expected_count(expected_count)
    if count_valid:
        base["count_match"] = store.release_count(release_id) == expected_count

    reason = digest_reason or count_reason
    if reason is not None:
        return dict(base, reason=reason)
    if not base["digest_match"]:
        return dict(base, reason=READBACK_DIGEST_MISMATCH,
                    detail="expected digest does not match the retained receipt")
    if not base["count_match"]:
        return dict(base, reason=READBACK_COUNT_MISMATCH,
                    detail=f"expected count {expected_count} != retained count {store.release_count(release_id)} "
                           f"for release {release_id}")
    return dict(
        base, positive=True, digest_match=True, count_match=True,
        receipt={
            "schema": record["schema"],
            "release_id": record["release_id"],
            "stage": record["stage"],
            "step": record["step"],
            "receipt_sha256": record["receipt_sha256"],
            "payload_sha256": payload_digest(record["payload"]),
        })


__all__ = [
    "SCHEMA",
    "RECEIPT_SCHEMA",
    "NEGATIVE_SCHEMA",
    "READBACK_SCHEMA",
    "READBACK_SCOPE",
    "STAGES",
    "SOURCE_REFS",
    "NEGATIVE_REASONS",
    "RollbackReceiptError",
    "RetainedReceiptStore",
    "RollbackReceiptGate",
    "receipt_content",
    "receipt_digest",
    "payload_digest",
    "ledger_key",
    "readback_receipt",
]
