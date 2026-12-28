"""M01 rollback receipt retention across restart gate (PRODUCT:F02).

Retention contract, wired to the real read-only consumer adapter
``candidate_next/m01/consumer_8f73b84c99a6.py``:

* **Initiation** -- :func:`initiate_rollback` consumes the already verified
  local fixture through ``consumer_8f73b84c99a6.consume`` and retains
  exactly one rollback receipt in a caller-designated local ledger file.
  A view is admitted only when it matches what the real adapter produces
  (adapter, task id, status, guards, evidence), so a forged, mutated or
  qualified view is refused (``invalid_view``) before any receipt exists.
* **Restart** -- a process restart is modelled by a fresh gate instance over
  the same ledger path. :func:`readback_after_restart` preserves the
  retained receipt with unchanged ``digest``, ``sequence`` /
  ``sequence_count``, ``rollback_id`` and ``evidence_count``, and never
  appends a duplicate receipt.
* **Fail closed** -- a missing, truncated, empty or tampered retained
  receipt raises an explicit ``missing_receipt`` refusal and is never
  repaired, re-serialized or synthesized: neither readback nor the
  restart replay path writes when the retained receipt is gone.
* **Replay** -- :func:`replay_after_restart` is the duplicate restart
  replay path: re-sending the already retained rollback id is rejected
  (``duplicate_rollback``) without increasing the retained receipt count.

References: PRODUCT:F02. Local DEV candidate only: stdlib file I/O confined
to the caller-designated path, no network, no subprocess, no secret, no
production mutation, no product/native qualification claim.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from consumer_8f73b84c99a6 import (  # noqa: E402
    CANONICAL_TASK_ID,
    ReceiptSource,
    Refusal,
    consume,
    sha256_text,
)

SCHEMA = "v27.m01.rollback_receipt_retention_restart_gate/1"
RECEIPT_SCHEMA = "v27.m01.rollback_receipt_retention_receipt/1"
SOURCE_REFS = ("PRODUCT:F02",)

REASON_MISSING_RECEIPT = "missing_receipt"
REASON_DUPLICATE_ROLLBACK = "duplicate_rollback"
REASON_INVALID_VIEW = "invalid_view"

STATUS_RETAINED = "RETAINED"
CONSUMER_ADAPTER = "candidate_next/m01/consumer_8f73b84c99a6.py"

_HEX64 = re.compile(r"[0-9a-f]{64}")


def canonical(value) -> str:
    """Canonical JSON used for every digest and for the persisted bytes."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def receipt_digest(receipt: dict) -> str:
    """sha256 over the canonical receipt without its own ``digest`` field."""
    return sha256_text(canonical({k: v for k, v in receipt.items() if k != "digest"}))


# ------------------------------------------------------- consumer view gate --

def _validated_view(view) -> None:
    """Refuse any view the real consumer adapter would not have produced.

    The expected values are obtained by consuming the verified fixture right
    now, so only a view of the genuine ``consumer_8f73b84c99a6`` consumption
    is admissible; everything else (forged, truncated, mutated or qualified)
    raises ``invalid_view`` before a receipt is derived from it.
    """
    if not isinstance(view, dict):
        raise Refusal(REASON_INVALID_VIEW, f"consumer view must be a dict, got {type(view).__name__}")
    expected = consume(ReceiptSource.canonical())
    if view.get("adapter") != expected["adapter"]:
        raise Refusal(
            REASON_INVALID_VIEW,
            f"view was not produced by {CONSUMER_ADAPTER}: adapter {view.get('adapter')!r}",
        )
    if view.get("task_id") != expected["task_id"]:
        raise Refusal(
            REASON_INVALID_VIEW,
            f"view task_id {view.get('task_id')!r} is out of scope; expected {expected['task_id']!r}",
        )
    if view.get("status") != expected["status"]:
        raise Refusal(
            REASON_INVALID_VIEW,
            f"view status {view.get('status')!r} is not the consumed local state {expected['status']!r}",
        )
    guards = view.get("guards")
    if not isinstance(guards, dict) or guards != expected["guards"]:
        claim = guards.get("native_or_product_qualification_claim") if isinstance(guards, dict) else None
        if claim is not None and claim != expected["guards"]["native_or_product_qualification_claim"]:
            raise Refusal(
                REASON_INVALID_VIEW,
                "view carries a native/product qualification claim; "
                "only the unqualified consumed local view is admissible",
            )
        raise Refusal(REASON_INVALID_VIEW, "view guards do not match the consumed local view")
    evidence = view.get("evidence")
    if not isinstance(evidence, dict):
        raise Refusal(REASON_INVALID_VIEW, f"view evidence must be a dict, got {type(evidence).__name__}")
    if evidence != expected["evidence"]:
        keys = sorted(set(evidence) | set(expected["evidence"]))
        mismatched = [k for k in keys if evidence.get(k) != expected["evidence"].get(k)]
        raise Refusal(
            REASON_INVALID_VIEW,
            "view evidence differs from the verified fixture evidence on: " + ", ".join(mismatched),
        )


def _receipt_from_view(view) -> dict:
    """Derive the receipt skeleton (sequence and digest are added on retention)."""
    _validated_view(view)
    return {
        "schema": RECEIPT_SCHEMA,
        "rollback_id": view["task_id"],
        "consumer_adapter": view["adapter"],
        "source_refs": list(SOURCE_REFS),
        "evidence": dict(view["evidence"]),
        "evidence_count": len(view["evidence"]),
    }


# ------------------------------------------------- ledger integrity boundary --

def _receipt_failure(receipt) -> str | None:
    """Describe why one retained receipt cannot be trusted, or ``None``."""
    if not isinstance(receipt, dict):
        return "retained receipt is not an object"
    if receipt.get("schema") != RECEIPT_SCHEMA:
        return "retained receipt schema mismatch"
    rollback_id = receipt.get("rollback_id")
    if not isinstance(rollback_id, str) or not rollback_id:
        return "retained receipt has no rollback id"
    if rollback_id != CANONICAL_TASK_ID:
        return f"retained receipt rollback id {rollback_id!r} is out of scope"
    adapter = receipt.get("consumer_adapter")
    if not isinstance(adapter, str) or not adapter.endswith("consumer_8f73b84c99a6.py"):
        return "retained receipt is not bound to consumer_8f73b84c99a6.py"
    if receipt.get("source_refs") != list(SOURCE_REFS):
        return "retained receipt source_refs mismatch"
    sequence = receipt.get("sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        return "retained receipt has an invalid sequence"
    evidence = receipt.get("evidence")
    if not isinstance(evidence, dict) or not evidence:
        return "retained receipt has no evidence"
    if receipt.get("evidence_count") != len(evidence):
        return "retained receipt evidence_count mismatch"
    claimed = receipt.get("digest")
    if not isinstance(claimed, str) or not _HEX64.fullmatch(claimed):
        return "retained receipt digest is not a sha256 hex digest"
    if claimed != receipt_digest(receipt):
        return "retained receipt digest mismatch"
    return None


def _ledger_failure(data) -> str | None:
    """Describe why the persisted ledger cannot be trusted, or ``None``."""
    if not isinstance(data, dict):
        return "ledger root is not an object"
    if data.get("schema") != SCHEMA:
        return "ledger schema mismatch"
    receipts = data.get("receipts")
    if not isinstance(receipts, list):
        return "ledger receipts are missing or not a list"
    sequence_count = data.get("sequence_count")
    if isinstance(sequence_count, bool) or not isinstance(sequence_count, int):
        return "ledger sequence_count is missing or invalid"
    if sequence_count != len(receipts):
        return f"ledger sequence_count {sequence_count} does not match {len(receipts)} retained receipt(s)"
    seen: set[str] = set()
    for index, receipt in enumerate(receipts):
        failure = _receipt_failure(receipt)
        if failure is not None:
            return f"retained receipt {index}: {failure}"
        if receipt["sequence"] != index + 1:
            return f"retained receipt {index} has sequence {receipt['sequence']}, expected {index + 1}"
        if receipt["rollback_id"] in seen:
            return f"duplicate retained rollback id {receipt['rollback_id']!r}"
        seen.add(receipt["rollback_id"])
    return None


# ------------------------------------------------------------- retention gate --

class ReceiptRetentionLedger:
    """Caller-designated local ledger retaining rollback receipts across restart.

    Construction only *reads*: a fresh instance over an existing path models
    a process restart, and never creates, repairs or re-serializes anything.
    A corrupt or truncated ledger is remembered as a failure and every
    receipt-requiring operation then fails closed with ``missing_receipt``.
    """

    def __init__(self, path) -> None:
        self._path = Path(path)
        self._receipts: list[dict] = []
        self._sequence_count = 0
        self._present = False
        self._failure: str | None = None
        self._load()

    # -- load (read-only, never writes) --------------------------------------
    def _load(self) -> None:
        try:
            raw = self._path.read_bytes()
        except FileNotFoundError:
            return  # fresh: no ledger retained yet; no file is created here
        except OSError as exc:
            self._failure = f"ledger unreadable: {exc}"
            return
        self._present = True
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._failure = f"ledger is truncated or not valid JSON: {exc}"
            return
        failure = _ledger_failure(data)
        if failure is not None:
            self._failure = failure
            return
        self._receipts = list(data["receipts"])
        self._sequence_count = data["sequence_count"]

    # -- introspection -------------------------------------------------------
    @property
    def path(self) -> Path:
        return self._path

    @property
    def receipt_count(self) -> int:
        return len(self._receipts)

    @property
    def sequence_count(self) -> int:
        return self._sequence_count

    @property
    def failure(self) -> str | None:
        return self._failure

    # -- retention -----------------------------------------------------------
    def require_retained(self) -> None:
        """Raise ``missing_receipt`` unless an intact receipt is retained.

        Absent, empty, truncated or tampered ledgers all fail closed here;
        nothing is ever created or repaired to satisfy this check.
        """
        if self._failure is not None:
            raise Refusal(REASON_MISSING_RECEIPT, self._failure)
        if not self._receipts:
            where = "ledger file present but empty" if self._present else f"ledger file absent at {self._path}"
            raise Refusal(REASON_MISSING_RECEIPT, f"no rollback receipt retained ({where})")

    def record(self, view) -> dict:
        """Retain exactly one rollback receipt derived from a consumer view.

        Fails closed before any write: ``missing_receipt`` on a corrupt
        ledger, ``invalid_view`` on a view the consumer would not produce,
        ``duplicate_rollback`` on an already retained rollback id (count
        stays unchanged).
        """
        if self._failure is not None:
            raise Refusal(REASON_MISSING_RECEIPT, self._failure)
        receipt = _receipt_from_view(view)
        for retained in self._receipts:
            if retained["rollback_id"] == receipt["rollback_id"]:
                raise Refusal(
                    REASON_DUPLICATE_ROLLBACK,
                    f"rollback id {receipt['rollback_id']!r} is already retained "
                    f"({self._sequence_count} receipt(s)); a restart replay is rejected "
                    "without increasing the retained receipt count",
                )
        receipt["sequence"] = self._sequence_count + 1
        receipt["digest"] = receipt_digest(receipt)
        receipts = self._receipts + [receipt]
        self._write({"schema": SCHEMA, "sequence_count": len(receipts), "receipts": receipts})
        self._receipts = receipts
        self._sequence_count = len(receipts)
        return copy.deepcopy(receipt)

    def readback(self) -> dict:
        """Canonical, idempotent readback of the retained receipt(s)."""
        self.require_retained()
        receipts = copy.deepcopy(self._receipts)
        return {
            "schema": SCHEMA,
            "status": STATUS_RETAINED,
            "receipt_count": len(receipts),
            "sequence_count": self._sequence_count,
            "rollback_ids": [r["rollback_id"] for r in receipts],
            "receipts": receipts,
        }

    # -- durable persistence (atomic replace, no stray temp file) ------------
    def _write(self, data: dict) -> None:
        payload = canonical(data)
        fd, tmp_path = tempfile.mkstemp(dir=str(self._path.parent), prefix=".rollback_receipt_", suffix=".tmp")
        try:
            handle = os.fdopen(fd, "w", encoding="utf-8")
            fd = -1
            with handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, str(self._path))
            tmp_path = None
        finally:
            if fd != -1:
                os.close(fd)
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass


# ------------------------------------------------------- functional wire points --

def _consume_view(source=None) -> dict:
    return consume(ReceiptSource.canonical() if source is None else source)


def initiate_rollback(ledger_path, *, source=None) -> dict:
    """Initiate a rollback through ``consumer_8f73b84c99a6`` and retain it.

    The only entry point allowed to create the ledger (initial retention).
    An existing ledger that is corrupt fails closed with ``missing_receipt``;
    an existing intact receipt makes this a duplicate and is rejected.
    """
    return ReceiptRetentionLedger(ledger_path).record(_consume_view(source))


def readback_after_restart(ledger_path) -> dict:
    """Read back the retained receipt after a process restart; fail closed."""
    return ReceiptRetentionLedger(ledger_path).readback()


def replay_after_restart(ledger_path, *, source=None) -> dict:
    """Duplicate restart replay path: requires an intact retained receipt.

    A missing or truncated retained receipt fails closed with
    ``missing_receipt`` and is never synthesized; replaying the retained
    rollback id is rejected with ``duplicate_rollback`` without increasing
    the retained receipt count.
    """
    ledger = ReceiptRetentionLedger(ledger_path)
    ledger.require_retained()
    return ledger.record(_consume_view(source))


__all__ = [
    "SCHEMA",
    "RECEIPT_SCHEMA",
    "SOURCE_REFS",
    "REASON_MISSING_RECEIPT",
    "REASON_DUPLICATE_ROLLBACK",
    "REASON_INVALID_VIEW",
    "STATUS_RETAINED",
    "CONSUMER_ADAPTER",
    "Refusal",
    "canonical",
    "receipt_digest",
    "ReceiptRetentionLedger",
    "initiate_rollback",
    "readback_after_restart",
    "replay_after_restart",
]
