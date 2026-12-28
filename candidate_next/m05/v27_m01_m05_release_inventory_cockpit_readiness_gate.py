"""M05 cockpit readiness gate for the M01 release inventory (PRODUCT:F01, PRODUCT:F05).

The M05 cockpit caller *reads* the ``jarvis.release_inventory/1`` schema
produced by ``candidate_next/m01/release_inventory.py`` and decides whether a
conversation turn may proceed:

* **Connected journey** -- the validated inventory digest is recorded in the
  cockpit turn receipt under ``release_inventory_sha256`` (alongside the
  existing ``conversation`` / ``request`` / ``*_sha256`` fields used by
  ``deploy/conversation/chat.py``) and the *same* digest is replayed from the
  persisted receipt after a restart.
* **Fail closed** -- a missing, malformed, mismatched or stale inventory digest
  blocks the turn with an *explicit* abstention (``abstention['explicit']`` is
  ``True``, ``silent_pass`` is ``False``); there is no silent pass.
* **Negative evidence cannot be waived** -- ``waive_negative`` never upgrades a
  decision to PROCEED. Stale inventory fails closed with a measurable
  regression record against the current candidate (:func:`stale_regression`).

The gate is a pure function of its inputs: stdlib only, deterministic, no
network, no filesystem access, no production mutation, no secrets. DEV
candidate only -- not product qualification and not a native/iPhone claim.
References: PRODUCT:F01, PRODUCT:F05.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

SCHEMA = "jarvis.release_inventory/1"

# Cockpit turn receipt keys (additive to the chat.py turn receipt).
RECEIPT_DIGEST_KEY = "release_inventory_sha256"
RECEIPT_SCHEMA_KEY = "release_inventory_schema"
RECEIPT_SOURCE_VERSION_KEY = "release_inventory_source_version"

CONTAINMENT_PACKAGE = "package-contained"
CONTAINMENT_EXTERNAL = "external-ref"
CONTAINMENT_VALUES = (CONTAINMENT_PACKAGE, CONTAINMENT_EXTERNAL)

# Exact top-level / per-file keys emitted by candidate_next/m01/release_inventory.build_inventory.
_INVENTORY_KEYS = frozenset(
    {
        "schema",
        "source_version",
        "files",
        "package_contained",
        "external_refs",
        "counts",
        "total_bytes",
        "inventory_sha256",
    }
)
_FILE_KEYS = frozenset({"path", "sha256", "size", "source_version", "containment"})

# Stable rejection reasons.
REASON_INVALID_INVENTORY = "INVALID_INVENTORY"
REASON_UNEXPECTED_FIELDS = "UNEXPECTED_FIELDS"
REASON_UNSUPPORTED_SCHEMA = "UNSUPPORTED_SCHEMA"
REASON_MISSING_DIGEST = "MISSING_DIGEST"
REASON_INCONSISTENT_DIGEST = "INCONSISTENT_DIGEST"
REASON_DIGEST_MISMATCH = "DIGEST_MISMATCH"
REASON_INVALID_ENTRY = "INVALID_ENTRY"
REASON_MISSING_PATH = "MISSING_PATH"
REASON_INVALID_PATH = "INVALID_PATH"
REASON_DUPLICATE_PATH = "DUPLICATE_PATH"
REASON_UNORDERED_FILES = "UNORDERED_FILES"
REASON_INVALID_COUNTS = "INVALID_COUNTS"
REASON_EMPTY_INVENTORY = "EMPTY_INVENTORY"
REASON_STALE_INVENTORY = "STALE_INVENTORY"
REASON_INVALID_CANDIDATE_DIGEST = "INVALID_CANDIDATE_DIGEST"
REASON_MISSING_RECEIPT_DIGEST = "MISSING_RECEIPT_DIGEST"
REASON_RECEIPT_DIGEST_MISMATCH = "RECEIPT_DIGEST_MISMATCH"
REASON_INVALID_RECEIPT = "INVALID_RECEIPT"
REASON_NEGATIVE_EVIDENCE_NOT_WAIVABLE = "NEGATIVE_EVIDENCE_NOT_WAIVABLE"

_HEX64_LOWER = re.compile(r"[0-9a-f]{64}\Z")
_HEX64_ANY = re.compile(r"[0-9a-fA-F]{64}\Z")
_ABSOLUTE = re.compile(r"^(?:/|[A-Za-z]:)")


class CockpitReadinessError(RuntimeError):
    """Typed refusal with a stable ``reason`` for a rejected cockpit input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and _HEX64_ANY.match(value) is not None


def inventory_payload(inventory: Mapping) -> dict:
    """The exact canonical projection the inventory hash covers."""
    return {
        "schema": inventory.get("schema"),
        "source_version": inventory.get("source_version"),
        "files": list(inventory.get("files") or []),
    }


def inventory_digest(inventory: Mapping) -> str:
    """Exact, deterministic inventory hash (same semantics as M01 inventory_hash)."""
    return digest(canonical(inventory_payload(inventory)).encode("utf-8"))


def _normalize_stored_path(raw: Any, where: str) -> str:
    """Validate a *stored* path: it must already be M01-normalized and relative."""
    if raw is None:
        raise CockpitReadinessError(REASON_MISSING_PATH, f"{where} has no path")
    if not isinstance(raw, str):
        raise CockpitReadinessError(REASON_MISSING_PATH, f"{where} path must be a string, got {type(raw).__name__}")
    if _ABSOLUTE.match(raw):
        raise CockpitReadinessError(REASON_INVALID_PATH, f"{where} absolute path refused: {raw!r}")
    parts: list[str] = []
    for segment in raw.replace("\\", "/").split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            raise CockpitReadinessError(REASON_INVALID_PATH, f"{where} traversal refused: {raw!r}")
        parts.append(segment)
    normalized = "/".join(parts)
    if not normalized:
        raise CockpitReadinessError(REASON_MISSING_PATH, f"{where} path normalizes to empty: {raw!r}")
    if normalized != raw:
        raise CockpitReadinessError(REASON_INVALID_PATH, f"{where} stored path is not normalized: {raw!r}")
    return normalized


def _check_file_entry(entry: Any, where: str) -> dict:
    if not isinstance(entry, Mapping):
        raise CockpitReadinessError(REASON_INVALID_ENTRY, f"{where} must be a mapping")
    extra = set(entry) - _FILE_KEYS
    if extra:
        raise CockpitReadinessError(REASON_UNEXPECTED_FIELDS, f"{where} has unexpected fields: {sorted(extra)}")
    missing = _FILE_KEYS - set(entry)
    if missing:
        raise CockpitReadinessError(REASON_INVALID_ENTRY, f"{where} is missing fields: {sorted(missing)}")

    path = _normalize_stored_path(entry.get("path"), where)
    sha = entry.get("sha256")
    if not isinstance(sha, str) or _HEX64_LOWER.match(sha) is None:
        raise CockpitReadinessError(
            REASON_INCONSISTENT_DIGEST, f"{where} sha256 is not a lowercase sha256 hex digest: {sha!r}"
        )
    size = entry.get("size")
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise CockpitReadinessError(REASON_INVALID_ENTRY, f"{where} size must be an int >= 0, got {size!r}")
    source_version = entry.get("source_version")
    if not isinstance(source_version, str) or source_version.strip() == "":
        raise CockpitReadinessError(REASON_INVALID_ENTRY, f"{where} missing source_version")
    containment = entry.get("containment")
    if containment not in CONTAINMENT_VALUES:
        raise CockpitReadinessError(
            REASON_INVALID_ENTRY,
            f"{where} containment must be one of {list(CONTAINMENT_VALUES)}, got {containment!r}",
        )
    return {
        "path": path,
        "sha256": sha,
        "size": size,
        "source_version": source_version,
        "containment": containment,
    }


def read_release_inventory(inventory: Any) -> dict:
    """Read and validate a ``jarvis.release_inventory/1`` inventory.

    Returns a normalized copy (``schema``, ``source_version``, ``files``,
    ``package_contained``, ``external_refs``, ``counts``, ``total_bytes``,
    ``inventory_sha256``). Raises :class:`CockpitReadinessError` on a missing,
    malformed, mismatched or empty inventory -- the gate fails closed, it never
    passes an unverified inventory.
    """
    if not isinstance(inventory, Mapping):
        raise CockpitReadinessError(
            REASON_INVALID_INVENTORY, f"release inventory must be a mapping, got {type(inventory).__name__}"
        )
    extra = set(inventory) - _INVENTORY_KEYS
    if extra:
        raise CockpitReadinessError(REASON_UNEXPECTED_FIELDS, f"inventory has unexpected fields: {sorted(extra)}")

    if inventory.get("schema") != SCHEMA:
        raise CockpitReadinessError(
            REASON_UNSUPPORTED_SCHEMA, f"expected schema {SCHEMA!r}, got {inventory.get('schema')!r}"
        )

    files = inventory.get("files")
    if not isinstance(files, (list, tuple)):
        raise CockpitReadinessError(REASON_INVALID_ENTRY, "inventory files must be a list")

    source_version = inventory.get("source_version")
    if not isinstance(source_version, str) or source_version.strip() == "":
        raise CockpitReadinessError(REASON_INVALID_ENTRY, "inventory source_version is missing or empty")

    recorded = inventory.get("inventory_sha256")
    if recorded is None:
        raise CockpitReadinessError(REASON_MISSING_DIGEST, "inventory has no inventory_sha256 digest")
    if not isinstance(recorded, str) or _HEX64_LOWER.match(recorded) is None:
        raise CockpitReadinessError(
            REASON_INCONSISTENT_DIGEST, f"inventory_sha256 is not a lowercase sha256 hex digest: {recorded!r}"
        )

    normalized: list[dict] = []
    seen: dict[str, dict] = {}
    paths: list[str] = []
    for index, entry in enumerate(files):
        where = f"files[{index}]"
        record = _check_file_entry(entry, where)
        previous = seen.get(record["path"])
        if previous is not None:
            if previous != record:
                raise CockpitReadinessError(
                    REASON_INCONSISTENT_DIGEST, f"conflicting digest for duplicate path {record['path']}"
                )
            raise CockpitReadinessError(REASON_DUPLICATE_PATH, f"duplicate path {record['path']}")
        seen[record["path"]] = record
        paths.append(record["path"])
        normalized.append(record)

    if paths != sorted(paths):
        raise CockpitReadinessError(REASON_UNORDERED_FILES, "inventory files are not sorted by normalized path")

    computed = inventory_digest({"schema": SCHEMA, "source_version": source_version, "files": normalized})
    if computed != recorded:
        raise CockpitReadinessError(
            REASON_DIGEST_MISMATCH,
            f"inventory_sha256 {recorded} does not match the recomputed digest {computed}",
        )

    package = [r for r in normalized if r["containment"] == CONTAINMENT_PACKAGE]
    external = [r for r in normalized if r["containment"] == CONTAINMENT_EXTERNAL]
    counts = inventory.get("counts")
    if not isinstance(counts, Mapping):
        raise CockpitReadinessError(REASON_INVALID_COUNTS, f"counts must be a mapping, got {type(counts).__name__}")
    expected_counts = {
        "total": len(normalized),
        "package_contained": len(package),
        "external_refs": len(external),
    }
    for key, expected in expected_counts.items():
        value = counts.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value != expected:
            raise CockpitReadinessError(
                REASON_INVALID_COUNTS, f"counts[{key!r}] is {value!r}, expected {expected}"
            )
    total_bytes = sum(r["size"] for r in normalized)
    stored_bytes = inventory.get("total_bytes")
    if isinstance(stored_bytes, bool) or not isinstance(stored_bytes, int) or stored_bytes != total_bytes:
        raise CockpitReadinessError(
            REASON_INVALID_COUNTS, f"total_bytes is {stored_bytes!r}, expected {total_bytes}"
        )
    if inventory.get("package_contained") != package:
        raise CockpitReadinessError(REASON_INVALID_COUNTS, "package_contained view does not match files")
    if inventory.get("external_refs") != external:
        raise CockpitReadinessError(REASON_INVALID_COUNTS, "external_refs view does not match files")

    if not normalized:
        raise CockpitReadinessError(REASON_EMPTY_INVENTORY, "release inventory has no files")

    return {
        "schema": SCHEMA,
        "source_version": source_version,
        "files": normalized,
        "package_contained": package,
        "external_refs": external,
        "counts": dict(expected_counts),
        "total_bytes": total_bytes,
        "inventory_sha256": recorded,
    }


def stale_regression(inventory_sha256: str, current_candidate_sha256: str) -> dict:
    """Measureable regression record: recorded inventory digest vs current candidate."""
    recorded = inventory_sha256 if isinstance(inventory_sha256, str) else ""
    current = current_candidate_sha256 if isinstance(current_candidate_sha256, str) else ""
    equal = recorded != "" and recorded == current
    differing = sum(1 for a, b in zip(recorded, current) if a != b) + abs(len(recorded) - len(current))
    return {
        "kind": "RELEASE_INVENTORY_STALE",
        "inventory_sha256": recorded,
        "current_candidate_sha256": current,
        "equal": equal,
        "drift": "MATCH" if equal else "DRIFT",
        "differing_hex_chars": differing,
        "blocking": not equal,
    }


def record_release_inventory_digest(receipt: Any, inventory: Any) -> dict:
    """Record the validated inventory digest in a cockpit turn receipt.

    Returns a copy of ``receipt`` with ``release_inventory_sha256``,
    ``release_inventory_schema`` and ``release_inventory_source_version``
    added. Re-recording the same digest is idempotent; a conflicting digest
    already present in the receipt is refused (never silently overwritten).
    Raises :class:`CockpitReadinessError` on any invalid input.
    """
    validated = read_release_inventory(inventory)
    if not isinstance(receipt, Mapping):
        raise CockpitReadinessError(
            REASON_INVALID_RECEIPT, f"cockpit receipt must be a mapping, got {type(receipt).__name__}"
        )
    out = dict(receipt)
    existing = out.get(RECEIPT_DIGEST_KEY)
    if existing is not None and existing != validated["inventory_sha256"]:
        raise CockpitReadinessError(
            REASON_RECEIPT_DIGEST_MISMATCH,
            f"receipt already records {existing!r}, inventory is {validated['inventory_sha256']}",
        )
    out[RECEIPT_DIGEST_KEY] = validated["inventory_sha256"]
    out[RECEIPT_SCHEMA_KEY] = validated["schema"]
    out[RECEIPT_SOURCE_VERSION_KEY] = validated["source_version"]
    return out


def _abstention(reason: str, detail: str) -> dict:
    return {"reason": reason, "detail": detail, "explicit": True, "silent_pass": False}


def _block(reason: str, detail: str, *, read: Mapping | None = None, regression: dict | None = None,
           prior_replay: dict | None = None) -> dict:
    read = read or {}
    return {
        "decision": "BLOCK",
        "turn_blocked": True,
        "abstention": _abstention(reason, detail),
        "receipt": None,
        "inventory_sha256": read.get("inventory_sha256"),
        "schema": read.get("schema"),
        "source_version": read.get("source_version"),
        "regression": regression,
        "prior_replay": prior_replay,
    }


def _proceed(receipt: dict, read: Mapping, prior_replay: dict | None) -> dict:
    return {
        "decision": "PROCEED",
        "turn_blocked": False,
        "abstention": None,
        "receipt": receipt,
        "inventory_sha256": read["inventory_sha256"],
        "schema": read["schema"],
        "source_version": read["source_version"],
        "regression": None,
        "prior_replay": prior_replay,
    }


def replay_release_inventory_digest(receipt: Any, inventory: Any) -> dict:
    """Replay the release inventory digest recorded in a prior cockpit receipt.

    ``receipt`` may be a mapping or the canonical JSON persisted by the turn
    receipt (the restart path). Never raises: a missing, malformed or mismatched
    digest yields an explicit ``ABSTAIN`` decision -- never a silent pass.
    """
    if receipt is None:
        return {
            "decision": "ABSTAIN",
            "abstention": _abstention(REASON_MISSING_RECEIPT_DIGEST, "no prior cockpit receipt to replay"),
            "recorded": None,
            "current": None,
        }
    if isinstance(receipt, (str, bytes)):
        try:
            receipt = json.loads(receipt)
        except (ValueError, TypeError) as exc:
            return {
                "decision": "ABSTAIN",
                "abstention": _abstention(REASON_INVALID_RECEIPT, f"prior receipt is not valid JSON: {exc}"),
                "recorded": None,
                "current": None,
            }
    if not isinstance(receipt, Mapping):
        return {
            "decision": "ABSTAIN",
            "abstention": _abstention(
                REASON_INVALID_RECEIPT, f"prior receipt must be a mapping, got {type(receipt).__name__}"
            ),
            "recorded": None,
            "current": None,
        }
    if RECEIPT_DIGEST_KEY not in receipt:
        return {
            "decision": "ABSTAIN",
            "abstention": _abstention(
                REASON_MISSING_RECEIPT_DIGEST, f"prior receipt has no {RECEIPT_DIGEST_KEY}"
            ),
            "recorded": None,
            "current": None,
        }
    recorded = receipt[RECEIPT_DIGEST_KEY]
    if not isinstance(recorded, str) or _HEX64_LOWER.match(recorded) is None:
        return {
            "decision": "ABSTAIN",
            "abstention": _abstention(
                REASON_INVALID_RECEIPT, f"recorded digest is not a sha256 hex digest: {recorded!r}"
            ),
            "recorded": None,
            "current": None,
        }
    try:
        validated = read_release_inventory(inventory)
    except CockpitReadinessError as exc:
        return {
            "decision": "ABSTAIN",
            "abstention": _abstention(exc.reason, exc.detail),
            "recorded": recorded,
            "current": None,
        }
    current = validated["inventory_sha256"]
    if recorded != current:
        return {
            "decision": "ABSTAIN",
            "abstention": _abstention(
                REASON_RECEIPT_DIGEST_MISMATCH,
                f"receipt replays {recorded} but the current inventory is {current}",
            ),
            "recorded": recorded,
            "current": current,
        }
    return {"decision": "PROCEED", "abstention": None, "recorded": recorded, "current": current}


def cockpit_turn(
    inventory: Any,
    *,
    current_candidate_sha256: Any = None,
    prior_receipt: Any = None,
    base_receipt: Any = None,
    waive_negative: Any = False,
) -> dict:
    """Decide whether the M05 cockpit turn may proceed.

    Reads the release inventory schema, blocks the turn when the inventory
    digest is stale or missing, records the digest in the cockpit turn receipt
    and replays the same digest after restart via ``prior_receipt``.

    Never raises: every refusal is returned as ``decision == "BLOCK"`` with an
    explicit abstention (``abstention["explicit"] is True``) and
    ``receipt is None``. ``waive_negative`` never upgrades a decision; negative
    evidence cannot be waived.
    """
    if waive_negative:
        return _block(
            REASON_NEGATIVE_EVIDENCE_NOT_WAIVABLE,
            "waive_negative was requested but negative evidence cannot be waived; failing closed",
        )
    try:
        read = read_release_inventory(inventory)
    except CockpitReadinessError as exc:
        return _block(exc.reason, exc.detail)

    if current_candidate_sha256 is not None:
        if not _is_hex64(current_candidate_sha256):
            return _block(
                REASON_INVALID_CANDIDATE_DIGEST,
                f"current_candidate_sha256 is not a sha256 hex digest: {current_candidate_sha256!r}",
                read=read,
            )
        current = current_candidate_sha256.lower()
        if current != read["inventory_sha256"]:
            regression = stale_regression(read["inventory_sha256"], current)
            return _block(
                REASON_STALE_INVENTORY,
                f"release inventory {read['inventory_sha256']} is stale against current candidate {current}",
                read=read,
                regression=regression,
            )

    prior: dict | None = None
    if prior_receipt is not None:
        prior = replay_release_inventory_digest(prior_receipt, inventory)
        if prior["decision"] != "PROCEED":
            abstention = prior["abstention"]
            return _block(abstention["reason"], abstention["detail"], read=read, prior_replay=prior)

    if base_receipt is None:
        base_receipt = {}
    try:
        receipt = record_release_inventory_digest(base_receipt, inventory)
    except CockpitReadinessError as exc:
        return _block(exc.reason, exc.detail, read=read, prior_replay=prior)
    return _proceed(receipt, read, prior)


__all__ = [
    "SCHEMA",
    "RECEIPT_DIGEST_KEY",
    "RECEIPT_SCHEMA_KEY",
    "RECEIPT_SOURCE_VERSION_KEY",
    "CONTAINMENT_PACKAGE",
    "CONTAINMENT_EXTERNAL",
    "CONTAINMENT_VALUES",
    "REASON_INVALID_INVENTORY",
    "REASON_UNEXPECTED_FIELDS",
    "REASON_UNSUPPORTED_SCHEMA",
    "REASON_MISSING_DIGEST",
    "REASON_INCONSISTENT_DIGEST",
    "REASON_DIGEST_MISMATCH",
    "REASON_INVALID_ENTRY",
    "REASON_MISSING_PATH",
    "REASON_INVALID_PATH",
    "REASON_DUPLICATE_PATH",
    "REASON_UNORDERED_FILES",
    "REASON_INVALID_COUNTS",
    "REASON_EMPTY_INVENTORY",
    "REASON_STALE_INVENTORY",
    "REASON_INVALID_CANDIDATE_DIGEST",
    "REASON_MISSING_RECEIPT_DIGEST",
    "REASON_RECEIPT_DIGEST_MISMATCH",
    "REASON_INVALID_RECEIPT",
    "REASON_NEGATIVE_EVIDENCE_NOT_WAIVABLE",
    "CockpitReadinessError",
    "canonical",
    "digest",
    "inventory_payload",
    "inventory_digest",
    "read_release_inventory",
    "stale_regression",
    "record_release_inventory_digest",
    "replay_release_inventory_digest",
    "cockpit_turn",
]
