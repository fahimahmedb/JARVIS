"""M04 gate: bind M06 recette manifest digest into a validated release inventory."""
from __future__ import annotations
import pathlib, sys
from typing import Any, Mapping

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))
from release_inventory import (
    inventory_hash, canonical, digest as sha256_hex,
)

REASON_MISSING_DIGEST = "MISSING_M06_MANIFEST_DIGEST"
REASON_MISMATCH = "M06_MANIFEST_DIGEST_MISMATCH"
REASON_INVALID_FORMAT = "INVALID_M06_MANIFEST_DIGEST_FORMAT"
REASON_INVALID_INVENTORY = "INVALID_RELEASE_INVENTORY"

BOUND_SCHEMA = "m04-bound-inventory-v1"
_REQUIRED_INVENTORY_KEYS = frozenset({"schema", "source_version", "files", "inventory_sha256", "counts"})


class GateError(RuntimeError):
    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _validate_digest(value: Any) -> str:
    if value is None:
        raise GateError(REASON_MISSING_DIGEST, "M06 manifest digest is missing")
    if not isinstance(value, str):
        raise GateError(REASON_INVALID_FORMAT, f"digest must be str, got {type(value).__name__}")
    stripped = value.strip()
    if stripped == "":
        raise GateError(REASON_MISSING_DIGEST, "M06 manifest digest is empty (not defaulted)")
    if len(stripped) != 64:
        raise GateError(REASON_INVALID_FORMAT, f"digest must be 64 hex chars, got length {len(stripped)}")
    try:
        int(stripped, 16)
    except ValueError:
        raise GateError(REASON_INVALID_FORMAT, "digest contains non-hex characters")
    return stripped.lower()


def _validate_inventory(inventory: Any) -> None:
    if not isinstance(inventory, Mapping):
        raise GateError(REASON_INVALID_INVENTORY, f"inventory must be mapping, got {type(inventory).__name__}")
    missing = _REQUIRED_INVENTORY_KEYS - set(inventory.keys())
    if missing:
        raise GateError(REASON_INVALID_INVENTORY, f"inventory missing required keys: {sorted(missing)}")
    if not isinstance(inventory["files"], (list, tuple)):
        raise GateError(REASON_INVALID_INVENTORY, "inventory['files'] must be a list")
    actual_hash = inventory_hash(inventory)
    declared = inventory["inventory_sha256"]
    if actual_hash != declared:
        raise GateError(REASON_INVALID_INVENTORY,
                        f"inventory hash mismatch: declared={declared} computed={actual_hash}")


def bound_inventory_hash(inventory_sha256: str, m06_digest: str) -> str:
    """Deterministic hash that binds the M06 manifest digest to the inventory."""
    payload = {
        "schema": BOUND_SCHEMA,
        "inventory_sha256": inventory_sha256,
        "m06_recette_manifest_digest": m06_digest,
    }
    return sha256_hex(canonical(payload).encode("utf-8"))


def gate_accept(m04_inventory: Mapping[str, Any], m06_expected_digest: Any) -> dict:
    """Validate release inventory, bind M06 digest, return accepted record."""
    _validate_inventory(m04_inventory)
    validated = _validate_digest(m06_expected_digest)
    existing = m04_inventory.get("m06_recette_manifest_digest")
    if existing is not None:
        existing_lower = str(existing).strip().lower()
        if existing_lower and existing_lower != validated:
            raise GateError(REASON_MISMATCH, f"expected {existing_lower} got {validated}")
    result = dict(m04_inventory)
    result["m06_recette_manifest_digest"] = validated
    result["gate_status"] = "ACCEPTED"
    result["bound_inventory_hash"] = bound_inventory_hash(m04_inventory["inventory_sha256"], validated)
    return result
