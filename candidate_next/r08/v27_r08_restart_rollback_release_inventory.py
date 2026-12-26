"""Crash-safe release-inventory snapshots for a caller-owned scratch store.

This R08 DEV candidate adds durability and restart checks around inventory
mappings such as those produced by ``candidate_next/m01/release_inventory.py``.
It uses the same canonical-JSON and SHA-256 conventions as that module.

The store has three distinct files, all below paths selected by the caller:

* the active snapshot, replaced atomically after a complete same-directory
  temporary file has been flushed and fsynced;
* the previous known-good snapshot, replaced atomically before publication;
* a sidecar lock file.  A thread lock and ``fcntl.flock`` serialize publishers
  and rollback, including independent processes using the same store paths.

A snapshot binds ``schema``, non-negative ``epoch``, ``base_revision`` and
``inventory`` with a SHA-256 checksum.  Recovery validates the active file but
never silently rolls back a damaged file.  Rollback is explicit, guarded by the
expected active epoch/base revision, and only restores an older valid snapshot
on that same base revision.  Publication requires strictly increasing epochs on one unchanged base revision;
a new release lineage therefore uses a new caller-selected store.

No path is written at import time, no network or subprocess is used, and no
production location is implied.  This is a local DEV candidate, not a product
qualification claim.

References: PRODUCT:F02, PRODUCT:F05.
"""
from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import os
import pathlib
import re
import tempfile
import threading
from collections.abc import Mapping
from contextlib import contextmanager
from typing import Any, Iterator

SNAPSHOT_SCHEMA = "jarvis.r08.release_inventory_snapshot/1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F05")
SOURCE_MAP_ROWS = ("F02", "F05")

REASON_INVALID_SNAPSHOT = "INVALID_SNAPSHOT"
REASON_INVALID_INVENTORY = "INVALID_INVENTORY"
REASON_INVALID_EPOCH = "INVALID_EPOCH"
REASON_INVALID_BASE_REVISION = "INVALID_BASE_REVISION"
REASON_CHECKSUM_MISMATCH = "CHECKSUM_MISMATCH"
REASON_STALE_EPOCH = "STALE_EPOCH"
REASON_EPOCH_MISMATCH = "EPOCH_MISMATCH"
REASON_BASE_REVISION_MISMATCH = "BASE_REVISION_MISMATCH"
REASON_ACTIVE_NOT_FOUND = "ACTIVE_NOT_FOUND"
REASON_ROLLBACK_NOT_FOUND = "ROLLBACK_NOT_FOUND"
REASON_ROLLBACK_NOT_OLDER = "ROLLBACK_NOT_OLDER"
REASON_ORPHANED_ROLLBACK = "ORPHANED_ROLLBACK"

_CHECKSUM_RE = re.compile(r"[0-9a-f]{64}\Z")
_SNAPSHOT_KEYS = frozenset(
    {"schema", "epoch", "base_revision", "inventory", "checksum"}
)

# flock serializes processes; this complementary lock also serializes threads
# in the current process without relying on platform-specific flock semantics
# for multiple descriptors opened by that process.
_THREAD_LOCKS: dict[str, threading.Lock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


class SnapshotError(ValueError):
    """A fail-closed snapshot refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class _DuplicateKey(ValueError):
    pass


def canonical(value: Any) -> str:
    """Return compact deterministic JSON, rejecting NaN and infinity."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    """Return the SHA-256 hexadecimal digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def _epoch(value: Any, field: str = "epoch") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SnapshotError(
            REASON_INVALID_EPOCH,
            f"{field} must be a non-negative integer, got {value!r}",
        )
    return value


def _base_revision(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SnapshotError(
            REASON_INVALID_BASE_REVISION,
            f"base_revision must be a non-empty string, got {value!r}",
        )
    if any(ord(character) < 32 for character in value):
        raise SnapshotError(
            REASON_INVALID_BASE_REVISION,
            "base_revision must not contain control characters",
        )
    return value.strip()


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _normalize_inventory(inventory: Any) -> dict:
    if not isinstance(inventory, Mapping):
        raise SnapshotError(
            REASON_INVALID_INVENTORY,
            f"inventory must be a mapping, got {type(inventory).__name__}",
        )
    try:
        # A JSON round trip both deep-copies caller data and rejects values that
        # could not survive restart (NaN, sets, custom objects, duplicate keys).
        normalized = json.loads(
            canonical(inventory),
            object_pairs_hook=_object_without_duplicate_keys,
        )
    except (TypeError, ValueError) as err:
        raise SnapshotError(
            REASON_INVALID_INVENTORY,
            f"inventory is not unambiguous canonical JSON: {err}",
        ) from err
    if not isinstance(normalized, dict):
        raise SnapshotError(REASON_INVALID_INVENTORY, "inventory must be an object")
    return normalized


def snapshot_payload(snapshot: Mapping) -> dict:
    """Return the exact fields covered by the snapshot checksum."""
    return {
        "schema": snapshot["schema"],
        "epoch": snapshot["epoch"],
        "base_revision": snapshot["base_revision"],
        "inventory": snapshot["inventory"],
    }


def snapshot_checksum(snapshot: Mapping) -> str:
    """Compute the checksum over the canonical snapshot payload."""
    return digest(canonical(snapshot_payload(snapshot)).encode("utf-8"))


def build_snapshot(inventory: Mapping, epoch: int, base_revision: str) -> dict:
    """Build a detached, checksummed snapshot without touching the filesystem."""
    normalized_inventory = _normalize_inventory(inventory)
    normalized = {
        "schema": SNAPSHOT_SCHEMA,
        "epoch": _epoch(epoch),
        "base_revision": _base_revision(base_revision),
        "inventory": normalized_inventory,
    }
    normalized["checksum"] = snapshot_checksum(normalized)
    return normalized


def validate_snapshot(
    snapshot: Any,
    *,
    expected_epoch: int | None = None,
    minimum_epoch: int | None = None,
    expected_base_revision: str | None = None,
) -> dict:
    """Validate structure, checksum and optional restart guards.

    ``expected_epoch`` is an exact optimistic guard.  An older snapshot raises
    ``STALE_EPOCH`` and a newer one raises ``EPOCH_MISMATCH``. ``minimum_epoch``
    is useful when any snapshot at or above a restart floor is acceptable.
    Checksum validation always precedes reuse; no filesystem mutation occurs.
    """
    exact_guard = (
        None if expected_epoch is None else _epoch(expected_epoch, "expected_epoch")
    )
    minimum_guard = (
        None if minimum_epoch is None else _epoch(minimum_epoch, "minimum_epoch")
    )
    base_guard = (
        None
        if expected_base_revision is None
        else _base_revision(expected_base_revision)
    )

    if not isinstance(snapshot, Mapping):
        raise SnapshotError(
            REASON_INVALID_SNAPSHOT,
            f"snapshot must be a mapping, got {type(snapshot).__name__}",
        )
    if set(snapshot) != _SNAPSHOT_KEYS:
        raise SnapshotError(
            REASON_INVALID_SNAPSHOT,
            f"snapshot keys must be exactly {sorted(_SNAPSHOT_KEYS)!r}",
        )
    if snapshot["schema"] != SNAPSHOT_SCHEMA:
        raise SnapshotError(
            REASON_INVALID_SNAPSHOT,
            f"unsupported snapshot schema: {snapshot['schema']!r}",
        )

    epoch = _epoch(snapshot["epoch"])
    base_revision = _base_revision(snapshot["base_revision"])
    inventory = _normalize_inventory(snapshot["inventory"])
    checksum = snapshot["checksum"]
    if not isinstance(checksum, str) or not _CHECKSUM_RE.fullmatch(checksum):
        raise SnapshotError(
            REASON_CHECKSUM_MISMATCH,
            "checksum must be exactly 64 lowercase hexadecimal characters",
        )

    normalized = {
        "schema": SNAPSHOT_SCHEMA,
        "epoch": epoch,
        "base_revision": base_revision,
        "inventory": inventory,
    }
    calculated = snapshot_checksum(normalized)
    if not hmac.compare_digest(checksum, calculated):
        raise SnapshotError(
            REASON_CHECKSUM_MISMATCH,
            f"snapshot checksum {checksum!r} does not match {calculated!r}",
        )
    normalized["checksum"] = checksum

    if exact_guard is not None:
        if epoch < exact_guard:
            raise SnapshotError(
                REASON_STALE_EPOCH,
                f"snapshot epoch {epoch} is older than expected {exact_guard}",
            )
        if epoch > exact_guard:
            raise SnapshotError(
                REASON_EPOCH_MISMATCH,
                f"snapshot epoch {epoch} is newer than expected {exact_guard}",
            )
    if minimum_guard is not None and epoch < minimum_guard:
        raise SnapshotError(
            REASON_STALE_EPOCH,
            f"snapshot epoch {epoch} is below restart floor {minimum_guard}",
        )
    if base_guard is not None and base_revision != base_guard:
        raise SnapshotError(
            REASON_BASE_REVISION_MISMATCH,
            f"snapshot base {base_revision!r} != expected {base_guard!r}",
        )
    return normalized


def serialize_snapshot(snapshot: Mapping) -> bytes:
    """Validate and encode a snapshot as canonical UTF-8 JSON bytes."""
    return canonical(validate_snapshot(snapshot)).encode("utf-8")


def _decode_snapshot(data: bytes, source: pathlib.Path) -> dict:
    try:
        text = data.decode("utf-8")
        value = json.loads(text, object_pairs_hook=_object_without_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError, _DuplicateKey) as err:
        raise SnapshotError(
            REASON_INVALID_SNAPSHOT,
            f"cannot decode complete snapshot {source}: {err}",
        ) from err
    return validate_snapshot(value)


def _read_optional(path: pathlib.Path) -> dict | None:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    return _decode_snapshot(data, path)


def _thread_lock(path: pathlib.Path) -> threading.Lock:
    key = str(path.resolve(strict=False))
    with _THREAD_LOCKS_GUARD:
        lock = _THREAD_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _THREAD_LOCKS[key] = lock
        return lock


def _fsync_directory(directory: pathlib.Path) -> None:
    descriptor = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_write(path: pathlib.Path, data: bytes) -> None:
    """Durably replace ``path`` with complete ``data`` in one atomic step."""
    directory = path.parent
    descriptor, temporary_name = tempfile.mkstemp(
        dir=str(directory), prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = pathlib.Path(temporary_name)
    replaced = False
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temporary), str(path))
        replaced = True
        # Persist the directory entry so the replacement also survives a crash,
        # not merely process termination.  Failure is reported, never hidden.
        _fsync_directory(directory)
    finally:
        if not replaced:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass


class ReleaseInventoryStore:
    """Atomic snapshot publication, checked recovery and guarded rollback.

    ``rollback_path`` and ``lock_path`` default to sidecars of ``active_path``.
    They must be distinct.  Writers sharing an active file must also share its
    lock path; using the defaults satisfies that requirement.
    """

    def __init__(
        self,
        active_path: os.PathLike | str,
        *,
        rollback_path: os.PathLike | str | None = None,
        lock_path: os.PathLike | str | None = None,
    ):
        self.active_path = pathlib.Path(active_path)
        self.path = self.active_path
        self.rollback_path = (
            pathlib.Path(rollback_path)
            if rollback_path is not None
            else self.active_path.with_name(self.active_path.name + ".known-good")
        )
        self.lock_path = (
            pathlib.Path(lock_path)
            if lock_path is not None
            else self.active_path.with_name(self.active_path.name + ".lock")
        )
        keys = [
            str(path.resolve(strict=False))
            for path in (self.active_path, self.rollback_path, self.lock_path)
        ]
        if len(set(keys)) != len(keys):
            raise ValueError("active, rollback and lock paths must be distinct")

    @contextmanager
    def _exclusive_lock(self) -> Iterator[None]:
        thread_lock = _thread_lock(self.lock_path)
        with thread_lock:
            with open(self.lock_path, "a+b") as handle:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _check_current_guards(
        current: Mapping,
        expected_epoch: int | None,
        expected_base_revision: str | None,
    ) -> None:
        if expected_epoch is not None:
            guard = _epoch(expected_epoch, "expected_epoch")
            if current["epoch"] > guard:
                raise SnapshotError(
                    REASON_STALE_EPOCH,
                    f"active epoch {current['epoch']} is newer than stale guard {guard}",
                )
            if current["epoch"] < guard:
                raise SnapshotError(
                    REASON_EPOCH_MISMATCH,
                    f"active epoch {current['epoch']} != expected {guard}",
                )
        if expected_base_revision is not None:
            base_guard = _base_revision(expected_base_revision)
            if current["base_revision"] != base_guard:
                raise SnapshotError(
                    REASON_BASE_REVISION_MISMATCH,
                    "active base revision does not match the optimistic guard",
                )

    def publish(
        self,
        inventory: Mapping,
        epoch: int,
        base_revision: str,
        *,
        expected_epoch: int | None = None,
        expected_base_revision: str | None = None,
    ) -> dict:
        """Publish a strictly newer snapshot and preserve the prior known-good.

        Optional expected epoch/base values are optimistic guards on the
        *current active* snapshot.  The candidate base must also match the active
        lineage.  Any refusal occurs before either snapshot is modified.  A
        damaged active snapshot is never paved over automatically.
        """
        candidate = build_snapshot(inventory, epoch, base_revision)
        candidate_bytes = serialize_snapshot(candidate)

        with self._exclusive_lock():
            current = _read_optional(self.active_path)
            if current is None:
                if expected_epoch is not None or expected_base_revision is not None:
                    raise SnapshotError(
                        REASON_ACTIVE_NOT_FOUND,
                        "an optimistic guard was supplied but no active snapshot exists",
                    )
                if self.rollback_path.exists():
                    raise SnapshotError(
                        REASON_ORPHANED_ROLLBACK,
                        "known-good state exists without an active snapshot; fail closed",
                    )
            else:
                self._check_current_guards(
                    current, expected_epoch, expected_base_revision
                )
                if candidate["base_revision"] != current["base_revision"]:
                    raise SnapshotError(
                        REASON_BASE_REVISION_MISMATCH,
                        "candidate base revision differs from the active lineage",
                    )
                if candidate["epoch"] <= current["epoch"]:
                    raise SnapshotError(
                        REASON_STALE_EPOCH,
                        f"candidate epoch {candidate['epoch']} must exceed active "
                        f"epoch {current['epoch']}",
                    )
                # The current file has passed full checksum validation.  Save it
                # before exposing the new active file, so every crash point leaves
                # a complete active snapshot and the best available known-good.
                _atomic_write(self.rollback_path, serialize_snapshot(current))

            _atomic_write(self.active_path, candidate_bytes)
        return candidate

    def recover(
        self,
        *,
        expected_epoch: int | None = None,
        minimum_epoch: int | None = None,
        expected_base_revision: str | None = None,
    ) -> dict | None:
        """Return a verified active snapshot, or ``None`` before first publish.

        Damage and guard mismatches raise :class:`SnapshotError`.  In particular,
        this method never substitutes the known-good file or mutates the active
        file; explicit guarded rollback is required.
        """
        try:
            data = self.active_path.read_bytes()
        except FileNotFoundError:
            return None
        snapshot = _decode_snapshot(data, self.active_path)
        return validate_snapshot(
            snapshot,
            expected_epoch=expected_epoch,
            minimum_epoch=minimum_epoch,
            expected_base_revision=expected_base_revision,
        )

    def rollback(
        self,
        *,
        expected_epoch: int,
        expected_base_revision: str,
    ) -> dict:
        """Atomically restore the older known-good snapshot under strict guards.

        Both the active and rollback files must be valid and on the expected base
        revision.  The active epoch must exactly match the caller's guard and the
        rollback epoch must be strictly older.  Thus a stale request cannot roll
        back over a newer or different active state.
        """
        with self._exclusive_lock():
            current = _read_optional(self.active_path)
            if current is None:
                raise SnapshotError(
                    REASON_ACTIVE_NOT_FOUND, "cannot rollback without active state"
                )
            self._check_current_guards(
                current, expected_epoch, expected_base_revision
            )

            known_good = _read_optional(self.rollback_path)
            if known_good is None:
                raise SnapshotError(
                    REASON_ROLLBACK_NOT_FOUND,
                    "no previous known-good snapshot is available",
                )
            base_guard = _base_revision(expected_base_revision)
            if known_good["base_revision"] != base_guard:
                raise SnapshotError(
                    REASON_BASE_REVISION_MISMATCH,
                    "known-good snapshot is not on the expected base revision",
                )
            if known_good["epoch"] >= current["epoch"]:
                raise SnapshotError(
                    REASON_ROLLBACK_NOT_OLDER,
                    f"known-good epoch {known_good['epoch']} must be older than "
                    f"active epoch {current['epoch']}",
                )

            # Do not rotate the rejected current snapshot into known-good.  The
            # restored file remains the known-good state after restart as well.
            _atomic_write(self.active_path, serialize_snapshot(known_good))
        return known_good


def publish_snapshot(
    active_path: os.PathLike | str,
    inventory: Mapping,
    epoch: int,
    base_revision: str,
    *,
    expected_epoch: int | None = None,
    expected_base_revision: str | None = None,
    rollback_path: os.PathLike | str | None = None,
    lock_path: os.PathLike | str | None = None,
) -> dict:
    """Module-level convenience wrapper around :meth:`ReleaseInventoryStore.publish`."""
    return ReleaseInventoryStore(
        active_path, rollback_path=rollback_path, lock_path=lock_path
    ).publish(
        inventory,
        epoch,
        base_revision,
        expected_epoch=expected_epoch,
        expected_base_revision=expected_base_revision,
    )


def recover_snapshot(
    active_path: os.PathLike | str,
    *,
    expected_epoch: int | None = None,
    minimum_epoch: int | None = None,
    expected_base_revision: str | None = None,
) -> dict | None:
    """Read and validate an active snapshot without changing any snapshot file."""
    return ReleaseInventoryStore(active_path).recover(
        expected_epoch=expected_epoch,
        minimum_epoch=minimum_epoch,
        expected_base_revision=expected_base_revision,
    )


def rollback_snapshot(
    active_path: os.PathLike | str,
    *,
    expected_epoch: int,
    expected_base_revision: str,
    rollback_path: os.PathLike | str | None = None,
    lock_path: os.PathLike | str | None = None,
) -> dict:
    """Module-level convenience wrapper around guarded atomic rollback."""
    return ReleaseInventoryStore(
        active_path, rollback_path=rollback_path, lock_path=lock_path
    ).rollback(
        expected_epoch=expected_epoch,
        expected_base_revision=expected_base_revision,
    )


__all__ = [
    "SNAPSHOT_SCHEMA",
    "SOURCE_REFS",
    "SOURCE_MAP_ROWS",
    "REASON_INVALID_SNAPSHOT",
    "REASON_INVALID_INVENTORY",
    "REASON_INVALID_EPOCH",
    "REASON_INVALID_BASE_REVISION",
    "REASON_CHECKSUM_MISMATCH",
    "REASON_STALE_EPOCH",
    "REASON_EPOCH_MISMATCH",
    "REASON_BASE_REVISION_MISMATCH",
    "REASON_ACTIVE_NOT_FOUND",
    "REASON_ROLLBACK_NOT_FOUND",
    "REASON_ROLLBACK_NOT_OLDER",
    "REASON_ORPHANED_ROLLBACK",
    "SnapshotError",
    "canonical",
    "digest",
    "snapshot_payload",
    "snapshot_checksum",
    "build_snapshot",
    "validate_snapshot",
    "serialize_snapshot",
    "ReleaseInventoryStore",
    "publish_snapshot",
    "recover_snapshot",
    "rollback_snapshot",
]
