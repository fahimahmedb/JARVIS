"""Revision-pinned file acceptance receipts with idempotent replay."""
import copy
import hashlib
import json

ACCEPTED = "accepted"
ABSTAINED = "abstained"
REJECTED = "rejected"


def _fingerprint(payload):
    """Return a canonical digest, or None for invalid/non-JSON payloads."""
    if not isinstance(payload, dict):
        return None
    try:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _receipt(receipt_id, revision, decision, reason, fingerprint=None):
    return {
        "receipt_id": receipt_id,
        "revision": revision,
        "decision": decision,
        "reason": reason,
        "fingerprint": fingerprint,
    }


class FileAcceptanceReplayGate:
    """Accept files once per revision and replay receipts without effects."""

    def __init__(self, journal=None, current_revision=0):
        self.journal = journal if journal is not None else {}
        self.journal.setdefault("receipts", {})
        self.journal.setdefault("side_effects", [])
        self.current_revision = current_revision

    @property
    def side_effects(self):
        return copy.deepcopy(self.journal["side_effects"])

    def submit(self, receipt_id, revision, payload, current_revision=None):
        current = self.current_revision if current_revision is None else current_revision
        if not isinstance(receipt_id, str) or not receipt_id:
            return _receipt(receipt_id, revision, ABSTAINED, "missing_receipt")
        if (not isinstance(revision, int) or isinstance(revision, bool)
                or revision < 0 or revision != current):
            return _receipt(receipt_id, revision, ABSTAINED, "stale_revision")
        if receipt_id in self.journal["receipts"]:
            return self.replay(receipt_id, revision, payload)
        fingerprint = _fingerprint(payload)
        if fingerprint is None:
            return _receipt(receipt_id, revision, REJECTED, "invalid_payload")
        receipt = _receipt(receipt_id, revision, ACCEPTED, "ok", fingerprint)
        self.journal["receipts"][receipt_id] = copy.deepcopy(receipt)
        self.journal["side_effects"].append(
            {"receipt_id": receipt_id, "revision": revision, "fingerprint": fingerprint}
        )
        return copy.deepcopy(receipt)

    def replay(self, receipt_id, revision, payload):
        stored = self.journal["receipts"].get(receipt_id)
        if stored is None:
            return _receipt(receipt_id, revision, ABSTAINED, "missing_receipt")
        if revision != stored["revision"]:
            return _receipt(receipt_id, revision, ABSTAINED, "stale_revision")
        fingerprint = _fingerprint(payload)
        if fingerprint != stored["fingerprint"]:
            return _receipt(receipt_id, revision, REJECTED, "payload_mismatch")
        return copy.deepcopy(stored)
