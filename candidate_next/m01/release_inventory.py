"""F26 candidate release-inventory builder (M01) -- pure local, DEV candidate.

Builds a deterministic supply-chain inventory from a caller-provided synthetic
file-list manifest of *portable DEV artifacts*. Each artifact is bound as
**source + hash + version**: a normalized relative ``path``, its expected
``sha256`` digest, its ``size``, its ``source_version``, and whether it is
``external-ref`` or ``package-contained``.

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure function of its input. It never reads the packaged artifacts from disk,
  never installs anything and never touches a live system. The single optional
  filesystem write is an explicitly caller-designated scratch emission
  (:func:`emit_scratch`); nothing else reaches storage.
* Deterministic: output is stably ordered (by normalized relative path) and is
  bound to an exact output hash ``inventory_sha256`` computed over a canonical
  JSON projection (:func:`inventory_payload` / :func:`inventory_hash`). The hash
  is independent of the input ordering and uses the same canonical/SHA-256
  semantics as ``jarvis.core.canonical`` / ``jarvis.core.digest``.
* ``external-ref`` artifacts are kept explicitly separate from
  ``package-contained`` artifacts (two disjoint, sorted collections).
* Rejects ``duplicate`` and ``missing`` path and ``inconsistent`` digest (and,
  defensively, invalid/traversing path and invalid size) with a typed
  :class:`InventoryError` carrying a stable ``reason``.

Distinct from the M01 rollback planner (B29) and the R07 consumer ACK (B31):
this builder only *inventories* portable DEV artifacts (source + hash +
version). It plans no rollback and acknowledges no consumption; the handoff it
emits leaves ``consumer_ack`` PENDING and claims no GO.

References: PRODUCT:F25 (observability/recovery), PRODUCT:F26 (supply chain:
checksums, pinned versions), INT:INT03 (minimal sufficient deterministic
method). This is a DEV candidate only: not product-qualified and NOT iPhone /
native qualification.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

SCHEMA = "jarvis.release_inventory/1"
HANDOFF_SCHEMA = "jarvis.controller.handoff_receipts.v1"

CONTAINMENT_PACKAGE = "package-contained"
CONTAINMENT_EXTERNAL = "external-ref"
CONTAINMENT_VALUES = (CONTAINMENT_PACKAGE, CONTAINMENT_EXTERNAL)

SOURCE_REFS = ("PRODUCT:F25", "PRODUCT:F26", "INT:INT03")
SOURCE_MAP_ROWS = ("F25", "F26")
CONSUMERS = ("R07", "M06")
DEPENDENCY_PROOFS = (
    "B12-R07-ASSEMBLY",
    "B29-M01-ROLLBACK-CANDIDATE",
    "B31-R07-CONSUMER-ADAPTER",
)

# Stable rejection reasons. The first three map 1:1 to the mandate wording
# "reject duplicate/missing path and inconsistent digest".
REASON_MISSING_PATH = "MISSING_PATH"
REASON_INVALID_PATH = "INVALID_PATH"
REASON_DUPLICATE_PATH = "DUPLICATE_PATH"
REASON_INCONSISTENT_DIGEST = "INCONSISTENT_DIGEST"
REASON_INVALID_ENTRY = "INVALID_ENTRY"

_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")
_ABSOLUTE = re.compile(r"^(?:/|[A-Za-z]:)")

_CONTAINMENT_ALIASES = {
    "package-contained": CONTAINMENT_PACKAGE,
    "package_contained": CONTAINMENT_PACKAGE,
    "packagecontained": CONTAINMENT_PACKAGE,
    "package": CONTAINMENT_PACKAGE,
    "contained": CONTAINMENT_PACKAGE,
    "internal": CONTAINMENT_PACKAGE,
    "external-ref": CONTAINMENT_EXTERNAL,
    "external_ref": CONTAINMENT_EXTERNAL,
    "externalref": CONTAINMENT_EXTERNAL,
    "external": CONTAINMENT_EXTERNAL,
    "ref": CONTAINMENT_EXTERNAL,
}


class InventoryError(RuntimeError):
    """Typed refusal with a stable ``reason`` for a rejected manifest entry."""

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


def normalize_path(raw: Any) -> str:
    """Return the normalized relative path for ``raw``.

    Normalizes separators to ``/``, collapses ``//`` and ``.`` segments and
    drops trailing separators. Absolute paths and ``..`` traversal are refused
    (a file list carries relative, non-traversing paths only); an empty result
    is a missing path.
    """
    if raw is None:
        raise InventoryError(REASON_MISSING_PATH, "entry has no path")
    if not isinstance(raw, str):
        raise InventoryError(REASON_MISSING_PATH, f"path must be a string, got {type(raw).__name__}")
    raw = raw.replace("\\", "/").strip()
    if raw == "":
        raise InventoryError(REASON_MISSING_PATH, "path is empty")
    if _ABSOLUTE.match(raw):
        raise InventoryError(REASON_INVALID_PATH, f"absolute path refused: {raw!r}")
    parts: list[str] = []
    for segment in raw.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            raise InventoryError(REASON_INVALID_PATH, f"traversal refused: {raw!r}")
        parts.append(segment)
    if not parts:
        raise InventoryError(REASON_MISSING_PATH, f"path normalizes to empty: {raw!r}")
    return "/".join(parts)


def _normalize_digest(value: Any) -> str:
    if not isinstance(value, str) or not _HEX64.match(value):
        raise InventoryError(REASON_INCONSISTENT_DIGEST, f"digest is not a sha256 hex digest: {value!r}")
    return value.lower()


def _content_bytes(value: Any) -> bytes:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, str):
        return value.encode("utf-8")
    raise InventoryError(REASON_INVALID_ENTRY, f"content must be bytes or str, got {type(value).__name__}")


def _normalize_containment(entry: Mapping) -> str:
    if "containment" in entry:
        raw = entry["containment"]
    elif "external_ref" in entry:
        raw = CONTAINMENT_EXTERNAL if entry["external_ref"] else CONTAINMENT_PACKAGE
    elif "external" in entry:
        raw = CONTAINMENT_EXTERNAL if entry["external"] else CONTAINMENT_PACKAGE
    elif "kind" in entry:
        raw = entry["kind"]
    else:
        raise InventoryError(REASON_INVALID_ENTRY, "entry is missing an external-ref/package-contained marker")
    if isinstance(raw, str):
        mapped = _CONTAINMENT_ALIASES.get(raw.strip().lower())
        if mapped is not None:
            return mapped
    raise InventoryError(
        REASON_INVALID_ENTRY,
        f"containment must be one of {CONTAINMENT_VALUES}, got {raw!r}",
    )


def _normalize_size(entry: Mapping) -> int:
    size = entry.get("size")
    if isinstance(size, bool) or not isinstance(size, int):
        raise InventoryError(REASON_INVALID_ENTRY, f"size must be an int, got {size!r}")
    if size < 0:
        raise InventoryError(REASON_INVALID_ENTRY, f"size must be >= 0, got {size!r}")
    return size


def _normalize_source_version(entry: Mapping, default: str | None) -> str:
    value = entry.get("source_version", default)
    if not isinstance(value, str) or value.strip() == "":
        raise InventoryError(REASON_INVALID_ENTRY, "missing source_version")
    return value.strip()


def build_inventory(manifest: Mapping) -> dict:
    """Build a deterministic inventory from a caller-provided file-list manifest.

    ``manifest`` is an in-memory mapping::

        {
          "source_version": "<pinned source version>",     # required, non-empty
          "files": [
            {
              "path": "rel/path.ext",                      # required, relative
              "sha256": "<64 hex>",                        # required expected digest
              "size": 1234,                                # required, int >= 0
              "containment": "package-contained" | "external-ref",   # required
              "source_version": "<optional per-file override>",
              "content": b"..."                            # optional inline scratch bytes
            },
            ...
          ]
        }

    Raises :class:`InventoryError` for a missing/invalid path, a duplicate path
    or an inconsistent digest. Returns an inventory whose ``files`` are stably
    ordered by normalized path, with ``package_contained`` and ``external_refs``
    kept explicitly separate, and an exact ``inventory_sha256``.
    """
    if not isinstance(manifest, Mapping):
        raise InventoryError(REASON_INVALID_ENTRY, f"manifest must be a mapping, got {type(manifest).__name__}")
    source_version = _normalize_source_version(manifest, None)

    entries = manifest.get("files")
    if entries is None:
        entries = []
    if not isinstance(entries, (list, tuple)):
        raise InventoryError(REASON_INVALID_ENTRY, "manifest files must be a list")

    records: list[dict] = []
    seen: dict[str, dict] = {}
    for index, entry in enumerate(entries):
        where = f"files[{index}]"
        if not isinstance(entry, Mapping):
            raise InventoryError(REASON_INVALID_ENTRY, f"{where} must be a mapping")

        path = normalize_path(entry.get("path"))
        sha = _normalize_digest(entry.get("sha256", entry.get("digest")))
        size = _normalize_size(entry)
        file_version = _normalize_source_version(entry, source_version)
        containment = _normalize_containment(entry)

        if "content" in entry and entry["content"] is not None:
            content = _content_bytes(entry["content"])
            if digest(content) != sha:
                raise InventoryError(REASON_INCONSISTENT_DIGEST, f"{where} content does not match declared digest for {path}")
            if len(content) != size:
                raise InventoryError(REASON_INVALID_ENTRY, f"{where} content length {len(content)} != declared size {size} for {path}")

        record = {
            "path": path,
            "sha256": sha,
            "size": size,
            "source_version": file_version,
            "containment": containment,
        }
        previous = seen.get(path)
        if previous is not None:
            same = (
                previous["sha256"],
                previous["size"],
                previous["source_version"],
                previous["containment"],
            ) == (sha, size, file_version, containment)
            if not same:
                raise InventoryError(REASON_INCONSISTENT_DIGEST, f"conflicting digest/size for duplicate path {path}")
            raise InventoryError(REASON_DUPLICATE_PATH, f"duplicate path {path}")
        seen[path] = record
        records.append(record)

    ordered = sorted(records, key=lambda r: r["path"])
    package = [r for r in ordered if r["containment"] == CONTAINMENT_PACKAGE]
    external = [r for r in ordered if r["containment"] == CONTAINMENT_EXTERNAL]

    inventory = {
        "schema": SCHEMA,
        "source_version": source_version,
        "files": ordered,
        "package_contained": package,
        "external_refs": external,
        "counts": {
            "total": len(ordered),
            "package_contained": len(package),
            "external_refs": len(external),
        },
        "total_bytes": sum(r["size"] for r in ordered),
    }
    inventory["inventory_sha256"] = inventory_hash(inventory)
    return inventory


def inventory_payload(inventory: Mapping) -> dict:
    """The exact canonical projection that the output hash covers."""
    return {
        "schema": inventory["schema"],
        "source_version": inventory["source_version"],
        "files": list(inventory["files"]),
    }


def inventory_hash(inventory: Mapping) -> str:
    """Exact, deterministic output hash of an inventory (or its payload)."""
    return digest(canonical(inventory_payload(inventory)).encode("utf-8"))


def build_handoff(
    inventory: Mapping,
    *,
    role: str = "M01",
    task_id: str = "B40-M01-RELEASE-MANIFEST",
    consumers: tuple = CONSUMERS,
    dependency_status: Mapping | None = None,
    consumer_evidence: Mapping | None = None,
    base_sha: str | None = None,
) -> dict:
    """Emit a handoff record addressed to the R07/M06 consumers.

    Reports the inventory's exact hash and source version and honestly records
    that consumer evidence is **missing / PENDING** with **no GO** and no
    product qualification. This is a handoff *to* consumers -- it performs no
    consumer ACK (that is B31's concern) and no rollback planning (B29's).
    """
    deps = {}
    for dep in DEPENDENCY_PROOFS:
        status = (dependency_status or {}).get(dep, "MISSING")
        deps[dep] = status
    evidence = {}
    for consumer in consumers:
        evidence[consumer] = (consumer_evidence or {}).get(consumer, "MISSING")
    missing = [name for name, status in evidence.items() if status != "MATERIALIZED"]
    missing += [dep for dep, status in deps.items() if status != "MATERIALIZED"]

    return {
        "schema": HANDOFF_SCHEMA,
        "task_id": task_id,
        "role": role,
        "base_sha": base_sha,
        "consumers": list(consumers),
        "consumer_ack": "PENDING",
        "consumer_evidence": evidence,
        "dependencies": deps,
        "missing_consumer_evidence": missing,
        "source_refs": list(SOURCE_REFS),
        "source_map_rows": list(SOURCE_MAP_ROWS),
        "source_version": inventory["source_version"],
        "inventory_sha256": inventory["inventory_sha256"],
        "counts": dict(inventory["counts"]),
        "grant_usd": 0,
        "product_qualified": False,
        "qualified": False,
        "go": False,
        "scope_state": "DEV_CANDIDATE_ONLY_NOT_QUALIFIED",
        "state": "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED",
    }


def emit_scratch(inventory: Mapping, scratch_path) -> str:
    """Write the canonical inventory JSON to a caller-designated scratch file.

    This is the ONLY filesystem write in the module and it touches nothing but
    the exact ``scratch_path`` the caller supplies. Returns the SHA-256 of the
    bytes written. Never points at a live/package location.
    """
    payload = canonical(inventory_payload(inventory)).encode("utf-8")
    with open(scratch_path, "wb") as handle:
        handle.write(payload)
    return digest(payload)


__all__ = [
    "SCHEMA",
    "HANDOFF_SCHEMA",
    "CONTAINMENT_PACKAGE",
    "CONTAINMENT_EXTERNAL",
    "CONTAINMENT_VALUES",
    "SOURCE_REFS",
    "SOURCE_MAP_ROWS",
    "CONSUMERS",
    "DEPENDENCY_PROOFS",
    "InventoryError",
    "canonical",
    "digest",
    "normalize_path",
    "build_inventory",
    "inventory_payload",
    "inventory_hash",
    "build_handoff",
    "emit_scratch",
]
