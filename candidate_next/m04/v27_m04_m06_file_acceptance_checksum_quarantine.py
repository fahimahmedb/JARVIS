"""M04→M06 file acceptance: revision-pinned receipts, checksum quarantine, mobile readback.

A real caller submits a file through :func:`accept_file`, the M04 acceptance
path.  The submitted bytes are read once, hashed, and the caller receives a
revision-pinned acceptance receipt whose ``receipt_sha256`` covers every field.
A declared checksum that does not match the submitted bytes is quarantined
*before handoff*: the caller gets a quarantine receipt naming the rejected file
and a concrete recovery action instead of an acceptance receipt.

M06 then reads the receipt back on mobile through :func:`m06_readback`.  The
readback fails closed:

* a missing or malformed receipt (including a tampered ``receipt_sha256`` or a
  forged field) is rejected and no mobile confirmation state is created;
* a receipt pinned to another revision is rejected;
* a file whose checksum changed between acceptance and readback — or that can
  no longer be read — is denied with a quarantine receipt and no handoff
  occurs;
* an acceptance-time quarantine receipt read back by M06 renders a
  user-visible message naming the rejected file and the recovery action.

Only caller-supplied inputs are read; nothing is written, no network, wall
clock, secret, production mutation or product-qualification claim is involved.
This is an isolated DEV component.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re

ACCEPTANCE_SCHEMA = "jarvis.m04.file-acceptance-receipt.v1"
QUARANTINE_SCHEMA = "jarvis.m04.checksum-quarantine-receipt.v1"
READBACK_SCHEMA = "jarvis.m06.mobile-readback.v1"

STATUS_ACCEPTED = "ACCEPTED"
STATUS_QUARANTINED = "QUARANTINED"
STATUS_REJECTED = "REJECTED"

REASON_CHECKSUM_MISMATCH = "CHECKSUM_MISMATCH"
REASON_FILE_UNVERIFIABLE = "FILE_UNVERIFIABLE"
REASON_MISSING_RECEIPT = "MISSING_RECEIPT"
REASON_MALFORMED_RECEIPT = "MALFORMED_RECEIPT"
REASON_REVISION_MISMATCH = "REVISION_MISMATCH"

# Fail-closed recovery, always naming what the caller must redo.
RECOVERY_ACTION = "RESTORE_OR_RESUBMIT_ORIGINAL_FILE_THEN_REPEAT_ACCEPTANCE"

MAX_FILE_BYTES = 1_048_576
MAX_REVISION_CHARS = 128

ACCEPTANCE_FIELDS = frozenset({
    "schema", "receipt_id", "submission_id", "revision", "file_name",
    "file_sha256", "byte_size", "status", "receipt_sha256",
})
QUARANTINE_FIELDS = frozenset({
    "schema", "submission_id", "file_name", "reason", "expected_sha256",
    "observed_sha256", "recovery_action", "detail", "quarantine_sha256",
})
READBACK_FIELDS = frozenset({
    "schema", "status", "reason", "detail", "revision", "file_name",
    "handoff", "quarantine", "mobile_confirmation", "user_message",
})
ACCEPTANCE_DIGEST_FIELDS = ACCEPTANCE_FIELDS - {"receipt_sha256"}
QUARANTINE_DIGEST_FIELDS = QUARANTINE_FIELDS - {"quarantine_sha256"}

_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class AcceptanceError(ValueError):
    """Invalid caller input or an unreadable submitted file (fail closed)."""

    def __init__(self, reason, detail):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _digest(document, fields):
    core = {key: document[key] for key in fields}
    return sha256_hex(_canonical(core).encode("utf-8"))


def _validate_revision(revision):
    if not isinstance(revision, str) or not revision.strip():
        raise AcceptanceError("INVALID_REVISION", "revision must be a non-empty string")
    if len(revision) > MAX_REVISION_CHARS or "\x00" in revision:
        raise AcceptanceError(
            "INVALID_REVISION",
            f"revision must be at most {MAX_REVISION_CHARS} chars without NUL",
        )
    return revision


def _read_file(file_path, limit=MAX_FILE_BYTES):
    path = pathlib.Path(file_path)
    try:
        with open(path, "rb") as handle:
            data = handle.read(limit + 1)
    except FileNotFoundError as exc:
        raise AcceptanceError("FILE_MISSING", f"no submitted file at {path}") from exc
    except OSError as exc:
        raise AcceptanceError("FILE_UNREADABLE", f"cannot read {path}: {exc}") from exc
    if len(data) > limit:
        raise AcceptanceError(
            "FILE_TOO_LARGE", f"{path} exceeds the {limit} byte acceptance bound",
        )
    return data


def _file_name_of(file_path):
    return pathlib.Path(file_path).name


def _quarantine_document(submission_id, file_name, reason, expected, observed, detail):
    document = {
        "schema": QUARANTINE_SCHEMA,
        "submission_id": submission_id,
        "file_name": file_name,
        "reason": reason,
        "expected_sha256": expected,
        "observed_sha256": observed,
        "recovery_action": RECOVERY_ACTION,
        "detail": detail,
    }
    document["quarantine_sha256"] = _digest(document, QUARANTINE_DIGEST_FIELDS)
    return document


def accept_file(submission_id, file_path, revision, *, declared_sha256=None):
    """M04 acceptance path: return an acceptance or quarantine receipt.

    The submitted bytes are hashed once.  A caller-declared checksum that does
    not match them yields a quarantine receipt *before handoff* — no
    acceptance receipt is ever issued for mismatched content.
    """
    if not isinstance(submission_id, str) or not _ID.fullmatch(submission_id):
        raise AcceptanceError("INVALID_SUBMISSION_ID", f"bad submission id {submission_id!r}")
    revision = _validate_revision(revision)
    if declared_sha256 is not None:
        if not isinstance(declared_sha256, str) or not _SHA256.fullmatch(declared_sha256):
            raise AcceptanceError(
                "INVALID_DECLARED_CHECKSUM", "declared checksum must be 64 lowercase hex chars",
            )
    data = _read_file(file_path)
    observed = sha256_hex(data)
    file_name = _file_name_of(file_path)
    if declared_sha256 is not None and declared_sha256 != observed:
        return _quarantine_document(
            submission_id, file_name, REASON_CHECKSUM_MISMATCH,
            declared_sha256, observed,
            f"file {file_name}: declared checksum {declared_sha256} "
            f"does not match submitted bytes {observed}",
        )
    receipt = {
        "schema": ACCEPTANCE_SCHEMA,
        "submission_id": submission_id,
        "revision": revision,
        "file_name": file_name,
        "file_sha256": observed,
        "byte_size": len(data),
        "status": STATUS_ACCEPTED,
    }
    receipt["receipt_id"] = _receipt_id(receipt)
    receipt["receipt_sha256"] = _digest(receipt, ACCEPTANCE_DIGEST_FIELDS)
    return receipt


def _receipt_id(receipt):
    """Deterministic id binding submission, revision, name, size and digest."""
    core = {key: receipt[key]
            for key in ("submission_id", "revision", "file_name",
                        "file_sha256", "byte_size")}
    return sha256_hex(_canonical(core).encode("utf-8"))[:32]


def receipt_violations(receipt):
    """Return the concrete schema violations of a candidate receipt."""
    if not isinstance(receipt, dict):
        return [f"receipt must be a mapping, got {type(receipt).__name__}"]
    problems = []
    missing = sorted(ACCEPTANCE_FIELDS - set(receipt))
    if missing:
        problems.append("missing fields: " + ",".join(missing))
    extra = sorted(set(receipt) - ACCEPTANCE_FIELDS)
    if extra:
        problems.append("unknown fields: " + ",".join(extra))
    if set(receipt) != ACCEPTANCE_FIELDS:
        return problems
    if receipt["schema"] != ACCEPTANCE_SCHEMA:
        problems.append("wrong schema")
    if not isinstance(receipt["submission_id"], str) or not _ID.fullmatch(receipt["submission_id"]):
        problems.append("invalid submission_id")
    revision = receipt["revision"]
    if (not isinstance(revision, str) or not revision or len(revision) > MAX_REVISION_CHARS
            or "\x00" in revision):
        problems.append("invalid revision")
    file_name = receipt["file_name"]
    if (not isinstance(file_name, str) or not file_name or "/" in file_name
            or "\\" in file_name or file_name in (".", "..")):
        problems.append("invalid file_name")
    if not isinstance(receipt["file_sha256"], str) or not _SHA256.fullmatch(receipt["file_sha256"]):
        problems.append("invalid file_sha256")
    if (type(receipt["byte_size"]) is not int or receipt["byte_size"] < 0
            or receipt["byte_size"] > MAX_FILE_BYTES):
        problems.append("invalid byte_size")
    if receipt["status"] != STATUS_ACCEPTED:
        problems.append("invalid status")
    if not isinstance(receipt["receipt_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", receipt["receipt_id"]):
        problems.append("invalid receipt_id")
    if not isinstance(receipt["receipt_sha256"], str) or not _SHA256.fullmatch(receipt["receipt_sha256"]):
        problems.append("invalid receipt_sha256")
    elif receipt["receipt_sha256"] != _digest(receipt, ACCEPTANCE_DIGEST_FIELDS):
        problems.append("receipt digest mismatch")
    elif receipt["receipt_id"] != _receipt_id(receipt):
        problems.append("receipt_id not derived from receipt content")
    return problems


def _quarantine_violations(receipt):
    if not isinstance(receipt, dict):
        return [f"quarantine receipt must be a mapping, got {type(receipt).__name__}"]
    problems = []
    missing = sorted(QUARANTINE_FIELDS - set(receipt))
    if missing:
        problems.append("missing fields: " + ",".join(missing))
    extra = sorted(set(receipt) - QUARANTINE_FIELDS)
    if extra:
        problems.append("unknown fields: " + ",".join(extra))
    if set(receipt) != QUARANTINE_FIELDS:
        return problems
    if receipt["schema"] != QUARANTINE_SCHEMA:
        problems.append("wrong schema")
    if not isinstance(receipt["submission_id"], str) or not _ID.fullmatch(receipt["submission_id"]):
        problems.append("invalid submission_id")
    if not isinstance(receipt["file_name"], str) or not receipt["file_name"]:
        problems.append("invalid file_name")
    if receipt["reason"] not in (REASON_CHECKSUM_MISMATCH, REASON_FILE_UNVERIFIABLE):
        problems.append("invalid reason")
    if receipt["expected_sha256"] is not None and (
            not isinstance(receipt["expected_sha256"], str)
            or not _SHA256.fullmatch(receipt["expected_sha256"])):
        problems.append("invalid expected_sha256")
    if receipt["observed_sha256"] is not None and (
            not isinstance(receipt["observed_sha256"], str)
            or not _SHA256.fullmatch(receipt["observed_sha256"])):
        problems.append("invalid observed_sha256")
    if receipt["recovery_action"] != RECOVERY_ACTION:
        problems.append("invalid recovery_action")
    if not isinstance(receipt["detail"], str) or not receipt["detail"]:
        problems.append("invalid detail")
    if not isinstance(receipt["quarantine_sha256"], str) or not _SHA256.fullmatch(receipt["quarantine_sha256"]):
        problems.append("invalid quarantine_sha256")
    elif receipt["quarantine_sha256"] != _digest(receipt, QUARANTINE_DIGEST_FIELDS):
        problems.append("quarantine digest mismatch")
    return problems


def _readback(status, reason, detail, *, revision=None, file_name=None,
              quarantine=None, handoff=None, confirmation=None, user_message=""):
    return {
        "schema": READBACK_SCHEMA,
        "status": status,
        "reason": reason,
        "detail": detail,
        "revision": revision,
        "file_name": file_name,
        "handoff": handoff,
        "quarantine": quarantine,
        "mobile_confirmation": confirmation,
        "user_message": user_message,
    }


def _rejected(reason, detail, file_name=None):
    return _readback(STATUS_REJECTED, reason, detail, file_name=file_name,
                     user_message=f"Readback refused: {detail}")


def _quarantined(quarantine):
    file_name = quarantine["file_name"]
    user_message = (
        f"File {file_name} was quarantined ({quarantine['reason']}) and was NOT handed off. "
        f"Recovery action: {quarantine['recovery_action']}."
    )
    return _readback(STATUS_QUARANTINED, quarantine["reason"], quarantine["detail"],
                     file_name=file_name, quarantine=quarantine, handoff=None,
                     user_message=user_message)


def m06_readback(receipt, *, revision, file_path, mobile_state=None):
    """M06 mobile readback of one M04 receipt; fails closed on every doubt.

    ``mobile_state`` is a caller-owned mapping.  It is only written when the
    readback is accepted; every rejection or quarantine leaves it untouched, so
    no mobile confirmation state is created for a missing, malformed or stale
    receipt.
    """
    revision = _validate_revision(revision)
    if receipt is None:
        return _rejected(REASON_MISSING_RECEIPT, "no acceptance receipt was provided")
    if not isinstance(receipt, dict):
        return _rejected(REASON_MALFORMED_RECEIPT,
                         "receipt is not a mapping", file_name=None)
    schema = receipt.get("schema")
    if schema == QUARANTINE_SCHEMA:
        violations = _quarantine_violations(receipt)
        if violations:
            return _rejected(REASON_MALFORMED_RECEIPT,
                             "; ".join(violations), file_name=receipt.get("file_name"))
        # An acceptance-time quarantine stands until the caller re-accepts.
        return _quarantined(receipt)
    violations = receipt_violations(receipt)
    if violations:
        return _rejected(REASON_MALFORMED_RECEIPT, "; ".join(violations),
                         file_name=receipt.get("file_name")
                         if isinstance(receipt.get("file_name"), str) else None)
    if receipt["revision"] != revision:
        return _rejected(
            REASON_REVISION_MISMATCH,
            f"receipt pinned to revision {receipt['revision']}, reader at {revision}",
            file_name=receipt["file_name"],
        )
    try:
        data = _read_file(file_path)
    except AcceptanceError as exc:
        return _quarantined(_quarantine_document(
            receipt["submission_id"], receipt["file_name"], REASON_FILE_UNVERIFIABLE,
            receipt["file_sha256"], None, exc.detail,
        ))
    observed = sha256_hex(data)
    if observed != receipt["file_sha256"]:
        return _quarantined(_quarantine_document(
            receipt["submission_id"], receipt["file_name"], REASON_CHECKSUM_MISMATCH,
            receipt["file_sha256"], observed,
            f"checksum changed between acceptance and readback: "
            f"accepted {receipt['file_sha256']}, read {observed}",
        ))
    confirmation = {
        "receipt_id": receipt["receipt_id"],
        "file_name": receipt["file_name"],
        "file_sha256": receipt["file_sha256"],
        "revision": receipt["revision"],
        "confirmed": True,
    }
    if mobile_state is not None:
        if not isinstance(mobile_state, dict):
            raise TypeError("mobile_state must be a mapping or None")
        mobile_state["confirmation"] = confirmation
    handoff = {
        "receipt_id": receipt["receipt_id"],
        "file_name": receipt["file_name"],
        "file_sha256": receipt["file_sha256"],
        "revision": receipt["revision"],
    }
    return _readback(
        STATUS_ACCEPTED, None, "checksum verified at readback",
        revision=receipt["revision"], file_name=receipt["file_name"],
        handoff=handoff, confirmation=confirmation,
        user_message=f"File {receipt['file_name']} verified at revision "
                     f"{receipt['revision']}; handoff ready for M06.",
    )


# Concise aliases for the two real operations: accept this file, read it back.
submit_acceptance = accept_file
readback_mobile = m06_readback

__all__ = [
    "ACCEPTANCE_FIELDS", "ACCEPTANCE_SCHEMA", "AcceptanceError", "MAX_FILE_BYTES",
    "QUARANTINE_FIELDS", "QUARANTINE_SCHEMA", "READBACK_FIELDS", "READBACK_SCHEMA",
    "REASON_CHECKSUM_MISMATCH", "REASON_FILE_UNVERIFIABLE",
    "REASON_MALFORMED_RECEIPT", "REASON_MISSING_RECEIPT",
    "REASON_REVISION_MISMATCH", "RECOVERY_ACTION", "STATUS_ACCEPTED",
    "STATUS_QUARANTINED", "STATUS_REJECTED",
    "accept_file", "m06_readback", "readback_mobile", "receipt_violations",
    "sha256_hex", "submit_acceptance",
]
