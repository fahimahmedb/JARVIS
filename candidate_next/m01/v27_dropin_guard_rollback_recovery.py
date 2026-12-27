"""V27-M01 drop-in guard rollback and interrupted-apply recovery (DEV candidate, M01).

Transactional companion to ``v27_systemd_dropin_guard.py`` (read-only reused,
never modified): this layer *writes* drop-in files into ``<root>/<unit>.d/``
but only through a journal-first, all-or-nothing transaction so a failure can
never leave a half-applied unit configuration behind. Directory ownership is
decided and journaled (``dir_created``) *before* the ``mkdir``: a crash right
after creating ``<unit>.d`` still finds ``dir_created`` durable, so
:func:`recover` removes the orphan empty directory; conversely a failure that
never reached the journal provably created nothing, so a pre-existing empty
``<unit>.d`` is never touched.

Nominal scope (SFD V27-AI-M01-DROPIN-GUARD-ROLLBACK-RECO):

* A failed drop-in apply restores the previous unit state and reports the
  rollback outcome (:func:`apply_dropins` result payload: ``outcome`` plus a
  ``rollback`` block listing what was ``restored`` / ``removed``).
* A restart after an interrupted apply reconciles partial drop-in files
  idempotently (:func:`recover` scans leftover journals and reverses them;
  repeated calls converge to the same clean state).

Negative scope (refused / never falsely successful):

* Permission errors, a missing base unit, invalid names or content the guard
  module would BLOCK/REJECT fail closed at preflight or roll everything back:
  no orphan drop-in, no leftover journal/temp/backup, ``ok`` is ``False``.
* Repeated rollback is idempotent and touches only journal-listed targets:
  unrelated unit files in the same directories are never modified or deleted.
  A file the operator edited after the interruption is reported as a conflict
  and left untouched rather than silently clobbered.

Safety contract: pure stdlib, local filesystem only. No ``systemctl``, no
``subprocess``, no network, no daemon reload (``SYSTEMCTL_EXECUTED`` is
``False`` by construction; the module imports no ``subprocess``). Intended for
an operator-chosen unit tree (fixture in DEV, real tree only under its own
admission); this candidate makes no product/native qualification claim.

Single writer per state directory: journaling gives crash atomicity, not
concurrent-transaction serialization.

References: PRODUCT:F05, PRODUCT:F06. DEV candidate only.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any, Sequence

try:  # pragma: no cover - path already present under unittest discovery
    import v27_systemd_dropin_guard as guard
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v27_systemd_dropin_guard as guard

SCHEMA = "jarvis.v27_dropin_guard_rollback_recovery/1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06")
# This layer never talks to systemd: writing files is not activating them.
SYSTEMCTL_EXECUTED = False

STATE_DIR_NAME = ".dropin_txn"
JOURNAL_PREFIX = "journal-"
JOURNAL_SUFFIX = ".json"
BACKUP_PREFIX = "backup-"
TEMP_INFIX = ".new-"

OUTCOME_APPLIED = "applied"
OUTCOME_BLOCKED = "blocked_preflight"
OUTCOME_ROLLED_BACK = "rolled_back"
OUTCOME_ROLLBACK_FAILED = "rollback_failed"

STATUS_IN_PROGRESS = "in_progress"
STATUS_COMMITTED = "committed"
STATUS_ROLLBACK_FAILED = "rollback_failed"

ENTRY_PENDING = "pending"
ENTRY_BACKED_UP = "backed_up"
ENTRY_APPLIED = "applied"

ACTION_ROLLED_BACK = "rolled_back"
ACTION_COMMIT_COMPLETED = "commit_completed"
ACTION_ROLLBACK_INCOMPLETE = "rollback_incomplete"
ACTION_ERROR = "error"

REASON_INVALID_UNIT = "INVALID_UNIT"
REASON_INVALID_DROPIN_NAME = "INVALID_DROPIN_NAME"
REASON_NO_DROPINS = "NO_DROPINS"
REASON_MISSING_UNIT = "MISSING_UNIT"
REASON_UNREADABLE_UNIT = "UNREADABLE_UNIT"
REASON_SYMLINK_DROPIN_DIR = "SYMLINK_DROPIN_DIR"
REASON_SYMLINK_DROPIN = "SYMLINK_DROPIN"
REASON_GUARD_BLOCK = "GUARD_BLOCK"
REASON_APPLY_ERROR = "APPLY_ERROR"
REASON_ROLLBACK_ERROR = "ROLLBACK_ERROR"
REASON_CONFLICT = "CONFLICT"
REASON_MALFORMED_JOURNAL = "MALFORMED_JOURNAL"
REASON_FINALIZE = "FINALIZE_ERROR"

EXIT_CODES = {
    OUTCOME_APPLIED: 0,
    OUTCOME_BLOCKED: 2,
    OUTCOME_ROLLED_BACK: 3,
    OUTCOME_ROLLBACK_FAILED: 3,
}


class _SimulatedCrash(RuntimeError):
    """Test seam: aborts ``apply_dropins`` *without* inline rollback so tests
    can inspect and reconcile the interrupted on-disk state (kill -9 model)."""


# ---------------------------------------------------------------------------
# Low-level primitives (all local, all stdlib)
# ---------------------------------------------------------------------------

def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_path(path: Path) -> str | None:
    try:
        return _sha_bytes(path.read_bytes())
    except OSError:
        return None


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:  # pragma: no cover - filesystem dependent
        pass
    finally:
        os.close(fd)


def _atomic_write_bytes(path: Path, data: bytes, *, mode: int = 0o644) -> None:
    """Write ``path`` atomically via a sibling temp file + os.replace."""
    temp = path.with_name(path.name + f".tmp-{uuid.uuid4().hex[:8]}")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _state_path(root: str | os.PathLike[str], state_dir: str | os.PathLike[str] | None = None) -> Path:
    return Path(state_dir) if state_dir is not None else Path(root) / STATE_DIR_NAME


def _journal_files(state: Path) -> list[Path]:
    if not state.is_dir():
        return []
    return sorted(
        child for child in state.iterdir()
        if child.name.startswith(JOURNAL_PREFIX) and child.name.endswith(JOURNAL_SUFFIX)
    )


def _journal_payload_path(state: Path, txn_id: str) -> Path:
    return state / f"{JOURNAL_PREFIX}{txn_id}{JOURNAL_SUFFIX}"


def _write_journal(journal: dict[str, Any], journal_path: Path) -> None:
    _atomic_write_bytes(
        journal_path,
        (json.dumps(journal, sort_keys=True, indent=1) + "\n").encode("utf-8"),
    )
    _fsync_dir(journal_path.parent)


def _valid_unit_name(unit: str) -> bool:
    if not unit or unit != Path(unit).name or unit in (".", "..") or unit.startswith("."):
        return False
    return any(unit.endswith(suffix) for suffix in guard.UNIT_SUFFIXES)


def _valid_dropin_name(name: str) -> bool:
    """systemd only loads ``*.conf`` drop-ins with a *lowercase* suffix, so a
    name like ``10-a.CONF`` would be written as a silently dead file: refuse
    it. The stem must be non-empty (``.conf`` alone is not a drop-in)."""
    return (
        bool(name)
        and name == Path(name).name
        and len(name) > len(".conf")
        and name.endswith(".conf")
    )


def _validate_journal(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("journal is not an object")
    if data.get("schema") != SCHEMA:
        raise ValueError(f"unexpected journal schema: {data.get('schema')!r}")
    for key in ("txn_id", "unit", "dropin_dir"):
        if not isinstance(data.get(key), str) or not data[key]:
            raise ValueError(f"journal field {key!r} missing")
    if data.get("status") not in (STATUS_IN_PROGRESS, STATUS_COMMITTED, STATUS_ROLLBACK_FAILED):
        raise ValueError(f"journal status unknown: {data.get('status')!r}")
    if not isinstance(data.get("dir_created"), bool):
        raise ValueError("journal field 'dir_created' missing")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("journal entries missing")
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("journal entry is not an object")
        for key in ("name", "target", "new_sha256", "status"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise ValueError(f"journal entry field {key!r} missing")
        if not isinstance(entry.get("existed"), bool):
            raise ValueError("journal entry field 'existed' missing")
    return data


def _load_journal(path: Path) -> dict[str, Any]:
    try:
        return _validate_journal(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError(str(exc)) from exc


# ---------------------------------------------------------------------------
# Preflight: refuse everything before the first byte is written
# ---------------------------------------------------------------------------

def preflight(
    root: str | os.PathLike[str],
    unit: str,
    dropins: Sequence[tuple[str, str]],
    *,
    allowed_units: Sequence[str] | None = None,
    verify: bool = True,
) -> dict[str, Any]:
    """Validate one apply request without writing anything.

    Returns ``{"errors": [...], "guard": payload | None}``; empty ``errors``
    means admissible.
    """
    errors: list[str] = []
    guard_payload: dict[str, Any] | None = None
    if not _valid_unit_name(unit):
        errors.append(f"{REASON_INVALID_UNIT}: {unit!r} is not a valid unit name")
        return {"errors": errors, "guard": None}
    if not dropins:
        errors.append(f"{REASON_NO_DROPINS}: nothing to apply")
        return {"errors": errors, "guard": None}
    seen: set[str] = set()
    for name, _text in dropins:
        if not _valid_dropin_name(name) or name in seen:
            errors.append(f"{REASON_INVALID_DROPIN_NAME}: {name!r}")
        seen.add(name)
    if errors:
        return {"errors": errors, "guard": None}

    root_path = Path(root)
    base = root_path / unit
    if not base.exists():
        errors.append(f"{REASON_MISSING_UNIT}: {base} does not exist")
        return {"errors": errors, "guard": None}
    if base.is_dir():
        errors.append(f"{REASON_MISSING_UNIT}: {base} is a directory, not a unit file")
        return {"errors": errors, "guard": None}
    try:
        base_text = base.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"{REASON_UNREADABLE_UNIT}: {base}: {exc}")
        return {"errors": errors, "guard": None}

    dropin_dir = root_path / (unit + ".d")
    if dropin_dir.is_symlink():
        errors.append(f"{REASON_SYMLINK_DROPIN_DIR}: {dropin_dir}")
    elif not dropin_dir.is_dir():
        pass  # will be created during the transaction
    for name, _text in dropins:
        target = dropin_dir / name
        if target.is_symlink():
            errors.append(f"{REASON_SYMLINK_DROPIN}: {target}")
        elif target.is_dir():
            errors.append(f"{REASON_INVALID_DROPIN_NAME}: {target} is a directory")
    if errors:
        return {"errors": errors, "guard": None}

    if verify:
        layers = [(str(base), base_text)]
        layers.extend((f"<dropin:{name}>", text) for name, text in dropins)
        report = guard.analyze_unit_content(layers, name=unit, allowed_units=allowed_units)
        guard_payload = {
            "verdict": report.verdict,
            "errors": guard.report_errors(report),
        }
        if report.blocked:
            errors.extend(f"{REASON_GUARD_BLOCK}: {message}" for message in guard_payload["errors"])
    return {"errors": errors, "guard": guard_payload}


# ---------------------------------------------------------------------------
# Rollback core (shared by inline failure handling and restart recovery)
# ---------------------------------------------------------------------------

def _rollback_state(journal: dict[str, Any], state: Path, journal_path: Path) -> dict[str, Any]:
    """Reverse every journal-listed drop-in, idempotently.

    Only names present in the journal are touched. A target whose current
    content matches neither the pre-transaction nor the new hash is an
    operator edit: it is reported as a conflict and left untouched.
    """
    restored: list[str] = []
    removed: list[str] = []
    no_op: list[str] = []
    conflicts: list[str] = []
    errors: list[str] = []
    dropin_dir = Path(journal["dropin_dir"])

    for entry in reversed(list(journal["entries"])):
        name = entry["name"]
        target = Path(entry["target"])
        temp = entry.get("temp")
        if temp:
            try:
                os.unlink(temp)
            except (FileNotFoundError, NotADirectoryError):
                # Already gone, or the whole parent path ceased to be a
                # directory: the temp is unreachable either way, so it is
                # as cleaned as it can be — never fail the rollback on it.
                pass
            except OSError as exc:
                errors.append(f"{REASON_ROLLBACK_ERROR}: temp {temp}: {exc}")
        try:
            current_exists = target.is_symlink() or target.exists()
        except OSError as exc:  # pragma: no cover - exotic filesystem state
            errors.append(f"{REASON_ROLLBACK_ERROR}: {target}: {exc}")
            continue
        current_sha = _sha_path(target) if current_exists else None
        was_applied = (
            entry["status"] == ENTRY_APPLIED
            or (current_sha is not None and current_sha == entry["new_sha256"])
        )
        if not was_applied:
            if temp:
                no_op.append(name)
            continue
        if current_sha is None:
            if not entry["existed"]:
                no_op.append(name)
            elif entry.get("backup") and Path(entry["backup"]).is_file():
                try:
                    os.replace(entry["backup"], target)
                    restored.append(name)
                except OSError as exc:
                    errors.append(f"{REASON_ROLLBACK_ERROR}: restore {target}: {exc}")
            else:
                # The transaction replaced a pre-existing file that has since
                # vanished and no backup survived: the previous content is
                # unrecoverable. Never hide that as a clean no_op.
                conflicts.append(
                    f"{REASON_CONFLICT}: {target} vanished and backup unavailable, "
                    "cannot restore pre-transaction content")
            continue
        if entry["existed"]:
            if current_sha == entry.get("before_sha256"):
                no_op.append(name)
            elif current_sha != entry["new_sha256"]:
                conflicts.append(f"{REASON_CONFLICT}: {target} content unknown (operator edit?), left untouched")
            elif not entry.get("backup") or not Path(entry["backup"]).is_file():
                conflicts.append(f"{REASON_CONFLICT}: {target} backup missing, cannot restore")
            else:
                try:
                    os.replace(entry["backup"], target)
                    restored.append(name)
                except OSError as exc:
                    errors.append(f"{REASON_ROLLBACK_ERROR}: restore {target}: {exc}")
        else:  # created by this transaction
            if current_sha == entry["new_sha256"]:
                try:
                    os.unlink(target)
                    removed.append(name)
                except OSError as exc:
                    errors.append(f"{REASON_ROLLBACK_ERROR}: remove {target}: {exc}")
            else:
                conflicts.append(f"{REASON_CONFLICT}: {target} content unknown (operator edit?), left untouched")

    problems = errors + conflicts
    clean = not problems
    dir_removed = False
    if clean and journal.get("dir_created"):
        try:
            if dropin_dir.is_dir() and not any(dropin_dir.iterdir()):
                os.rmdir(dropin_dir)
                _fsync_dir(dropin_dir.parent)
                dir_removed = True
        except OSError as exc:  # pragma: no cover - best effort tidy-up
            errors.append(f"{REASON_ROLLBACK_ERROR}: rmdir {dropin_dir}: {exc}")
            clean = False
    if clean:
        backup_dir = state / f"{BACKUP_PREFIX}{journal['txn_id']}"
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
        try:
            os.unlink(journal_path)
        except FileNotFoundError:
            pass
        except OSError as exc:  # pragma: no cover - journal kept for retry
            errors.append(f"{REASON_ROLLBACK_ERROR}: journal {journal_path}: {exc}")
            clean = False
    if not clean:
        journal["status"] = STATUS_ROLLBACK_FAILED
        try:
            _write_journal(journal, journal_path)
        except OSError as exc:  # pragma: no cover - journal may be gone already
            errors.append(f"{REASON_ROLLBACK_ERROR}: journal update: {exc}")
    return {
        "ok": clean,
        "restored": sorted(restored),
        "removed": sorted(removed),
        "no_op": sorted(no_op),
        "conflicts": conflicts,
        "errors": errors,
        "dir_removed": dir_removed,
    }


def _finalize_committed(state: Path, txn_id: str, journal_path: Path) -> list[str]:
    """Finish a committed transaction: remove backups, then the journal.

    Past the commit point the apply has fully landed, so this never rolls
    anything back. A leftover failure only leaves a ``COMMITTED`` journal on
    disk, which :func:`recover` completes; the failure is returned as a
    non-fatal ``FINALIZE_ERROR`` note.
    """
    errors: list[str] = []
    backup_dir = state / f"{BACKUP_PREFIX}{txn_id}"
    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)
    try:
        os.unlink(journal_path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        errors.append(
            f"{REASON_FINALIZE}: journal {journal_path}: {exc}; left for recover()")
    return errors


# ---------------------------------------------------------------------------
# Transactional apply
# ---------------------------------------------------------------------------

def apply_dropins(
    root: str | os.PathLike[str],
    unit: str,
    dropins: Sequence[tuple[str, str]],
    *,
    state_dir: str | os.PathLike[str] | None = None,
    allowed_units: Sequence[str] | None = None,
    verify: bool = True,
    _fail_after: int | None = None,
    _crash_after: int | None = None,
) -> dict[str, Any]:
    """Atomically apply ``[(dropin-name, content), ...]`` to ``<root>/<unit>.d/``.

    All-or-nothing: preflight refuses the whole request before any write, and
    any error *before the commit point* triggers a full rollback with the
    outcome reported in the ``rollback`` block. ``ok=True`` is returned only
    for a completed apply. Past the commit point the apply stands: a leftover
    cleanup failure is reported as a non-fatal ``FINALIZE_ERROR`` note in
    ``errors`` (journal kept for :func:`recover`) and never undoes applied
    drop-ins.

    ``_fail_after``/``_crash_after`` are test seams: they abort after N applied
    entries — the first through the real rollback path, the second by leaving
    the interrupted state on disk for :func:`recover`.
    """
    root_path = Path(root)
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "systemctl_executed": SYSTEMCTL_EXECUTED,
        "unit": unit,
        "txn_id": None,
        "ok": False,
        "outcome": OUTCOME_BLOCKED,
        "changed": [],
        "errors": [],
        "guard": None,
        "rollback": None,
    }
    check = preflight(root_path, unit, dropins, allowed_units=allowed_units, verify=verify)
    result["guard"] = check["guard"]
    if check["errors"]:
        result["errors"] = list(check["errors"])
        return result

    dropin_dir = root_path / (unit + ".d")
    state = _state_path(root_path, state_dir)
    journal: dict[str, Any] | None = None
    journal_path: Path | None = None
    try:
        state.mkdir(parents=True, exist_ok=True)
        txn_id = uuid.uuid4().hex[:16]
        result["txn_id"] = txn_id
        entries: list[dict[str, Any]] = []
        for index, (name, text) in enumerate(dropins):
            target = dropin_dir / name
            existed = target.is_file() and not target.is_symlink()
            entries.append({
                "index": index,
                "name": name,
                "target": str(target),
                "existed": existed,
                "before_sha256": _sha_path(target) if existed else None,
                "new_sha256": _sha_bytes(text.encode("utf-8")),
                "backup": str(state / f"{BACKUP_PREFIX}{txn_id}" / str(index)) if existed else None,
                "temp": str(dropin_dir / f"{name}{TEMP_INFIX}{txn_id}"),
                "status": ENTRY_PENDING,
            })
        # Decide directory ownership and journal it BEFORE the mkdir: from the
        # moment the journal is durable, dir_created is never in doubt, so a
        # crash between this write and the mkdir (or right after it) leaves a
        # recoverable state instead of an orphan empty <unit>.d.
        dir_created = not dropin_dir.is_dir()
        journal = {
            "schema": SCHEMA,
            "txn_id": txn_id,
            "unit": unit,
            "root": str(root_path),
            "dropin_dir": str(dropin_dir),
            "status": STATUS_IN_PROGRESS,
            "dir_created": dir_created,
            "entries": entries,
        }
        journal_path = _journal_payload_path(state, txn_id)
        _write_journal(journal, journal_path)

        if dir_created:
            dropin_dir.mkdir(parents=True, exist_ok=False)

        for index, (name, text) in enumerate(dropins):
            entry = entries[index]
            target = Path(entry["target"])
            if entry["existed"]:
                backup = Path(str(entry["backup"]))
                backup.parent.mkdir(parents=True, exist_ok=True)
                backup.write_bytes(target.read_bytes())
                _fsync_dir(backup.parent)
                entry["status"] = ENTRY_BACKED_UP
                _write_journal(journal, journal_path)
            data = text.encode("utf-8")
            temp = Path(str(entry["temp"]))
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, target)
            _fsync_dir(dropin_dir)
            entry["status"] = ENTRY_APPLIED
            _write_journal(journal, journal_path)
            if _fail_after is not None and index + 1 == _fail_after:
                raise OSError(f"injected failure after applying {name!r}")
            if _crash_after is not None and index + 1 == _crash_after:
                raise _SimulatedCrash(f"simulated interruption after applying {name!r}")

        journal["status"] = STATUS_COMMITTED
        _write_journal(journal, journal_path)
        # Commit point reached: from here on the apply has succeeded, so a
        # cleanup failure only leaves a COMMITTED journal for recover() to
        # finish — it must never roll back applied drop-ins.
        result["errors"] = _finalize_committed(state, txn_id, journal_path)
        _fsync_dir(state)
        _fsync_dir(dropin_dir)
        result["ok"] = True
        result["outcome"] = OUTCOME_APPLIED
        result["changed"] = [name for name, _text in dropins]
        return result
    except _SimulatedCrash:
        # Interruption model: the journal and partial state stay on disk so
        # recover() can reconcile them after a restart.
        raise
    except Exception as exc:  # noqa: BLE001 - any apply error triggers rollback
        result["errors"].append(f"{REASON_APPLY_ERROR}: {exc}")
        if journal_path is not None and journal_path.exists():
            try:
                durable_commit = (
                    _load_journal(journal_path)["status"] == STATUS_COMMITTED)
            except ValueError:  # pragma: no cover - unreadable: roll back
                durable_commit = False
            if durable_commit:  # pragma: no cover - the commit tail above
                # already absorbs its own failures: defensive only. The
                # commit is durable, so finish, never undo applied files.
                result["errors"].extend(
                    _finalize_committed(state, str(journal["txn_id"]), journal_path))
                result["ok"] = True
                result["outcome"] = OUTCOME_APPLIED
                result["changed"] = [name for name, _text in dropins]
                return result
        rollback_report: dict[str, Any]
        if journal is not None and journal_path is not None and journal_path.exists():
            rollback_report = _rollback_state(journal, state, journal_path)
        else:
            # Nothing durable was journaled, so this transaction created
            # nothing: the mkdir only ever runs after the journal records
            # dir_created. The drop-in directory must therefore NOT be
            # touched here, even when it exists and is empty — a pre-existing
            # <unit>.d belongs to the operator, not to us.
            rollback_report = {
                "ok": True, "restored": [], "removed": [], "no_op": [],
                "conflicts": [], "errors": [], "dir_removed": False,
            }
        result["rollback"] = rollback_report
        result["outcome"] = (
            OUTCOME_ROLLED_BACK if rollback_report["ok"] else OUTCOME_ROLLBACK_FAILED
        )
        result["ok"] = False
        return result


# ---------------------------------------------------------------------------
# Restart reconciliation
# ---------------------------------------------------------------------------

def recover(
    root: str | os.PathLike[str],
    *,
    state_dir: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Reconcile every leftover journal left by an interrupted apply.

    Idempotent: after the first call has converged the state there are no
    journals left, so later calls report ``clean`` without touching anything.
    Committed-but-unfinalized journals are completed (their drop-ins stay);
    in-progress or failed journals are reversed entry by entry, only within
    the journal's own file list.
    """
    state = _state_path(root, state_dir)
    results: list[dict[str, Any]] = []
    for journal_path in _journal_files(state):
        try:
            journal = _load_journal(journal_path)
        except ValueError as exc:
            results.append({
                "txn_id": journal_path.stem,
                "unit": None,
                "action": ACTION_ERROR,
                "ok": False,
                "errors": [f"{REASON_MALFORMED_JOURNAL}: {journal_path}: {exc}"],
            })
            continue
        if journal["status"] == STATUS_COMMITTED:
            errors: list[str] = []
            backup_dir = state / f"{BACKUP_PREFIX}{journal['txn_id']}"
            if backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)
            try:
                os.unlink(journal_path)
            except OSError as exc:  # pragma: no cover - retried next recover
                errors.append(f"{REASON_ROLLBACK_ERROR}: journal {journal_path}: {exc}")
            results.append({
                "txn_id": journal["txn_id"],
                "unit": journal["unit"],
                "action": ACTION_COMMIT_COMPLETED,
                "ok": not errors,
                "restored": [],
                "removed": [],
                "errors": errors,
            })
            continue
        report = _rollback_state(journal, state, journal_path)
        results.append({
            "txn_id": journal["txn_id"],
            "unit": journal["unit"],
            "action": ACTION_ROLLED_BACK if report["ok"] else ACTION_ROLLBACK_INCOMPLETE,
            "ok": report["ok"],
            "restored": report["restored"],
            "removed": report["removed"],
            "conflicts": report["conflicts"],
            "errors": report["errors"],
        })
    pending = [journal.name for journal in _journal_files(state)]
    clean = all(item["ok"] for item in results) and not pending
    return {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "systemctl_executed": SYSTEMCTL_EXECUTED,
        "state_dir": str(state),
        "results": results,
        "pending": pending,
        "counts": {
            "reconciled": sum(1 for item in results if item["ok"]),
            "failed": sum(1 for item in results if not item["ok"]),
            "pending": len(pending),
        },
        "clean": clean,
    }


def status_report(
    root: str | os.PathLike[str],
    *,
    state_dir: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Read-only view of outstanding transactions (never mutates anything)."""
    state = _state_path(root, state_dir)
    pending: list[dict[str, Any]] = []
    malformed: list[str] = []
    for journal_path in _journal_files(state):
        try:
            pending.append(_load_journal(journal_path))
        except ValueError:
            malformed.append(str(journal_path))
    return {
        "schema": SCHEMA,
        "systemctl_executed": SYSTEMCTL_EXECUTED,
        "state_dir": str(state),
        "pending": pending,
        "malformed": malformed,
    }


# ---------------------------------------------------------------------------
# CLI (local files only; mirrors guard module exit-code style)
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``apply`` / ``recover`` / ``status`` on a unit tree root.

    Exit codes: 0 applied/recovered/ok, 2 blocked preflight, 3 rolled back or
    rollback incomplete, 4 usage error.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in ("apply", "recover", "status"):
        print(
            "usage: v27_dropin_guard_rollback_recovery.py apply --root R --unit U "
            "[--state-dir S] [--allow a,b] --dropin NAME=PATH [--dropin ...]\n"
            "       v27_dropin_guard_rollback_recovery.py recover --root R [--state-dir S]\n"
            "       v27_dropin_guard_rollback_recovery.py status --root R [--state-dir S]",
            file=sys.stderr,
        )
        return 4
    command = args[0]
    root: str | None = None
    unit: str | None = None
    state_dir: str | None = None
    allowed: list[str] | None = None
    pairs: list[str] = []
    index = 1
    while index < len(args):
        arg = args[index]
        if arg in ("--root", "--unit", "--state-dir", "--allow", "--dropin"):
            if index + 1 >= len(args):
                print(f"{arg} needs a value", file=sys.stderr)
                return 4
            value = args[index + 1]
            if arg == "--root":
                root = value
            elif arg == "--unit":
                unit = value
            elif arg == "--state-dir":
                state_dir = value
            elif arg == "--allow":
                allowed = [token for token in value.split(",") if token]
            else:
                pairs.append(value)
            index += 2
            continue
        print(f"unknown option: {arg}", file=sys.stderr)
        return 4
    if root is None:
        print("--root is required", file=sys.stderr)
        return 4
    if command == "apply":
        if unit is None or not pairs:
            print("apply needs --unit and at least one --dropin NAME=PATH", file=sys.stderr)
            return 4
        dropins: list[tuple[str, str]] = []
        for pair in pairs:
            if "=" not in pair:
                print(f"--dropin expects NAME=PATH: {pair!r}", file=sys.stderr)
                return 4
            name, source = pair.split("=", 1)
            try:
                dropins.append((name, Path(source).read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError) as exc:
                print(f"cannot read drop-in source: {exc}", file=sys.stderr)
                return 4
        result = apply_dropins(
            root, unit, dropins, state_dir=state_dir, allowed_units=allowed,
        )
        print(json.dumps(result, sort_keys=True))
        return EXIT_CODES[result["outcome"]]
    if command == "recover":
        report = recover(root, state_dir=state_dir)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["clean"] else 3
    report = status_report(root, state_dir=state_dir)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI wrapper
    raise SystemExit(main())
