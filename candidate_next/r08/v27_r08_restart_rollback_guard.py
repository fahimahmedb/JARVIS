"""Crash-safe, reversible systemd drop-in updates (V27 R08 DEV candidate).

The guard updates exactly one caller-supplied drop-in file.  It never calls
``systemctl`` and never selects a production path by itself.  A transaction
directory contains the pre-change backup, staged content and a small JSON
journal.  The target is changed only with :func:`os.replace`, after both the
backup and staged content have been hash-verified.

Recovery is deliberately journal-driven and idempotent:

* ``PREPARED`` means that apply may still be committed safely.  If the target
  already has the staged hash, recovery only finalizes the journal.
* ``APPLIED`` is stable; restart is a no-op and rollback remains possible.
* ``ROLLBACK_PREPARED`` is resumed by restoring the verified backup.  If the
  old bytes are already present, recovery only finalizes the journal.
* ``ROLLED_BACK`` and ``ABORTED`` are terminal.  In particular, restart never
  reapplies staged content after a completed rollback.

All journal/audit records are canonical JSON without clocks, random identifiers
or process identifiers.  This module is a local DEV candidate, not a product
qualification claim.  References: PRODUCT:F03 and PRODUCT:F07.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

SCHEMA = "jarvis.v27_r08_restart_rollback_guard/1"
AUDIT_SCHEMA = "jarvis.v27_r08_rollback_audit/1"
SOURCE_REFS = ("PRODUCT:F03", "PRODUCT:F07")
SYSTEMCTL_EXECUTED = False

STATE_PREPARED = "PREPARED"
STATE_APPLIED = "APPLIED"
STATE_ROLLBACK_PREPARED = "ROLLBACK_PREPARED"
STATE_ROLLED_BACK = "ROLLED_BACK"
STATE_ABORTED = "ABORTED"
_STATES = frozenset({
    STATE_PREPARED,
    STATE_APPLIED,
    STATE_ROLLBACK_PREPARED,
    STATE_ROLLED_BACK,
    STATE_ABORTED,
})

CRASH_AFTER_PREPARE = "after_prepare"
CRASH_AFTER_REPLACE = "after_replace"
CRASH_AFTER_ROLLBACK_PREPARE = "after_rollback_prepare"
CRASH_AFTER_ROLLBACK_REPLACE = "after_rollback_replace"
_CRASH_POINTS = frozenset({
    CRASH_AFTER_PREPARE,
    CRASH_AFTER_REPLACE,
    CRASH_AFTER_ROLLBACK_PREPARE,
    CRASH_AFTER_ROLLBACK_REPLACE,
})

_JOURNAL_NAME = "journal.json"
_BACKUP_NAME = "backup.bin"
_STAGE_NAME = "staged.bin"
_RESTORE_NAME = "restore.bin"
_AUDIT_NAME = "rollback-audit.json"
_HEX = frozenset("0123456789abcdef")


class GuardError(ValueError):
    """A stable refusal code and human-readable detail."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class SimulatedCrash(RuntimeError):
    """Explicit test-only interruption at a durable transaction boundary."""

    def __init__(self, phase: str):
        super().__init__(f"simulated crash: {phase}")
        self.phase = phase


@dataclass(frozen=True)
class Result:
    """Public operation result; ``exit_code`` is suitable for a CLI."""

    ok: bool
    status: str
    reason: str | None
    journal: dict[str, Any] | None
    audit_path: str | None = None

    @property
    def exit_code(self) -> int:
        return 0 if self.ok else 2

    def to_payload(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "status": self.status,
            "reason": self.reason,
            "exit_code": self.exit_code,
            "journal": self.journal,
            "audit_path": self.audit_path,
            "systemctl_executed": SYSTEMCTL_EXECUTED,
        }


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return (json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    ) + "\n").encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _valid_hash(value: Any, *, nullable: bool = False) -> bool:
    if value is None:
        return nullable
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in _HEX for character in value)
    )


def _atomic_write(path: Path, data: bytes) -> None:
    """Write and durably replace one transaction/journal file."""
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _read_regular(path: Path, reason: str) -> bytes:
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise GuardError(reason, f"missing file: {path}") from exc
    except OSError as exc:
        raise GuardError(reason, f"cannot stat file {path}: {exc}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise GuardError(reason, f"not a regular file: {path}")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise GuardError(reason, f"cannot read file {path}: {exc}") from exc


def _file_state(path: Path) -> tuple[bool, str | None]:
    """Return ``(exists, sha256)`` without following a symlink."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False, None
    except OSError as exc:
        raise GuardError("TARGET_UNREADABLE", f"cannot stat target {path}: {exc}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise GuardError("TARGET_NOT_REGULAR", f"target is not a regular file: {path}")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise GuardError("TARGET_UNREADABLE", f"cannot read target {path}: {exc}") from exc
    return True, _sha256(data)


def _paths(target: str | os.PathLike[str], transaction_dir: str | os.PathLike[str]) -> tuple[Path, Path]:
    target_path = Path(target).absolute()
    transaction_path = Path(transaction_dir).absolute()
    if target_path == transaction_path or transaction_path in target_path.parents:
        raise GuardError(
            "UNSAFE_TRANSACTION_LAYOUT",
            "the target must be outside the transaction directory",
        )
    if not target_path.parent.is_dir():
        raise GuardError("TARGET_PARENT_MISSING", f"missing parent: {target_path.parent}")
    try:
        transaction_path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise GuardError("TRANSACTION_UNWRITABLE", str(exc)) from exc
    if transaction_path.is_symlink() or not transaction_path.is_dir():
        raise GuardError(
            "TRANSACTION_NOT_DIRECTORY",
            f"not a real directory: {transaction_path}",
        )
    return target_path, transaction_path


def _journal_path(transaction_path: Path) -> Path:
    return transaction_path / _JOURNAL_NAME


def _operation_id(target: Path, initial_exists: bool, initial_hash: str | None, applied_hash: str) -> str:
    identity = _canonical_json({
        "target": str(target),
        "initial_exists": initial_exists,
        "initial_sha256": initial_hash,
        "applied_sha256": applied_hash,
    })
    return _sha256(identity)


def _new_journal(target: Path, initial_exists: bool, initial_hash: str | None, applied_hash: str) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "operation_id": _operation_id(target, initial_exists, initial_hash, applied_hash),
        "target": str(target),
        "state": STATE_PREPARED,
        "initial_exists": initial_exists,
        "initial_sha256": initial_hash,
        "applied_sha256": applied_hash,
        "backup_required": initial_exists,
        "backup_sha256": initial_hash,
        "reason": None,
        "events": [{"sequence": 1, "event": "PREPARED", "reason": None}],
    }


def _validate_journal(journal: Any, target: Path) -> dict[str, Any]:
    if not isinstance(journal, dict) or journal.get("schema") != SCHEMA:
        raise GuardError("JOURNAL_INVALID", "wrong JSON object or schema")
    required = {
        "source_refs", "operation_id", "target", "state", "initial_exists",
        "initial_sha256", "applied_sha256", "backup_required", "backup_sha256",
        "reason", "events",
    }
    if set(journal) != {"schema", *required}:
        raise GuardError("JOURNAL_INVALID", "missing or unexpected journal fields")
    if journal["source_refs"] != list(SOURCE_REFS):
        raise GuardError("JOURNAL_INVALID", "source references do not match")
    if journal["target"] != str(target):
        raise GuardError("JOURNAL_TARGET_MISMATCH", "transaction belongs to another target")
    if journal["state"] not in _STATES:
        raise GuardError("JOURNAL_INVALID", "unknown transaction state")
    if not isinstance(journal["initial_exists"], bool):
        raise GuardError("JOURNAL_INVALID", "initial_exists must be boolean")
    if journal["backup_required"] is not journal["initial_exists"]:
        raise GuardError("JOURNAL_INVALID", "backup requirement is inconsistent")
    if not _valid_hash(journal["initial_sha256"], nullable=True):
        raise GuardError("JOURNAL_INVALID", "invalid initial hash")
    if not _valid_hash(journal["applied_sha256"]):
        raise GuardError("JOURNAL_INVALID", "invalid applied hash")
    if not _valid_hash(journal["backup_sha256"], nullable=True):
        raise GuardError("JOURNAL_INVALID", "invalid backup hash")
    if journal["initial_exists"] != (journal["initial_sha256"] is not None):
        raise GuardError("JOURNAL_INVALID", "initial existence/hash mismatch")
    if journal["backup_sha256"] != journal["initial_sha256"]:
        raise GuardError("JOURNAL_INVALID", "backup hash does not match initial hash")
    expected_id = _operation_id(
        target,
        journal["initial_exists"],
        journal["initial_sha256"],
        journal["applied_sha256"],
    )
    if journal["operation_id"] != expected_id:
        raise GuardError("JOURNAL_INVALID", "operation identifier does not match content")
    if journal["reason"] is not None and not isinstance(journal["reason"], str):
        raise GuardError("JOURNAL_INVALID", "reason must be text or null")
    events = journal["events"]
    if not isinstance(events, list) or not events:
        raise GuardError("JOURNAL_INVALID", "events must be a non-empty list")
    for index, event in enumerate(events, start=1):
        if (
            not isinstance(event, dict)
            or set(event) != {"sequence", "event", "reason"}
            or event["sequence"] != index
            or not isinstance(event["event"], str)
            or not event["event"]
            or (event["reason"] is not None and not isinstance(event["reason"], str))
        ):
            raise GuardError("JOURNAL_INVALID", f"invalid event at sequence {index}")
    if journal["state"] == STATE_ABORTED and not journal["reason"]:
        raise GuardError("JOURNAL_INVALID", "aborted journal needs a reason")
    return journal


def _load_journal(transaction_path: Path, target: Path) -> dict[str, Any]:
    path = _journal_path(transaction_path)
    data = _read_regular(path, "JOURNAL_MISSING")
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GuardError("JOURNAL_INVALID", f"invalid canonical JSON: {exc}") from exc
    return _validate_journal(payload, target)


def _write_journal(transaction_path: Path, journal: dict[str, Any]) -> None:
    _atomic_write(_journal_path(transaction_path), _canonical_json(journal))


def _transition(transaction_path: Path, journal: dict[str, Any], state: str, event: str, reason: str | None = None) -> dict[str, Any]:
    updated = dict(journal)
    updated["state"] = state
    updated["reason"] = reason
    updated["events"] = [*journal["events"], {
        "sequence": len(journal["events"]) + 1,
        "event": event,
        "reason": reason,
    }]
    _write_journal(transaction_path, updated)
    return updated


def _verify_backup(transaction_path: Path, journal: dict[str, Any]) -> None:
    if not journal["backup_required"]:
        return
    backup = transaction_path / _BACKUP_NAME
    try:
        data = _read_regular(backup, "MISSING_BACKUP")
    except GuardError as exc:
        if exc.reason == "MISSING_BACKUP":
            raise
        raise GuardError("BACKUP_HASH_MISMATCH", exc.detail) from exc
    if _sha256(data) != journal["backup_sha256"]:
        raise GuardError("BACKUP_HASH_MISMATCH", "backup bytes differ from the pre-change hash")


def _verify_stage(transaction_path: Path, journal: dict[str, Any], name: str = _STAGE_NAME) -> None:
    try:
        data = _read_regular(transaction_path / name, "PARTIAL_WRITE")
    except GuardError as exc:
        raise GuardError("PARTIAL_WRITE", exc.detail) from exc
    expected = journal["applied_sha256"] if name == _STAGE_NAME else journal["initial_sha256"]
    if _sha256(data) != expected:
        raise GuardError("PARTIAL_WRITE", f"staged content hash mismatch in {name}")


def _matches(journal: dict[str, Any], current: tuple[bool, str | None], initial: bool) -> bool:
    if initial:
        return current == (journal["initial_exists"], journal["initial_sha256"])
    return current == (True, journal["applied_sha256"])


def _failure(journal: dict[str, Any] | None, reason: str, status: str = "ERROR") -> Result:
    return Result(False, status, reason, journal)


def _abort(transaction_path: Path, journal: dict[str, Any], reason: str) -> Result:
    aborted = _transition(transaction_path, journal, STATE_ABORTED, "ABORTED", reason)
    return _failure(aborted, reason, STATE_ABORTED)


def _maybe_crash(requested: str | None, phase: str) -> None:
    if requested == phase:
        raise SimulatedCrash(phase)


def _commit_apply(target: Path, transaction_path: Path, journal: dict[str, Any], crash_at: str | None, recovered: bool) -> Result:
    current = _file_state(target)
    if _matches(journal, current, initial=False):
        # A crash happened after os.replace but before the APPLIED journal write.
        _verify_backup(transaction_path, journal)
        final = _transition(transaction_path, journal, STATE_APPLIED, "APPLY_FINALIZED")
        return Result(True, STATE_APPLIED, None, final)
    if not _matches(journal, current, initial=True):
        return _abort(transaction_path, journal, "TARGET_CHANGED")
    try:
        _verify_backup(transaction_path, journal)
        _verify_stage(transaction_path, journal)
        # Close the validation/replace window as far as a stdlib-only DEV guard
        # can: recheck the target immediately before its sole mutation.
        if not _matches(journal, _file_state(target), initial=True):
            raise GuardError("TARGET_CHANGED", "target changed during pre-commit validation")
    except GuardError as exc:
        return _abort(transaction_path, journal, exc.reason)
    os.replace(transaction_path / _STAGE_NAME, target)
    _maybe_crash(crash_at, CRASH_AFTER_REPLACE)
    final = _transition(
        transaction_path,
        journal,
        STATE_APPLIED,
        "APPLY_RECOVERED" if recovered else "APPLY_COMMITTED",
    )
    return Result(True, STATE_APPLIED, None, final)


def apply_dropin(target: str | os.PathLike[str], content: bytes, transaction_dir: str | os.PathLike[str], *, crash_at: str | None = None) -> Result:
    """Prepare and atomically apply ``content`` to one drop-in target.

    ``crash_at`` is an explicit deterministic test hook.  Failures found during
    pre-commit validation return ``exit_code == 2`` and leave target bytes
    untouched.  Existing journals are never silently replaced.
    """
    if not isinstance(content, bytes):
        raise GuardError("CONTENT_NOT_BYTES", "content must be bytes")
    if crash_at is not None and crash_at not in _CRASH_POINTS:
        raise GuardError("INVALID_CRASH_POINT", crash_at)
    target_path, transaction_path = _paths(target, transaction_dir)
    if _journal_path(transaction_path).exists():
        journal = _load_journal(transaction_path, target_path)
        if journal["state"] == STATE_APPLIED and journal["applied_sha256"] == _sha256(content):
            return restart(target_path, transaction_path)
        if journal["state"] == STATE_ROLLED_BACK:
            return _failure(journal, "STALE_CHANGE_REFUSED", STATE_ROLLED_BACK)
        return _failure(journal, "TRANSACTION_ALREADY_EXISTS", journal["state"])

    initial_exists, initial_hash = _file_state(target_path)
    applied_hash = _sha256(content)
    journal = _new_journal(target_path, initial_exists, initial_hash, applied_hash)
    if initial_exists:
        backup_data = _read_regular(target_path, "TARGET_UNREADABLE")
        _atomic_write(transaction_path / _BACKUP_NAME, backup_data)
        _verify_backup(transaction_path, journal)
    _atomic_write(transaction_path / _STAGE_NAME, content)
    _verify_stage(transaction_path, journal)
    _write_journal(transaction_path, journal)
    _maybe_crash(crash_at, CRASH_AFTER_PREPARE)
    return _commit_apply(target_path, transaction_path, journal, crash_at, recovered=False)


def _rollback_audit(journal: dict[str, Any]) -> dict[str, Any]:
    target = journal["target"]
    initial = {"exists": journal["initial_exists"], "sha256": journal["initial_sha256"]}
    return {
        "schema": AUDIT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "operation_id": journal["operation_id"],
        "status": STATE_ROLLED_BACK,
        "target": target,
        "pre_change_files": {target: journal["initial_sha256"]},
        "post_rollback_files": {target: journal["initial_sha256"]},
        "initial": initial,
        "applied_sha256": journal["applied_sha256"],
        "backup_sha256": journal["backup_sha256"],
        "final": dict(initial),
        "events": journal["events"],
    }


def _emit_audit(transaction_path: Path, journal: dict[str, Any]) -> tuple[dict[str, Any], str]:
    audit = _rollback_audit(journal)
    path = transaction_path / _AUDIT_NAME
    _atomic_write(path, _canonical_json(audit))
    return audit, str(path)


def _finish_rollback(transaction_path: Path, journal: dict[str, Any], event: str) -> Result:
    final = _transition(transaction_path, journal, STATE_ROLLED_BACK, event)
    _audit, audit_path = _emit_audit(transaction_path, final)
    return Result(True, STATE_ROLLED_BACK, None, final, audit_path)


def _commit_rollback(target: Path, transaction_path: Path, journal: dict[str, Any], crash_at: str | None, recovered: bool) -> Result:
    current = _file_state(target)
    if _matches(journal, current, initial=True):
        # Restore completed before the crash; only the terminal record remains.
        return _finish_rollback(transaction_path, journal, "ROLLBACK_FINALIZED")
    if not _matches(journal, current, initial=False):
        return _failure(journal, "TARGET_CHANGED", journal["state"])
    try:
        _verify_backup(transaction_path, journal)
        if journal["initial_exists"]:
            _verify_stage(transaction_path, journal, _RESTORE_NAME)
        if not _matches(journal, _file_state(target), initial=False):
            raise GuardError("TARGET_CHANGED", "target changed during rollback validation")
    except GuardError as exc:
        return _failure(journal, exc.reason, journal["state"])

    if journal["initial_exists"]:
        os.replace(transaction_path / _RESTORE_NAME, target)
    else:
        target.unlink()
    _maybe_crash(crash_at, CRASH_AFTER_ROLLBACK_REPLACE)
    return _finish_rollback(
        transaction_path,
        journal,
        "ROLLBACK_RECOVERED" if recovered else "ROLLBACK_COMMITTED",
    )


def rollback(target: str | os.PathLike[str], transaction_dir: str | os.PathLike[str], *, crash_at: str | None = None) -> Result:
    """Restore exact pre-change bytes and emit a canonical rollback audit."""
    if crash_at is not None and crash_at not in _CRASH_POINTS:
        raise GuardError("INVALID_CRASH_POINT", crash_at)
    target_path, transaction_path = _paths(target, transaction_dir)
    try:
        journal = _load_journal(transaction_path, target_path)
    except GuardError as exc:
        return _failure(None, exc.reason)
    if journal["state"] == STATE_ROLLED_BACK:
        if not _matches(journal, _file_state(target_path), initial=True):
            return _failure(journal, "TARGET_CHANGED", STATE_ROLLED_BACK)
        audit_path = transaction_path / _AUDIT_NAME
        if not audit_path.exists():
            _audit, path = _emit_audit(transaction_path, journal)
        else:
            path = str(audit_path)
        return Result(True, STATE_ROLLED_BACK, None, journal, path)
    if journal["state"] != STATE_APPLIED:
        return _failure(journal, "APPLY_NOT_COMPLETED", journal["state"])
    if not _matches(journal, _file_state(target_path), initial=False):
        return _failure(journal, "TARGET_CHANGED", STATE_APPLIED)
    try:
        # A missing/partial backup is detected before even the rollback journal
        # transition, and always before target mutation.
        _verify_backup(transaction_path, journal)
        if journal["initial_exists"]:
            backup_data = _read_regular(transaction_path / _BACKUP_NAME, "MISSING_BACKUP")
            _atomic_write(transaction_path / _RESTORE_NAME, backup_data)
            _verify_stage(transaction_path, journal, _RESTORE_NAME)
    except GuardError as exc:
        return _failure(journal, exc.reason, STATE_APPLIED)
    prepared = _transition(
        transaction_path, journal, STATE_ROLLBACK_PREPARED, "ROLLBACK_PREPARED",
    )
    _maybe_crash(crash_at, CRASH_AFTER_ROLLBACK_PREPARE)
    return _commit_rollback(target_path, transaction_path, prepared, crash_at, recovered=False)


def restart(target: str | os.PathLike[str], transaction_dir: str | os.PathLike[str]) -> Result:
    """Recover an interrupted operation; terminal states are strict no-ops."""
    target_path, transaction_path = _paths(target, transaction_dir)
    try:
        journal = _load_journal(transaction_path, target_path)
    except GuardError as exc:
        return _failure(None, exc.reason)
    state = journal["state"]
    if state == STATE_PREPARED:
        return _commit_apply(target_path, transaction_path, journal, None, recovered=True)
    if state == STATE_APPLIED:
        if not _matches(journal, _file_state(target_path), initial=False):
            return _failure(journal, "TARGET_CHANGED", STATE_APPLIED)
        return Result(True, STATE_APPLIED, None, journal)
    if state == STATE_ROLLBACK_PREPARED:
        return _commit_rollback(target_path, transaction_path, journal, None, recovered=True)
    if state == STATE_ROLLED_BACK:
        if not _matches(journal, _file_state(target_path), initial=True):
            return _failure(journal, "TARGET_CHANGED", STATE_ROLLED_BACK)
        # Do not even rewrite the journal/audit: stale staged content cannot be
        # reapplied by an arbitrary number of restarts.
        audit_path = transaction_path / _AUDIT_NAME
        return Result(True, STATE_ROLLED_BACK, None, journal, str(audit_path))
    if state == STATE_ABORTED:
        return _failure(journal, journal["reason"] or "ABORTED", STATE_ABORTED)
    return _failure(journal, "JOURNAL_INVALID")  # defensive; validation rejects first


def read_rollback_audit(transaction_dir: str | os.PathLike[str]) -> dict[str, Any]:
    """Read and schema-check the deterministic audit without changing anything."""
    transaction_path = Path(transaction_dir).absolute()
    data = _read_regular(transaction_path / _AUDIT_NAME, "AUDIT_MISSING")
    try:
        audit = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GuardError("AUDIT_INVALID", str(exc)) from exc
    if not isinstance(audit, dict) or audit.get("schema") != AUDIT_SCHEMA:
        raise GuardError("AUDIT_INVALID", "wrong audit schema")
    if audit.get("status") != STATE_ROLLED_BACK:
        raise GuardError("AUDIT_INVALID", "audit is not terminal")
    return audit


def main(argv: Sequence[str] | None = None) -> int:
    """Small explicit CLI; every non-success result has a non-zero exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(args) == 6 and args[0] == "apply" and args[2] == "--content-file" and args[4] == "--transaction":
            target, source, transaction = args[1], args[3], args[5]
            content = _read_regular(Path(source), "CONTENT_UNREADABLE")
            result = apply_dropin(target, content, transaction)
        elif len(args) == 4 and args[0] in {"restart", "rollback"} and args[2] == "--transaction":
            operation = restart if args[0] == "restart" else rollback
            result = operation(args[1], args[3])
        else:
            raise GuardError(
                "USAGE",
                "apply TARGET --content-file SOURCE --transaction DIR; "
                "restart|rollback TARGET --transaction DIR",
            )
    except SimulatedCrash as exc:
        print(f"SIMULATED_CRASH: {exc.phase}", file=sys.stderr)
        return 4
    except (GuardError, OSError) as exc:
        reason = exc.reason if isinstance(exc, GuardError) else "IO_ERROR"
        print(f"{reason}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result.to_payload(), sort_keys=True, separators=(",", ":")))
    return result.exit_code


if __name__ == "__main__":  # pragma: no cover - CLI wrapper
    raise SystemExit(main())
