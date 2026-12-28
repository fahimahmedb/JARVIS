"""M04 crash-idempotent file-accept receipt gate to M06 digest readback after restart.

Sequence covered (PRODUCT:F02, isolated DEV component):

1. M04 emits an acceptance receipt for a submitted file.  The receipt carries a
   stable ``digest`` (sha256 over its canonical fields) and a ``receipt_id``
   derived from the M04 receipt identity (emitter + file_id + file_sha256).
   Replaying the same acceptance after a crash returns the *same* receipt:
   ``emission_count`` stays one and the first digest is never rewritten.
2. A handoff record binds the receipt identity for M06:
   :func:`bind_handoff` fixes what the current candidate lacked — the M06
   readback must be bound to the M04 receipt identity.
3. A simulated crash between M04 emission and M06 readback is modelled by
   :func:`run_restart_sequence`: pre-crash emission, crash (local handle lost,
   gate state survives), idempotent replay, then M06 digest readback.  The
   sequence fails with ``RECEIPT_IDENTITY_UNBOUND`` while the reader is the
   current candidate (``binds_receipt_identity`` is false), and passes once the
   handoff fix is in place, reading the same receipt digest exactly once.
4. Negative paths are fail-closed: a receipt mutated between emission and
   readback is rejected with the stable ``DIGEST_MISMATCH`` reason; a duplicate
   restart replay emits no second receipt; readback of a forged, truncated or
   foreign handoff is rejected with stable reasons.

Stdlib only, in-memory, no network/filesystem/production mutation, no secrets.
"""

from __future__ import annotations

import hashlib
import json
import re

RECEIPT_SCHEMA = "jarvis.m04.file-accept-receipt.v1"
HANDOFF_SCHEMA = "jarvis.m04-m06.receipt-handoff.v1"
READBACK_SCHEMA = "jarvis.m06.receipt-digest-readback.v1"

EMITTER_M04 = "M04"

REASON_MISSING_RECEIPT = "MISSING_RECEIPT"
REASON_MALFORMED_RECEIPT = "MALFORMED_RECEIPT"
REASON_DIGEST_MISMATCH = "DIGEST_MISMATCH"
REASON_RECEIPT_IDENTITY_UNBOUND = "RECEIPT_IDENTITY_UNBOUND"
REASON_HANDOFF_MISMATCH = "HANDOFF_MISMATCH"

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_RECEIPT_FIELDS = frozenset({
    "schema", "receipt_id", "emitter", "file_id", "file_sha256", "status",
    "digest",
})
_HANDOFF_FIELDS = frozenset({
    "schema", "receipt_id", "emitter", "file_id", "bound",
})
_STATUS_ACCEPTED = "ACCEPTED"
_MAX_FILE_ID = 256


class ReceiptError(Exception):
    """Fail-closed rejection carrying a stable reason code."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason + (": " + detail if detail else ""))
        self.reason = reason
        self.detail = detail


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive_receipt_id(file_id: str, file_sha256: str) -> str:
    """M04 receipt identity: derived only from emitter, file and content."""
    material = "\x1f".join((EMITTER_M04, file_id, file_sha256))
    return _sha256_hex(b"M04-identity\x00" + material.encode("utf-8"))[:16]


def _digest_fields(receipt: dict) -> dict:
    return {key: receipt[key] for key in sorted(_RECEIPT_FIELDS - {"digest"})}


def receipt_digest(receipt: dict) -> str:
    """Stable digest over every non-digest receipt field."""
    return _sha256_hex(_canonical(_digest_fields(receipt)).encode("utf-8"))


def _validate_file_inputs(file_id: str, file_sha256: str) -> None:
    if type(file_id) is not str or not file_id or len(file_id) > _MAX_FILE_ID:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "file_id")
    if type(file_sha256) is not str or not _SHA256.fullmatch(file_sha256):
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "file_sha256")


class M04ReceiptGate:
    """Crash-idempotent M04 acceptance receipt emitter.

    State survives a simulated crash; replaying an acceptance returns the
    identical receipt without emitting again or altering the first digest.
    """

    def __init__(self):
        self._receipts = {}
        self._emission_count = 0

    @property
    def emission_count(self) -> int:
        return self._emission_count

    @property
    def emitted_receipts(self) -> list:
        return list(self._receipts.values())

    def emit(self, file_id: str, file_sha256: str) -> dict:
        _validate_file_inputs(file_id, file_sha256)
        existing = self._receipts.get(file_id)
        if existing is not None:
            if existing["file_sha256"] != file_sha256:
                raise ReceiptError(
                    REASON_DIGEST_MISMATCH,
                    "acceptance replay for %s carries a different file digest"
                    % file_id,
                )
            return dict(existing)
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "receipt_id": derive_receipt_id(file_id, file_sha256),
            "emitter": EMITTER_M04,
            "file_id": file_id,
            "file_sha256": file_sha256,
            "status": _STATUS_ACCEPTED,
        }
        receipt["digest"] = receipt_digest(receipt)
        self._receipts[file_id] = dict(receipt)
        self._emission_count += 1
        return dict(receipt)


def bind_handoff(receipt: dict) -> dict:
    """Handoff fix: bind the M06 readback side to the M04 receipt identity."""
    if type(receipt) is not dict:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "receipt is not a mapping")
    for field in ("receipt_id", "emitter", "file_id"):
        if field not in receipt:
            raise ReceiptError(REASON_MALFORMED_RECEIPT, "receipt." + field)
    if receipt.get("emitter") != EMITTER_M04:
        raise ReceiptError(REASON_HANDOFF_MISMATCH, "emitter")
    return {
        "schema": HANDOFF_SCHEMA,
        "receipt_id": receipt["receipt_id"],
        "emitter": receipt["emitter"],
        "file_id": receipt["file_id"],
        "bound": True,
    }


def _verify_receipt(receipt) -> dict:
    """Fail-closed structural + digest verification of an M04 receipt."""
    if receipt is None:
        raise ReceiptError(REASON_MISSING_RECEIPT)
    if type(receipt) is not dict:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "receipt is not a mapping")
    if set(receipt) != _RECEIPT_FIELDS:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "field set")
    if receipt["schema"] != RECEIPT_SCHEMA:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "schema")
    if receipt["emitter"] != EMITTER_M04:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "emitter")
    if receipt["status"] != _STATUS_ACCEPTED:
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "status")
    if (type(receipt["file_sha256"]) is not str
            or not _SHA256.fullmatch(receipt["file_sha256"])):
        raise ReceiptError(REASON_MALFORMED_RECEIPT, "file_sha256")
    expected = receipt_digest(receipt)
    if expected != receipt["digest"]:
        raise ReceiptError(
            REASON_DIGEST_MISMATCH,
            "expected %s, found %s" % (expected, receipt["digest"]),
        )
    if derive_receipt_id(receipt["file_id"],
                         receipt["file_sha256"]) != receipt["receipt_id"]:
        raise ReceiptError(REASON_DIGEST_MISMATCH, "receipt_id vs content")
    return dict(receipt)


class M06DigestReadback:
    """M06 readback of an M04 acceptance receipt.

    ``bind_receipt_identity`` is the handoff fix: when true (fixed reader) the
    readback only proceeds with a handoff record bound to the M04 receipt
    identity.  When false (current candidate) the reader never binds, and the
    combined restart gate refuses it.
    """

    def __init__(self, bind_receipt_identity: bool = True):
        self.binds_receipt_identity = bool(bind_receipt_identity)
        self._confirmations = {}
        self.readback_calls = 0

    @property
    def confirmed_receipts(self) -> list:
        return list(self._confirmations.values())

    @property
    def confirmed_count(self) -> int:
        return len(self._confirmations)

    def readback(self, receipt, handoff=None) -> dict:
        verified = _verify_receipt(receipt)
        if self.binds_receipt_identity:
            if handoff is None:
                raise ReceiptError(REASON_RECEIPT_IDENTITY_UNBOUND,
                                   "no handoff bound to receipt identity")
            if type(handoff) is not dict or set(handoff) != _HANDOFF_FIELDS:
                raise ReceiptError(REASON_MALFORMED_RECEIPT, "handoff field set")
            if handoff["schema"] != HANDOFF_SCHEMA or handoff["bound"] is not True:
                raise ReceiptError(REASON_HANDOFF_MISMATCH, "handoff schema/bound")
            if (handoff["receipt_id"] != verified["receipt_id"]
                    or handoff["file_id"] != verified["file_id"]
                    or handoff["emitter"] != verified["emitter"]):
                raise ReceiptError(REASON_HANDOFF_MISMATCH,
                                   "handoff does not match receipt identity")
        self.readback_calls += 1
        record = self._confirmations.get(verified["receipt_id"])
        if record is None:
            record = {
                "schema": READBACK_SCHEMA,
                "receipt_id": verified["receipt_id"],
                "file_id": verified["file_id"],
                "digest": verified["digest"],
                "status": verified["status"],
            }
            self._confirmations[verified["receipt_id"]] = record
        return dict(record)


def run_restart_sequence(m04_gate: M04ReceiptGate, m06_reader: M06DigestReadback,
                         file_id: str, file_sha256: str) -> dict:
    """Combined M04 emission -> simulated crash -> M06 readback sequence.

    The current candidate fails because its M06 readback does not bind to the
    M04 receipt identity; with the handoff fix the sequence passes and the
    receipt digest is read back exactly once.
    """
    if not getattr(m06_reader, "binds_receipt_identity", False):
        raise ReceiptError(
            REASON_RECEIPT_IDENTITY_UNBOUND,
            "M06 readback does not bind to the M04 receipt identity",
        )
    # Pre-crash: M04 emits, handoff prepared.
    receipt = m04_gate.emit(file_id, file_sha256)
    handoff = bind_handoff(receipt)
    # Crash: the caller's local handle is lost; persisted gate state survives.
    del receipt
    # Restart: replay the acceptance; idempotent, same digest, no 2nd emission.
    receipt_after = m04_gate.emit(file_id, file_sha256)
    if receipt_after["digest"] != receipt_digest(receipt_after):
        raise ReceiptError(REASON_DIGEST_MISMATCH, "post-restart receipt changed")
    record = m06_reader.readback(receipt_after, handoff)
    return {
        "receipt_id": receipt_after["receipt_id"],
        "digest": receipt_after["digest"],
        "emission_count": m04_gate.emission_count,
        "readback": record,
        "confirmed_count": m06_reader.confirmed_count,
    }


if __name__ == "__main__":  # pragma: no cover - manual smoke only
    gate = M04ReceiptGate()
    reader = M06DigestReadback()
    result = run_restart_sequence(
        gate, reader, "mission.bin", _sha256_hex(b"mission bytes"))
    print(json.dumps(result, sort_keys=True, indent=2))
