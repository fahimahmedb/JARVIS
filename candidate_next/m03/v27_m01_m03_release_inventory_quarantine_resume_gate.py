"""M03 quarantine resume recovery gate.

Admits resume only when the M01 release inventory checksum recomputed from the
actual inventory projection (release_inventory.inventory_hash) matches BOTH the
inventory's declared hash AND the rollback receipt emitted by the real M01
consumer (consumer_8f73b84c99a6). Any mismatch blocks resume and preserves the
quarantine state; inputs are never mutated.
"""
from __future__ import annotations

import copy
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))
import release_inventory  # noqa: E402
import consumer_8f73b84c99a6  # noqa: E402

REASON_MISSING_RECEIPT = "MISSING_ROLLBACK_RECEIPT"
REASON_STALE_RECEIPT = "STALE_ROLLBACK_RECEIPT"
REASON_CHECKSUM_MISMATCH = "INVENTORY_CHECKSUM_MISMATCH"
REASON_INTEGRITY_FAILURE = "INVENTORY_INTEGRITY_FAILURE"
REASON_DUPLICATE_KEY = "DUPLICATE_RELEASE_INVENTORY_KEY"
REASON_INVENTORY_MISSING = "INVENTORY_MISSING"


class QuarantineRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def make_rollback_receipt(inventory: dict) -> dict:
    """Bind a rollback receipt to the current candidate inventory checksum."""
    if not isinstance(inventory, dict):
        raise QuarantineRefusal(REASON_INVENTORY_MISSING, "inventory is not a mapping")
    sha = inventory.get("inventory_sha256", "")
    if not sha:
        raise QuarantineRefusal(REASON_INVENTORY_MISSING, "inventory has no inventory_sha256")
    return {
        "status": "CONSUMED_LOCAL",
        "evidence": {"archive_sha256": sha, "receipt": "candidate-bound"},
    }


def evaluate_gate(inventory: dict | None, rollback_receipt: dict | None) -> dict:
    """Admit resume only when inventory integrity and receipt agree."""
    if inventory is None:
        raise QuarantineRefusal(REASON_INVENTORY_MISSING, "inventory is None")
    if rollback_receipt is None:
        raise QuarantineRefusal(REASON_MISSING_RECEIPT, "rollback_receipt is None")
    inv = copy.deepcopy(inventory)
    rcpt = copy.deepcopy(rollback_receipt)
    if not isinstance(inv, dict):
        raise QuarantineRefusal(REASON_INVENTORY_MISSING, "inventory is not a mapping")
    files = inv.get("files")
    if files is None or not isinstance(files, (list, tuple)):
        raise QuarantineRefusal(REASON_INVENTORY_MISSING, "inventory has no usable 'files' list")
    seen: set = set()
    for entry in files:
        path = entry.get("path") if isinstance(entry, dict) else None
        if path in seen:
            raise QuarantineRefusal(REASON_DUPLICATE_KEY, f"duplicate path {path!r}")
        seen.add(path)
    try:
        recomputed = release_inventory.inventory_hash(inv)
    except Exception as exc:
        raise QuarantineRefusal(REASON_INTEGRITY_FAILURE, f"cannot hash inventory: {exc}") from exc
    declared = inv.get("inventory_sha256", "")
    if recomputed != declared:
        raise QuarantineRefusal(
            REASON_INTEGRITY_FAILURE,
            f"recomputed {recomputed} != declared {declared}",
        )
    if not isinstance(rcpt, dict):
        raise QuarantineRefusal(REASON_STALE_RECEIPT, "rollback receipt is not a mapping")
    status = rcpt.get("status")
    if status != "CONSUMED_LOCAL":
        raise QuarantineRefusal(REASON_STALE_RECEIPT, f"receipt status={status!r}")
    evidence = rcpt.get("evidence")
    if not isinstance(evidence, dict):
        raise QuarantineRefusal(REASON_STALE_RECEIPT, "receipt has no evidence mapping")
    archive_sha = evidence.get("archive_sha256", "")
    if not archive_sha:
        raise QuarantineRefusal(REASON_STALE_RECEIPT, "evidence missing archive_sha256")
    if recomputed != archive_sha:
        raise QuarantineRefusal(
            REASON_CHECKSUM_MISMATCH,
            f"inventory_hash={recomputed} != archive_sha256={archive_sha}",
        )
    return {"allowed": True, "reason": "RESUME_ADMITTED", "inventory_sha256": recomputed}


def build_resume_admission(manifest: dict, rollback_receipt: dict | None = None,
                           receipt_source: dict | None = None) -> dict:
    """Full path: manifest -> build_inventory -> real consumer receipt -> gate.

    When no receipt is supplied, the real M01 consumer consumes its canonical
    fixture source; that receipt is then checked against the freshly built
    inventory, so a stale or foreign receipt blocks the resume.
    """
    inv = release_inventory.build_inventory(manifest)
    if rollback_receipt is None:
        source = receipt_source or consumer_8f73b84c99a6.ReceiptSource.canonical()
        rollback_receipt = consumer_8f73b84c99a6.consume(source)
    return evaluate_gate(inv, rollback_receipt)
