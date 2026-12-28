"""M01 consumer rollback checksum quarantine gate — wired to consumer_8f73b84c99a6."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from consumer_8f73b84c99a6 import Refusal, sha256_text, consume, readback, ReceiptSource

_JOURNAL_KEY = b"m01_quarantine_v1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def journal_hmac(payload_obj: dict) -> str:
    clean = {k: v for k, v in payload_obj.items() if k != "_hmac"}
    payload = json.dumps(clean, sort_keys=True)
    return hmac.new(_JOURNAL_KEY, payload.encode(), hashlib.sha256).hexdigest()


def _verify_hmac(stored: str, payload_obj: dict) -> bool:
    return hmac.compare_digest(stored, journal_hmac(payload_obj))


class QuarantineGate:
    def __init__(self, journal_path: pathlib.Path | None = None) -> None:
        self._journal_path = journal_path
        self._quarantine: dict[str, dict] = {}
        self._receipts: dict[str, dict] = {}
        self._quarantine_count: int = 0
        if journal_path and journal_path.exists():
            self._load_journal()

    def _load_journal(self) -> None:
        try:
            raw = self._journal_path.read_text()
        except OSError as exc:
            raise Refusal("journal_unreadable", str(exc)) from exc
        try:
            outer = json.loads(raw)
        except (json.JSONDecodeError, ValueError) as exc:
            raise Refusal("journal_corrupt", str(exc)) from exc
        if not isinstance(outer, dict):
            raise Refusal("journal_corrupt", "journal root must be an object")
        hmac_stored = outer.get("_hmac")
        if not hmac_stored or not _verify_hmac(hmac_stored, outer):
            raise Refusal("journal_unauthenticated", "journal HMAC mismatch")
        for key in ("quarantine_count", "quarantine", "receipts"):
            if key not in outer:
                raise Refusal("journal_corrupt", f"{key} field missing")
        self._quarantine_count = outer["quarantine_count"]
        try:
            for rid, e in outer["quarantine"].items():
                self._quarantine[rid] = {
                    "original_bytes": base64.b64decode(e["original_b64"]),
                    "actual_sha256": e["actual_sha256"],
                    "expected_sha256": e["expected_sha256"],
                    "status": e["status"]}
        except (KeyError, TypeError, ValueError) as exc:
            raise Refusal("journal_corrupt", f"malformed quarantine entry: {exc}") from exc
        self._receipts = dict(outer["receipts"])

    def _save_journal(self) -> None:
        if not self._journal_path:
            return
        data = {"quarantine_count": self._quarantine_count,
                "quarantine": {rid: {"original_b64": base64.b64encode(e["original_bytes"]).decode(),
                                     "actual_sha256": e["actual_sha256"],
                                     "expected_sha256": e["expected_sha256"],
                                     "status": e["status"]} for rid, e in self._quarantine.items()},
                "receipts": self._receipts}
        data["_hmac"] = journal_hmac(data)
        tmp = self._journal_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, sort_keys=True))
        os.replace(str(tmp), str(self._journal_path))

    @property
    def quarantine_count(self) -> int:
        return self._quarantine_count

    @property
    def quarantined(self) -> dict:
        return {k: dict(v) for k, v in self._quarantine.items()}

    @property
    def receipt_count(self) -> int:
        return len(self._receipts)

    def rollback(self, rollback_id: str, evidence_bytes: bytes, expected_checksum: str) -> dict:
        if rollback_id in self._quarantine:
            existing = self._quarantine[rollback_id]
            if sha256_bytes(evidence_bytes) == existing["actual_sha256"]:
                raise Refusal("duplicate_quarantine", f"{rollback_id!r} already quarantined")
            raise Refusal("duplicate_quarantine", f"{rollback_id!r} already quarantined; evidence differs")
        actual = sha256_bytes(evidence_bytes)
        if actual != expected_checksum:
            self._quarantine[rollback_id] = {
                "original_bytes": evidence_bytes, "actual_sha256": actual,
                "expected_sha256": expected_checksum, "status": "QUARANTINED"}
            self._quarantine_count += 1
            receipt = {"rollback_id": rollback_id, "actual_sha256": actual,
                       "expected_sha256": expected_checksum, "status": "QUARANTINED"}
            self._receipts[rollback_id] = receipt
            self._save_journal()
            return receipt
        return {"rollback_id": rollback_id, "actual_sha256": actual,
                "expected_sha256": expected_checksum, "status": "PASSED"}

    def restart_replay(self, rollback_id: str) -> dict:
        if rollback_id not in self._quarantine:
            raise Refusal("replay_not_found", f"no entry for {rollback_id!r}")
        entry = self._quarantine[rollback_id]
        if sha256_bytes(entry["original_bytes"]) != entry["actual_sha256"]:
            raise Refusal("evidence_corrupted", "retained bytes fail integrity check")
        if rollback_id not in self._receipts:
            raise Refusal("evidence_corrupted", "receipt record missing from journal")
        return self._receipts[rollback_id]


def gate_rollback(journal_path: pathlib.Path, rollback_id: str,
                  evidence_bytes: bytes, expected_checksum: str) -> dict:
    """Wire point: called by consumer rollback flow via consumer_8f73b84c99a6.consume."""
    gate = QuarantineGate(journal_path)
    return gate.rollback(rollback_id, evidence_bytes, expected_checksum)


def consumer_rollback_readback(journal_path: pathlib.Path, rollback_id: str,
                               evidence_bytes: bytes, expected_checksum: str) -> str:
    """Integrated idempotent readback through consumer's readback.

    First call applies the gate (quarantines checksum-mismatched evidence).
    Subsequent calls with the same rollback_id and identical evidence return
    the retained receipt without incrementing the quarantine count or
    emitting a second receipt. Differing evidence is rejected.
    """
    gate = QuarantineGate(journal_path)
    if rollback_id in gate._quarantine:
        entry = gate._quarantine[rollback_id]
        if sha256_bytes(evidence_bytes) != entry["actual_sha256"]:
            raise Refusal("duplicate_quarantine",
                          f"{rollback_id!r} already quarantined; evidence differs")
        result = gate.restart_replay(rollback_id)
    else:
        result = gate.rollback(rollback_id, evidence_bytes, expected_checksum)
    return readback(result)
