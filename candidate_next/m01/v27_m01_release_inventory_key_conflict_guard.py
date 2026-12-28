"""M01 Release inventory idempotency key conflict guard.

Wired to release_inventory.canonical/digest/inventory_hash for payload
identity and to release_inventory.build_inventory for deep manifest validation.
"""
from __future__ import annotations
from typing import Any, Mapping

from candidate_next.m01.release_inventory import (
    canonical, digest, build_inventory, InventoryError,
)

STATUS_COMMITTED = "COMMITTED"
STATUS_IDEMPOTENT = "IDEMPOTENT"
STATUS_CONFLICT = "CONFLICT"
STATUS_ROLLED_BACK = "ROLLED_BACK"
STATUS_CRASHED = "CRASHED"

REASON_SCHEMA_INVALID = "SCHEMA_INVALID"
REASON_KEY_CONFLICT = "KEY_CONFLICT"
REASON_PENDING = "PENDING_TRANSACTION"
REASON_MANIFEST_INVALID = "MANIFEST_INVALID"

REQUIRED_FIELDS = frozenset({"schema", "source_version", "files"})
ALLOWED_FIELDS = frozenset({"schema", "source_version", "files"})


class ConflictGuardError(RuntimeError):
    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _payload_hash(payload: Mapping) -> str:
    return digest(canonical(dict(payload)).encode("utf-8"))


def _validate_payload(payload: Any) -> None:
    if not isinstance(payload, Mapping):
        raise ConflictGuardError(REASON_SCHEMA_INVALID, f"payload must be a mapping, got {type(payload).__name__}")
    # Deep serialization check first: catches inf, nan, non-serializable nested objects
    try:
        canonical(dict(payload))
    except (TypeError, ValueError) as exc:
        raise ConflictGuardError(REASON_SCHEMA_INVALID, f"non-serializable payload: {exc}")
    missing = REQUIRED_FIELDS - set(payload.keys())
    if missing:
        raise ConflictGuardError(REASON_SCHEMA_INVALID, f"missing required fields: {sorted(missing)}")
    unknown = set(payload.keys()) - ALLOWED_FIELDS
    if unknown:
        raise ConflictGuardError(REASON_SCHEMA_INVALID, f"unknown fields: {sorted(unknown)}")
    if not isinstance(payload.get("schema"), str) or not payload["schema"]:
        raise ConflictGuardError(REASON_SCHEMA_INVALID, "schema must be non-empty string")
    if not isinstance(payload.get("source_version"), str) or not payload["source_version"]:
        raise ConflictGuardError(REASON_SCHEMA_INVALID, "source_version must be non-empty string")
    if not isinstance(payload.get("files"), (list, tuple)):
        raise ConflictGuardError(REASON_SCHEMA_INVALID, "files must be a list")
    # Deep manifest validation via build_inventory
    try:
        build_inventory(payload)
    except InventoryError as exc:
        raise ConflictGuardError(REASON_MANIFEST_INVALID, str(exc))


def initial_state() -> dict:
    return {"committed": {}, "pending": None}


def submit(state: dict, key: str, payload: Mapping, *, crash_at: str | None = None) -> dict:
    if not isinstance(key, str) or not key:
        raise ConflictGuardError(REASON_SCHEMA_INVALID, "key must be non-empty string")
    _validate_payload(payload)
    if state.get("pending") is not None:
        raise ConflictGuardError(REASON_PENDING, f"pending transaction for key {state['pending']['key']!r}")
    ph = _payload_hash(payload)
    existing = state["committed"].get(key)
    if existing is not None:
        if existing["payload_hash"] == ph:
            return {"status": STATUS_IDEMPOTENT, "state": state, "key": key, "payload_hash": ph, "changed": False}
        raise ConflictGuardError(REASON_KEY_CONFLICT, f"key {key!r} already committed with different payload")
    if crash_at == "after_reservation":
        state["pending"] = {"key": key, "payload_hash": ph, "payload": dict(payload)}
        return {"status": STATUS_CRASHED, "state": state, "key": key, "changed": True}
    state["committed"][key] = {"payload_hash": ph, "payload": dict(payload)}
    return {"status": STATUS_COMMITTED, "state": state, "key": key, "payload_hash": ph, "changed": True}


def recover(state: dict) -> dict:
    if state.get("pending") is None:
        return {"status": STATUS_IDEMPOTENT, "state": state, "changed": False}
    entry = state["pending"]
    key = entry["key"]
    if key not in state["committed"]:
        state["committed"][key] = {"payload_hash": entry["payload_hash"], "payload": entry["payload"]}
    state["pending"] = None
    return {"status": STATUS_COMMITTED, "state": state, "changed": True}


def rollback(state: dict) -> dict:
    had_pending = state.get("pending") is not None
    state["pending"] = None
    return {"status": STATUS_ROLLED_BACK, "state": state, "changed": had_pending}
