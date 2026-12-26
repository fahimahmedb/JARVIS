"""Read-only inventory of explicitly supplied synthetic authorized local files (DEV).

Scope: isolated DEV candidate only. ``build_inventory`` inventories *explicitly
supplied* descriptors of synthetic authorized regular files inside the
caller-provided temporary sandbox root, and nothing else.

- read-only: files are opened ``O_RDONLY`` (``O_NOFOLLOW`` when available) and
  never written; only digest, size, provenance and current rights are recorded,
  file content never leaves the read loop (no private data in the output);
- explicit supply only: no directory walk, no glob, no discovery. A descriptor
  naming a directory or a wildcard is refused, and files present in the sandbox
  but not listed stay out of the inventory (never scanned in);
- confined: absolute paths, ``..`` traversal, symlinks (any path component) and
  non-regular files are refused, and every target must resolve inside the
  provided root;
- identity checked: each descriptor binds to the sandbox root identity and
  declares the exact SHA-256 and byte size of its file. Unmatched identity or
  root, revoked authorization, missing files and ambiguous (duplicate)
  identities are refused fail-closed before any inventory is produced;
- current rights: the file mode observed at inventory time is recorded, and an
  expected mode may be declared and then enforced.

Output is a machine-readable *source inventory* (stable ordering, canonical
JSON, identity digest stable across rights changes, plus a full inventory
digest) consumed by the B79/D2 native loader. It is deliberately not another
document packet (B55/B120/B123) and performs no proposal replay (B132 stayed
proposal-only). No product qualification, no deployment, no external operation.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat

SCHEMA = "JARVIS-M04-AUTHORIZED-LOCAL-ASSET-INVENTORY/1"
KIND = "source_inventory"
DATA_CLASS = "synthetic"

REQUIRED_FIELDS = ("asset_id", "path", "root", "source", "revision", "coverage",
                   "sha256", "size", "authorization", "data_class")
OPTIONAL_FIELDS = ("rights",)
IDENTITY_FIELDS = ("asset_id", "path", "data_class", "sha256", "size",
                   "source", "revision", "coverage", "authorization")
ASSET_FIELDS = IDENTITY_FIELDS + ("rights",)
INVENTORY_FIELDS = ("kind", "schema", "root_id", "asset_count",
                    "identity_digest", "inventory_digest", "assets")

_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
_SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
_RIGHTS_RE = re.compile(r"0o([0-7]{3,4})\Z")
_WILDCARDS = ("*", "?", "[")
_CHUNK = 65536


class Refusal(Exception):
    """Fail-closed refusal carrying a stable machine code."""

    def __init__(self, code, detail=""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def canonical_json(value):
    """Deterministic serialization shared with downstream consumers."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def serialize(inventory):
    """Canonical JSON text of a source inventory (B79/D2 native input)."""
    return canonical_json(inventory)


def _text(value, field):
    if (not isinstance(value, str) or not value or len(value) > 256
            or "\x00" in value or "\n" in value or "\r" in value):
        raise Refusal("INVALID_DESCRIPTOR", f"{field} must be a short non-empty text")
    return value


def _clean_relative_path(value):
    path = _text(value, "path")
    if any(ch in path for ch in _WILDCARDS):
        raise Refusal("SCAN_REFUSED", f"{path}: wildcards are never expanded")
    if path.startswith("/"):
        raise Refusal("OUTSIDE_ROOT", f"{path}: absolute paths are refused")
    parts = path.split("/")
    if ".." in parts:
        raise Refusal("OUTSIDE_ROOT", f"{path}: parent traversal is refused")
    if any(part in ("", ".") for part in parts):
        raise Refusal("INVALID_DESCRIPTOR", f"{path}: path must name one clean relative file")
    return "/".join(parts)


def _mode_int(value, field):
    if isinstance(value, bool):
        raise Refusal("INVALID_DESCRIPTOR", f"{field}: booleans are not rights")
    if isinstance(value, int):
        if not 0 <= value <= 0o7777:
            raise Refusal("INVALID_DESCRIPTOR", f"{field}: mode out of range")
        return value
    if isinstance(value, str):
        match = _RIGHTS_RE.fullmatch(value)
        if match is not None:
            return int(match.group(1), 8)
    raise Refusal("INVALID_DESCRIPTOR", f"{field}: expected an int mode or '0o644' text")


def _rights_record(mode):
    return {
        "mode": f"0o{mode:04o}",
        "mode_int": mode,
        "user_readable": bool(mode & stat.S_IRUSR),
        "user_writable": bool(mode & stat.S_IWUSR),
        "user_executable": bool(mode & stat.S_IXUSR),
    }


def _coverage(value):
    if isinstance(value, str) or not isinstance(value, (list, tuple)) or not value:
        raise Refusal("INVALID_DESCRIPTOR", "coverage must be a non-empty list of short texts")
    if len(value) > 32:
        raise Refusal("INVALID_DESCRIPTOR", "coverage lists too many entries")
    return [_text(item, "coverage item") for item in value]


def _normalize_descriptor(raw, root_id, revoked):
    if not isinstance(raw, dict):
        raise Refusal("INVALID_DESCRIPTOR", "each descriptor must be a mapping")
    unknown = sorted(set(raw) - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS))
    if unknown:
        raise Refusal("INVALID_DESCRIPTOR", f"unexpected fields: {unknown}")
    missing = [field for field in REQUIRED_FIELDS if field not in raw]
    if missing:
        raise Refusal("INVALID_DESCRIPTOR", f"missing fields: {missing}")

    asset_id = _text(raw["asset_id"], "asset_id")
    if _ID_RE.fullmatch(asset_id) is None:
        raise Refusal("INVALID_DESCRIPTOR", "asset_id must match [A-Za-z0-9_.-]{1,64}")
    path = _clean_relative_path(raw["path"])

    if raw["root"] != root_id:
        raise Refusal("ROOT_MISMATCH",
                      f"descriptor root {raw['root']!r} does not match {root_id!r}")
    if raw["data_class"] != DATA_CLASS:
        raise Refusal("PRIVATE_DATA",
                      f"data_class {raw['data_class']!r}: only explicitly synthetic data is admitted")

    authorization = _text(raw["authorization"], "authorization")
    if authorization in revoked:
        raise Refusal("REVOKED", f"authorization {authorization} is revoked")

    digest = raw["sha256"]
    if not isinstance(digest, str) or _SHA_RE.fullmatch(digest) is None:
        raise Refusal("INVALID_DESCRIPTOR", "sha256 must be 64 lowercase hex characters")
    size = raw["size"]
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise Refusal("INVALID_DESCRIPTOR", "size must be a non-negative integer")

    record = {
        "asset_id": asset_id,
        "path": path,
        "data_class": DATA_CLASS,
        "sha256": digest,
        "size": size,
        "source": _text(raw["source"], "source"),
        "revision": _text(raw["revision"], "revision"),
        "coverage": _coverage(raw["coverage"]),
        "authorization": authorization,
    }
    record["expected_rights"] = (_mode_int(raw["rights"], "rights")
                                 if "rights" in raw else None)
    return record


def _observe(base, record):
    """Read one already-admitted regular file and build its inventory record."""
    parts = record["path"].split("/")
    current = base
    for index, part in enumerate(parts):
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
        except OSError as exc:
            raise Refusal("MISSING", f"{record['path']}: {exc}") from exc
        if stat.S_ISLNK(info.st_mode):
            raise Refusal("SYMLINK_REFUSED", f"{record['path']}: symlink component {part!r}")
        if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise Refusal("MISSING", f"{record['path']}: {part!r} is not a directory")
    if stat.S_ISDIR(info.st_mode):
        raise Refusal("SCAN_REFUSED", f"{record['path']}: directories are never scanned")
    if not stat.S_ISREG(info.st_mode):
        raise Refusal("NOT_REGULAR", f"{record['path']}: only regular files are inventoried")

    target = os.path.join(base, record["path"])
    resolved = os.path.realpath(target)
    if resolved != base and not resolved.startswith(base + os.sep):
        raise Refusal("OUTSIDE_ROOT", f"{record['path']}: resolves outside the sandbox root")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(target, flags)
    except OSError as exc:
        raise Refusal("MISSING", f"{record['path']}: {exc}") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise Refusal("NOT_REGULAR", f"{record['path']}: only regular files are inventoried")
        hasher = hashlib.sha256()
        count = 0
        while True:
            chunk = os.read(descriptor, _CHUNK)
            if not chunk:
                break
            hasher.update(chunk)
            count += len(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)

    observed = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    if observed != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise Refusal("IDENTITY_MISMATCH", f"{record['path']}: source changed during read")
    if hasher.hexdigest() != record["sha256"] or count != record["size"]:
        raise Refusal("IDENTITY_MISMATCH",
                      f"{record['path']}: observed digest/size does not match the declared identity")

    mode = stat.S_IMODE(before.st_mode)
    if record["expected_rights"] is not None and record["expected_rights"] != mode:
        raise Refusal("RIGHTS_MISMATCH",
                      f"{record['path']}: current rights {mode:#o} "
                      f"do not match the declared {record['expected_rights']:#o}")

    entry = {field: record[field] for field in IDENTITY_FIELDS}
    entry["rights"] = _rights_record(mode)
    return entry


def build_inventory(root, root_id, descriptors, revoked=()):
    """Return the source inventory of the explicitly supplied authorized assets.

    ``root`` is the caller-provided temporary sandbox root, ``root_id`` its
    identity as bound in every descriptor, ``descriptors`` the explicit list of
    synthetic authorized regular file descriptors, ``revoked`` the authorization
    references withdrawn since issuance. Refusals are fail-closed: one rejected
    descriptor means no inventory at all.
    """
    if not isinstance(root_id, str) or not root_id or len(root_id) > 128 \
            or "\n" in root_id or "\x00" in root_id:
        raise Refusal("INVALID_DESCRIPTOR", "root_id must be a short non-empty text")
    base = os.path.realpath(os.fspath(root))
    if not os.path.isdir(base):
        raise Refusal("ROOT_MISMATCH", "the provided sandbox root is not a directory")
    if isinstance(descriptors, (str, bytes, dict)) or descriptors is None:
        raise Refusal("INVALID_DESCRIPTOR", "descriptors must be an explicit sequence")
    if isinstance(revoked, (str, bytes)):
        raise Refusal("INVALID_DESCRIPTOR", "revoked must be a collection of authorization references")
    try:
        revoked = frozenset(revoked)
    except TypeError as exc:
        raise Refusal("INVALID_DESCRIPTOR", "revoked must be a collection") from exc

    records = []
    seen_ids = set()
    seen_paths = set()
    for raw in descriptors:
        record = _normalize_descriptor(raw, root_id, revoked)
        if record["asset_id"] in seen_ids:
            raise Refusal("AMBIGUOUS", f"asset_id {record['asset_id']!r} is supplied twice")
        if record["path"] in seen_paths:
            raise Refusal("AMBIGUOUS", f"path {record['path']!r} is supplied twice")
        seen_ids.add(record["asset_id"])
        seen_paths.add(record["path"])
        records.append(record)

    assets = [_observe(base, record) for record in records]
    assets.sort(key=lambda entry: entry["path"])
    identity = [{field: entry[field] for field in IDENTITY_FIELDS} for entry in assets]
    return {
        "kind": KIND,
        "schema": SCHEMA,
        "root_id": root_id,
        "asset_count": len(assets),
        "identity_digest": hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest(),
        "inventory_digest": hashlib.sha256(canonical_json(assets).encode("utf-8")).hexdigest(),
        "assets": assets,
    }
