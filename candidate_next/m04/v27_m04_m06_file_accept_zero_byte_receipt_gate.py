"""M04/M06 zero-byte file accept receipt and readback gate."""
import hashlib
import os
import time

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
_SCHEMA = "v27_zero_byte_receipt"
_GATE_SCHEMA = "v27_zero_byte_gate"


class GateError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


_JOURNAL: list = []


def reset_journal() -> None:
    _JOURNAL.clear()


def accept_zero_byte_file(file_path: str, declared_length: int) -> dict:
    if not os.path.exists(file_path):
        raise GateError("FILE_NOT_FOUND", f"path does not exist: {file_path}")
    if not os.path.isfile(file_path):
        raise GateError("NOT_A_FILE", f"path is not a regular file: {file_path}")
    actual_size = os.path.getsize(file_path)
    if actual_size != 0:
        raise GateError("FILE_NOT_EMPTY", f"file has {actual_size} bytes, expected 0")
    if declared_length < 0:
        raise GateError("DECLARED_LENGTH_INVALID",
                        f"declared_length must be >= 0, got {declared_length}")
    if declared_length != 0:
        raise GateError("DECLARED_LENGTH_MISMATCH",
                        f"zero-byte file requires declared_length=0, got {declared_length}")
    payload_digest = hashlib.sha256(b"").hexdigest()
    receipt = {
        "schema": _SCHEMA,
        "event": "accept",
        "file_path": file_path,
        "payload_digest": payload_digest,
        "payload_size": 0,
        "declared_length": declared_length,
        "timestamp": time.time(),
    }
    return receipt


def emit_receipt(receipt: dict) -> None:
    if receipt.get("schema") != _SCHEMA:
        raise GateError("SCHEMA_MISMATCH", "unknown receipt schema")
    _JOURNAL.append(receipt)


def readback_zero_byte_receipt(receipt: dict) -> dict:
    base = {"schema": _GATE_SCHEMA, "positive": False, "digest_match": False}
    if receipt is None:
        return dict(base, reason="RECEIPT_MISSING")
    if not isinstance(receipt, dict):
        return dict(base, reason="RECEIPT_MALFORMED")
    if receipt.get("schema") != _SCHEMA:
        return dict(base, reason="SCHEMA_MISMATCH")
    if receipt.get("event") != "accept":
        return dict(base, reason="EVENT_TYPE_INVALID")
    declared = receipt.get("declared_length")
    if declared != 0:
        return dict(base, reason="DECLARED_LENGTH_NOT_ZERO")
    stored_digest = receipt.get("payload_digest")
    if stored_digest is None:
        return dict(base, reason="DIGEST_MISSING")
    if stored_digest != EMPTY_SHA256:
        return dict(base, reason="DIGEST_MISMATCH")
    if receipt.get("payload_size") != 0:
        return dict(base, reason="SIZE_MISMATCH")
    return dict(base, positive=True, digest_match=True, reason=None,
                payload_digest=stored_digest, event="readback")


def run_journey(file_path: str) -> list:
    reset_journal()
    receipt = accept_zero_byte_file(file_path, declared_length=0)
    emit_receipt(receipt)
    readback = readback_zero_byte_receipt(receipt)
    events = [
        {"event": "accept", "file_path": file_path, "payload_digest": receipt["payload_digest"]},
        {"event": "readback", "file_path": file_path, "payload_digest": readback["payload_digest"]},
    ]
    return events
