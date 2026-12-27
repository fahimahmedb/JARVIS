"""M01 V27 release-inventory restart and rollback hardening -- DEV candidate.

Adds durable checkpointing, atomic snapshot rollback and concurrency
serialization around the existing F26 release-inventory builder
(:mod:`release_inventory`), without reimplementing its validation rules.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Standard library only, pure local. The only filesystem writes are inside the
  caller-designated existing state directory: ``checkpoint.json`` (durable
  scan progress) and ``snapshot.json`` (last committed inventory snapshot).
  Every write is an atomic temp-file + ``os.replace``; no temp file survives a
  failure and no file outside the directory is ever touched.
* Locking uses an exclusive ``flock`` on the state directory itself plus an
  in-process per-directory ``threading.Lock``, so concurrent restart attempts
  are serialized and the loser observes the completed checkpoint and returns
  an idempotent outcome without rewriting state.
* Checkpoint integrity is verified (schema, canonical checksum, entry count,
  rebuilt inventory hash) *before* any write. A corrupt checkpoint raises
  ``RestartError(reason="CORRUPT_CHECKPOINT")`` and leaves every byte of the
  state directory unchanged.
* Resuming from a persisted checkpoint starts at ``next_index`` using the
  committed entries stored in the checkpoint, so already-scanned entries are
  never appended twice (no duplicate entries).
* A failed inventory update (invalid/duplicate entry or caller-injected
  failure) restores the exact pre-call checkpoint and snapshot bytes and
  reports an explicit ``ROLLED_BACK`` outcome with the retained prior snapshot
  hash.

Not product-qualified; no network, no secrets, no production mutation.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Callable

import release_inventory as ri

SCHEMA = "jarvis.m01.release_inventory_restart_rollback/1"
CHECKPOINT_SCHEMA = "jarvis.m01.release_inventory_checkpoint/1"
SNAPSHOT_SCHEMA = "jarvis.m01.release_inventory_snapshot/1"

CHECKPOINT_NAME = "checkpoint.json"
SNAPSHOT_NAME = "snapshot.json"

OUTCOME_COMPLETED = "COMPLETED"
OUTCOME_INTERRUPTED = "INTERRUPTED"
OUTCOME_ROLLED_BACK = "ROLLED_BACK"
OUTCOME_IDEMPOTENT = "IDEMPOTENT"

REASON_CORRUPT_CHECKPOINT = "CORRUPT_CHECKPOINT"
REASON_CHECKPOINT_MISMATCH = "CHECKPOINT_MISMATCH"
REASON_CORRUPT_SNAPSHOT = "CORRUPT_SNAPSHOT"
REASON_INJECTED_FAILURE = "INJECTED_FAILURE"
REASON_INVALID_ARGUMENT = "INVALID_ARGUMENT"

_HEX_RE = re.compile(r"[0-9a-f]{64}\Z")
_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS: dict[str, threading.Lock] = {}


class RestartError(RuntimeError):
    """Typed refusal carrying a stable ``reason``."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    return ri.canonical(value)


def digest(data: bytes) -> str:
    return ri.digest(data)


def _jsonable(value: Any) -> Any:
    """Convert an input value to a JSON-safe projection for manifest hashing."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes_sha256__": hashlib.sha256(bytes(value)).hexdigest()}
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return {"__repr__": repr(value)}


def _manifest_projection(entry: Any) -> Any:
    if isinstance(entry, Mapping):
        return {str(k): _jsonable(v) for k, v in entry.items() if k != "content"}
    return _jsonable(entry)


def manifest_digest(source_version: str, entries: Sequence[Any]) -> str:
    payload = {
        "source_version": source_version,
        "files": [_manifest_projection(e) for e in entries],
    }
    return digest(canonical(payload).encode("utf-8"))


def _thread_lock_for(root: str) -> threading.Lock:
    key = os.path.realpath(root)
    with _LOCKS_GUARD:
        lock = _THREAD_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _THREAD_LOCKS[key] = lock
        return lock


class _StateLock:
    """Serialize access to ``root`` across threads (in-process) and processes."""

    def __init__(self, root: Path):
        self._root = root
        self._thread_lock = _thread_lock_for(str(root))
        self._fd: int | None = None

    def __enter__(self) -> "_StateLock":
        self._thread_lock.acquire()
        try:
            flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            fd = os.open(str(self._root), flags)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
            except BaseException:
                os.close(fd)
                raise
            self._fd = fd
        except BaseException:
            self._thread_lock.release()
            raise
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._fd is not None:
                try:
                    fcntl.flock(self._fd, fcntl.LOCK_UN)
                finally:
                    os.close(self._fd)
                    self._fd = None
        finally:
            self._thread_lock.release()


def _checksummed(payload: Mapping) -> dict:
    body = {k: v for k, v in payload.items() if k != "checkpoint_sha256" and k != "snapshot_sha256"}
    out = dict(body)
    key = "snapshot_sha256" if "snapshot_sha256" in payload else "checkpoint_sha256"
    out[key] = digest(canonical(body).encode("utf-8"))
    return out


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.parent / f".tmp-{os.getpid()}-{threading.get_ident()}-{path.name}"
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _read_bytes(path: Path) -> bytes | None:
    if not path.exists():
        return None
    return path.read_bytes()


def _restore_bytes(path: Path, prior: bytes | None) -> None:
    if prior is None:
        if path.exists():
            path.unlink()
    else:
        _atomic_write(path, prior)


def _validate_inventory_records(source_version: str, entries: Any, expected_sha: Any) -> dict:
    if not isinstance(entries, list):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "committed_entries must be a list")
    for rec in entries:
        if not isinstance(rec, Mapping):
            raise RestartError(REASON_CORRUPT_CHECKPOINT, "committed entry must be a mapping")
        for field in ("path", "sha256", "size", "source_version", "containment"):
            if field not in rec:
                raise RestartError(REASON_CORRUPT_CHECKPOINT, f"committed entry missing {field}")
    try:
        inv = ri.build_inventory({"source_version": source_version, "files": list(entries)})
    except ri.InventoryError as exc:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, f"committed entries invalid: {exc}") from exc
    if not isinstance(expected_sha, str) or inv["inventory_sha256"] != expected_sha:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "stored inventory_sha256 does not match entries")
    if len(inv["files"]) != len(entries):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "duplicate entries in checkpoint")
    return inv


def _load_checkpoint(root: Path) -> tuple[dict | None, dict | None]:
    """Return ``(checkpoint, inventory)``; raise on corruption. Read-only."""
    path = root / CHECKPOINT_NAME
    if not path.exists():
        return None, None
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, f"unreadable checkpoint: {exc}") from exc
    if not isinstance(data, dict):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "checkpoint is not an object")
    if data.get("schema") != CHECKPOINT_SCHEMA:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "unexpected checkpoint schema")
    stored_sha = data.get("checkpoint_sha256")
    if not isinstance(stored_sha, str) or not _HEX_RE.match(stored_sha):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "missing checkpoint checksum")
    body = {k: v for k, v in data.items() if k != "checkpoint_sha256"}
    try:
        expected = digest(canonical(body).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, f"non-canonical checkpoint: {exc}") from exc
    if expected != stored_sha:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "checkpoint checksum mismatch")

    source_version = data.get("source_version")
    if not isinstance(source_version, str) or not source_version.strip():
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "missing source_version")
    total = data.get("total_entries")
    next_index = data.get("next_index")
    completed = data.get("completed")
    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "invalid total_entries")
    if isinstance(next_index, bool) or not isinstance(next_index, int) or not (0 <= next_index <= total):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "invalid next_index")
    if not isinstance(completed, bool):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "invalid completed flag")
    if completed and next_index != total:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "completed checkpoint is not at end")
    md = data.get("manifest_digest")
    if not isinstance(md, str) or not _HEX_RE.match(md):
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "missing manifest_digest")
    entries = data.get("committed_entries")
    if not isinstance(entries, list) or len(entries) != next_index:
        raise RestartError(REASON_CORRUPT_CHECKPOINT, "committed_entries length != next_index")
    inv = _validate_inventory_records(source_version, entries, data.get("inventory_sha256"))
    if completed and data.get("snapshot_sha256") is not None:
        ss = data.get("snapshot_sha256")
        if not isinstance(ss, str) or not _HEX_RE.match(ss):
            raise RestartError(REASON_CORRUPT_CHECKPOINT, "invalid snapshot_sha256 reference")
    return data, inv


def _load_snapshot(root: Path) -> dict | None:
    path = root / SNAPSHOT_NAME
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RestartError(REASON_CORRUPT_SNAPSHOT, f"unreadable snapshot: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SNAPSHOT_SCHEMA:
        raise RestartError(REASON_CORRUPT_SNAPSHOT, "invalid snapshot schema")
    stored = data.get("snapshot_sha256")
    if not isinstance(stored, str) or not _HEX_RE.match(stored):
        raise RestartError(REASON_CORRUPT_SNAPSHOT, "missing snapshot checksum")
    body = {k: v for k, v in data.items() if k != "snapshot_sha256"}
    try:
        expected = digest(canonical(body).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RestartError(REASON_CORRUPT_SNAPSHOT, f"non-canonical snapshot: {exc}") from exc
    if expected != stored:
        raise RestartError(REASON_CORRUPT_SNAPSHOT, "snapshot checksum mismatch")
    inv = data.get("inventory")
    if not isinstance(inv, dict):
        raise RestartError(REASON_CORRUPT_SNAPSHOT, "snapshot inventory missing")
    try:
        rebuilt = ri.build_inventory({"source_version": inv["source_version"], "files": inv["files"]})
    except (KeyError, ri.InventoryError) as exc:
        raise RestartError(REASON_CORRUPT_SNAPSHOT, f"snapshot inventory invalid: {exc}") from exc
    if rebuilt["inventory_sha256"] != inv.get("inventory_sha256"):
        raise RestartError(REASON_CORRUPT_SNAPSHOT, "snapshot inventory hash mismatch")
    return data


def load_checkpoint(root: os.PathLike | str) -> dict | None:
    """Public read-only validated checkpoint loader (raises on corruption)."""
    data, _ = _load_checkpoint(Path(root))
    return data


def load_snapshot(root: os.PathLike | str) -> dict | None:
    """Public read-only validated snapshot loader (raises on corruption)."""
    return _load_snapshot(Path(root))


def _build_checkpoint(
    *,
    source_version: str,
    manifest_sha: str,
    total_entries: int,
    next_index: int,
    completed: bool,
    committed_entries: list[dict],
    inv: dict,
    snapshot_sha: str | None,
) -> dict:
    payload = {
        "schema": CHECKPOINT_SCHEMA,
        "source_version": source_version,
        "manifest_digest": manifest_sha,
        "total_entries": total_entries,
        "next_index": next_index,
        "completed": completed,
        "committed_entries": committed_entries,
        "inventory_sha256": inv["inventory_sha256"],
        "snapshot_sha256": snapshot_sha,
    }
    payload["checkpoint_sha256"] = digest(canonical(payload).encode("utf-8"))
    return payload


def _build_snapshot(inv: dict, committed_entries: list[dict]) -> dict:
    payload = {
        "schema": SNAPSHOT_SCHEMA,
        "source_version": inv["source_version"],
        "inventory": inv,
        "entries": committed_entries,
        "inventory_sha256": inv["inventory_sha256"],
    }
    payload["snapshot_sha256"] = digest(canonical(payload).encode("utf-8"))
    return payload


def _result(
    *,
    outcome: str,
    resumed: bool = False,
    processed: int = 0,
    next_index: int = 0,
    total_entries: int = 0,
    entry_count: int = 0,
    inventory_sha256: str | None = None,
    snapshot_sha256: str | None = None,
    checkpoint_sha256: str | None = None,
    error: str | None = None,
    rolled_back: bool = False,
    already_complete: bool = False,
) -> dict:
    return {
        "schema": SCHEMA,
        "outcome": outcome,
        "resumed": resumed,
        "processed_this_run": processed,
        "next_index": next_index,
        "total_entries": total_entries,
        "entry_count": entry_count,
        "inventory_sha256": inventory_sha256,
        "snapshot_sha256": snapshot_sha256,
        "checkpoint_sha256": checkpoint_sha256,
        "error": error,
        "rolled_back": rolled_back,
        "already_complete": already_complete,
        "duplicate_entries": 0,
        "go": False,
        "product_qualified": False,
        "scope_state": "DEV_CANDIDATE_ONLY_NOT_QUALIFIED",
    }


def _run_locked(
    root: Path,
    source_version: str,
    entries: Sequence[Any],
    *,
    max_entries: int | None,
    fail_at: int | None,
    on_progress: Callable[[int], None] | None,
) -> dict:
    ckpt_path = root / CHECKPOINT_NAME
    snap_path = root / SNAPSHOT_NAME
    prior_ckpt_bytes = _read_bytes(ckpt_path)
    prior_snap_bytes = _read_bytes(snap_path)

    # Validation happens before any state write; corruption leaves zero trace.
    existing_ckpt, existing_inv = _load_checkpoint(root)
    prior_snapshot = _load_snapshot(root) if prior_snap_bytes is not None else None
    prior_snap_sha = prior_snapshot["snapshot_sha256"] if prior_snapshot else None

    manifest_sha = manifest_digest(source_version, entries)
    total = len(entries)

    if existing_ckpt is not None:
        if existing_ckpt["source_version"] != source_version:
            raise RestartError(
                REASON_CHECKPOINT_MISMATCH,
                f"checkpoint source_version {existing_ckpt['source_version']!r} != {source_version!r}",
            )
        if existing_ckpt["completed"] and existing_ckpt["manifest_digest"] == manifest_sha:
            snap_sha = existing_ckpt.get("snapshot_sha256") or prior_snap_sha
            return _result(
                outcome=OUTCOME_IDEMPOTENT,
                resumed=False,
                processed=0,
                next_index=existing_ckpt["next_index"],
                total_entries=existing_ckpt["total_entries"],
                entry_count=len(existing_ckpt["committed_entries"]),
                inventory_sha256=existing_ckpt["inventory_sha256"],
                snapshot_sha256=snap_sha,
                checkpoint_sha256=existing_ckpt["checkpoint_sha256"],
                already_complete=True,
            )
        if not existing_ckpt["completed"]:
            if (
                existing_ckpt["manifest_digest"] != manifest_sha
                or existing_ckpt["total_entries"] != total
            ):
                raise RestartError(
                    REASON_CHECKPOINT_MISMATCH,
                    "in-progress checkpoint belongs to different entries",
                )
            start_index = existing_ckpt["next_index"]
            committed = [dict(r) for r in existing_ckpt["committed_entries"]]
            resumed = True
        else:
            # Completed checkpoint for a *different* manifest: new update.
            start_index = 0
            committed = []
            resumed = False
    else:
        start_index = 0
        committed = []
        resumed = False

    processed = 0
    failure_reason: str | None = None
    failed_index: int | None = None

    def _rollback(reason: str, index: int | None) -> dict:
        _restore_bytes(ckpt_path, prior_ckpt_bytes)
        _restore_bytes(snap_path, prior_snap_bytes)
        prior_count = 0
        prior_inv_sha = None
        prior_ckpt_sha = None
        if existing_ckpt is not None:
            prior_count = len(existing_ckpt["committed_entries"])
            prior_inv_sha = existing_ckpt["inventory_sha256"]
            prior_ckpt_sha = existing_ckpt["checkpoint_sha256"]
        restored_next_index = (
            existing_ckpt["next_index"] if existing_ckpt is not None else 0
        )
        return _result(
            outcome=OUTCOME_ROLLED_BACK,
            resumed=resumed,
            processed=processed,
            next_index=restored_next_index,
            total_entries=total,
            entry_count=prior_count,
            inventory_sha256=prior_inv_sha if prior_inv_sha else (
                prior_snapshot["inventory_sha256"] if prior_snapshot else None
            ),
            snapshot_sha256=prior_snap_sha,
            checkpoint_sha256=prior_ckpt_sha,
            error=reason,
            rolled_back=True,
        )

    limited = max_entries is not None
    if limited:
        if isinstance(max_entries, bool) or not isinstance(max_entries, int) or max_entries < 0:
            raise RestartError(REASON_INVALID_ARGUMENT, "max_entries must be an int >= 0 or None")
    if fail_at is not None:
        if isinstance(fail_at, bool) or not isinstance(fail_at, int) or fail_at < 0:
            raise RestartError(REASON_INVALID_ARGUMENT, "fail_at must be an int >= 0 or None")

    current_inv = existing_inv if existing_ckpt is not None and not existing_ckpt["completed"] else None
    # For a new completed-manifest update, the baseline inventory is the old
    # snapshot; the new scan builds its own draft inventory from scratch.
    index = start_index
    try:
        while index < total:
            if limited and processed >= max_entries:
                break
            if fail_at is not None and index == fail_at:
                raise _InventoryFailure(REASON_INJECTED_FAILURE)
            entry = entries[index]
            try:
                candidate_entries = committed + [entry]
                current_inv = ri.build_inventory(
                    {"source_version": source_version, "files": candidate_entries}
                )
            except ri.InventoryError as exc:
                raise _InventoryFailure(exc.reason, f"files[{index}]: {exc}") from exc
            committed = [dict(r) for r in current_inv["files"]]
            index += 1
            processed += 1
            # Persist durable progress after each entry so an interruption can
            # resume without reprocessing (and without duplicating) any entry.
            ckpt = _build_checkpoint(
                source_version=source_version,
                manifest_sha=manifest_sha,
                total_entries=total,
                next_index=index,
                completed=False,
                committed_entries=committed,
                inv=current_inv,
                snapshot_sha=None,
            )
            _atomic_write(ckpt_path, canonical(ckpt).encode("utf-8"))
            if on_progress is not None:
                on_progress(index)
    except _InventoryFailure as exc:
        failure_reason = exc.reason
        failed_index = index
    except BaseException:
        # Unexpected exception (e.g. hook failure): roll back before surfacing.
        _restore_bytes(ckpt_path, prior_ckpt_bytes)
        _restore_bytes(snap_path, prior_snap_bytes)
        raise

    if failure_reason is not None:
        return _rollback(failure_reason, failed_index)

    if index < total:
        if current_inv is None:
            current_inv = ri.build_inventory(
                {"source_version": source_version, "files": committed}
            )
            committed = [dict(r) for r in current_inv["files"]]
        ckpt = _build_checkpoint(
            source_version=source_version,
            manifest_sha=manifest_sha,
            total_entries=total,
            next_index=index,
            completed=False,
            committed_entries=committed,
            inv=current_inv,
            snapshot_sha=None,
        )
        encoded = canonical(ckpt).encode("utf-8")
        _atomic_write(ckpt_path, encoded)
        return _result(
            outcome=OUTCOME_INTERRUPTED,
            resumed=resumed,
            processed=processed,
            next_index=index,
            total_entries=total,
            entry_count=len(committed),
            inventory_sha256=current_inv["inventory_sha256"],
            snapshot_sha256=prior_snap_sha,
            checkpoint_sha256=ckpt["checkpoint_sha256"],
        )

    # Finalize: commit snapshot atomically, then mark checkpoint completed. Any
    # failure in this commit phase restores both baseline files.
    try:
        if current_inv is None:
            current_inv = ri.build_inventory(
                {"source_version": source_version, "files": committed}
            )
            committed = [dict(r) for r in current_inv["files"]]
        snapshot = _build_snapshot(current_inv, committed)
        snap_bytes = canonical(snapshot).encode("utf-8")
        _atomic_write(snap_path, snap_bytes)
        ckpt = _build_checkpoint(
            source_version=source_version,
            manifest_sha=manifest_sha,
            total_entries=total,
            next_index=total,
            completed=True,
            committed_entries=committed,
            inv=current_inv,
            snapshot_sha=snapshot["snapshot_sha256"],
        )
        ckpt_bytes = canonical(ckpt).encode("utf-8")
        _atomic_write(ckpt_path, ckpt_bytes)
    except BaseException:
        _restore_bytes(ckpt_path, prior_ckpt_bytes)
        _restore_bytes(snap_path, prior_snap_bytes)
        raise

    return _result(
        outcome=OUTCOME_COMPLETED,
        resumed=resumed,
        processed=processed,
        next_index=total,
        total_entries=total,
        entry_count=len(committed),
        inventory_sha256=current_inv["inventory_sha256"],
        snapshot_sha256=snapshot["snapshot_sha256"],
        checkpoint_sha256=ckpt["checkpoint_sha256"],
    )


class _InventoryFailure(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def run_scan(
    root: os.PathLike | str,
    source_version: str,
    entries: Sequence[Mapping],
    *,
    max_entries: int | None = None,
    fail_at: int | None = None,
    on_progress: Callable[[int], None] | None = None,
) -> dict:
    """Run or resume a release-inventory scan in ``root``.

    Parameters
    ----------
    root:
        Existing caller-designated state directory (scratch). Only
        ``checkpoint.json`` and ``snapshot.json`` are created/replaced inside.
    source_version:
        Non-empty pinned source version passed to the inventory builder.
    entries:
        Full file-list manifest entries (same list on every resume attempt).
    max_entries:
        Optional bound on entries processed in this invocation; when remaining
        entries exist the outcome is ``INTERRUPTED`` with a durable checkpoint.
    fail_at:
        Optional test seam: fail at entry index ``fail_at`` after persisting
        prior progress, to exercise rollback to the prior snapshot.
    on_progress:
        Optional callback invoked with ``next_index`` after each checkpoint
        write (used by concurrency tests while the state lock is held).

    Returns an explicit outcome dict (``COMPLETED``, ``INTERRUPTED``,
    ``ROLLED_BACK`` or ``IDEMPOTENT``). Raises :class:`RestartError` on a
    corrupt checkpoint or mismatched in-progress checkpoint, without mutating
    state.
    """
    if not isinstance(source_version, str) or not source_version.strip():
        raise RestartError(REASON_INVALID_ARGUMENT, "source_version must be a non-empty string")
    if isinstance(entries, (str, bytes)) or not isinstance(entries, Sequence):
        raise RestartError(REASON_INVALID_ARGUMENT, "entries must be a sequence of mappings")
    if isinstance(max_entries, bool) or (
        max_entries is not None and (not isinstance(max_entries, int) or max_entries < 0)
    ):
        raise RestartError(REASON_INVALID_ARGUMENT, "max_entries must be an int >= 0 or None")
    if isinstance(fail_at, bool) or (
        fail_at is not None and (not isinstance(fail_at, int) or fail_at < 0)
    ):
        raise RestartError(REASON_INVALID_ARGUMENT, "fail_at must be an int >= 0 or None")

    root_path = Path(root)
    if not root_path.is_dir():
        raise RestartError(REASON_INVALID_ARGUMENT, f"state directory does not exist: {root}")

    with _StateLock(root_path):
        return _run_locked(
            root_path,
            source_version,
            entries,
            max_entries=max_entries,
            fail_at=fail_at,
            on_progress=on_progress,
        )


__all__ = [
    "SCHEMA",
    "CHECKPOINT_SCHEMA",
    "SNAPSHOT_SCHEMA",
    "CHECKPOINT_NAME",
    "SNAPSHOT_NAME",
    "OUTCOME_COMPLETED",
    "OUTCOME_INTERRUPTED",
    "OUTCOME_ROLLED_BACK",
    "OUTCOME_IDEMPOTENT",
    "REASON_CORRUPT_CHECKPOINT",
    "REASON_CHECKPOINT_MISMATCH",
    "REASON_CORRUPT_SNAPSHOT",
    "REASON_INJECTED_FAILURE",
    "REASON_INVALID_ARGUMENT",
    "RestartError",
    "canonical",
    "digest",
    "manifest_digest",
    "load_checkpoint",
    "load_snapshot",
    "run_scan",
]
