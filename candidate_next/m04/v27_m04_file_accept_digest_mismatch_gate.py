"""File acceptance digest mismatch receipt gate.

Accepts a file write only when the computed digest matches the declared digest.
On acceptance, records a receipt with digest and byte count for readback.
On mismatch, rejects acceptance and removes any pre-existing accepted receipt.
Receipt writes are atomic (write-to-temp + rename).
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path


def compute_digest(data: bytes, algorithm: str = "sha256") -> str:
    h = hashlib.new(algorithm)
    h.update(data)
    return h.hexdigest()


def _invalidate_receipt(receipt_path: str) -> None:
    """Remove a pre-existing receipt so no stale accepted receipt remains."""
    if os.path.exists(receipt_path):
        os.unlink(receipt_path)


def _atomic_write_receipt(receipt_path: str, receipt: dict) -> None:
    """Write receipt atomically via temp file + os.replace."""
    dir_path = os.path.dirname(receipt_path) or "."
    os.makedirs(dir_path, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=dir_path, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(receipt, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, receipt_path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _open_file(path, mode):
    """Wrapper around open to allow test patching."""
    return open(path, mode)


def accept_file(target_path: str, content: bytes, declared_digest: str,
                algorithm: str = "sha256", receipt_path: str = None) -> dict:
    if receipt_path is None:
        receipt_path = target_path + ".receipt.json"

    actual_digest = compute_digest(content, algorithm)
    byte_count = len(content)

    if actual_digest != declared_digest:
        _invalidate_receipt(receipt_path)
        return {
            "accepted": False,
            "reason": "digest_mismatch",
            "declared": declared_digest,
            "computed": actual_digest,
            "byte_count": byte_count,
        }

    dir_path = os.path.dirname(target_path) or "."
    os.makedirs(dir_path, exist_ok=True)

    fd = os.open(target_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        written = os.write(fd, content)
    finally:
        os.close(fd)

    if written != byte_count:
        if os.path.exists(target_path):
            os.unlink(target_path)
        _invalidate_receipt(receipt_path)
        return {
            "accepted": False,
            "reason": "truncated_write",
            "declared": declared_digest,
            "computed": actual_digest,
            "expected_bytes": byte_count,
            "written_bytes": written,
        }

    with _open_file(target_path, "rb") as f:
        readback = f.read()
    readback_digest = compute_digest(readback, algorithm)

    if readback_digest != actual_digest:
        if os.path.exists(target_path):
            os.unlink(target_path)
        _invalidate_receipt(receipt_path)
        return {
            "accepted": False,
            "reason": "readback_mismatch",
            "declared": declared_digest,
            "computed": actual_digest,
            "readback": readback_digest,
            "byte_count": byte_count,
        }

    receipt = {
        "accepted": True,
        "path": target_path,
        "digest": actual_digest,
        "algorithm": algorithm,
        "byte_count": byte_count,
    }
    _atomic_write_receipt(receipt_path, receipt)
    return receipt


def read_receipt(receipt_path: str) -> dict:
    with open(receipt_path, "r") as f:
        return json.load(f)
