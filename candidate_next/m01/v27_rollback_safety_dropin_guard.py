"""Transactional rollback and restart recovery for systemd drop-ins (DEV).

This module adds a mutation-safety envelope around
:mod:`v27_systemd_dropin_guard`; it does not replace its static analyzer.
All writes are confined to a caller-supplied fixture/workspace root.  The
module never invokes ``systemctl`` or another process and has no production
path default.

Protocol
========
1. Validate every proposed fragment and the *complete final unit view* before
   creating transaction state.
2. Capture every destination, including absent files, in a journal and write
   owned, digest-checked backups before the first destination replacement.
3. Replace destinations atomically.  An ordinary apply failure restores all
   destinations, including file bytes and metadata, and removes new files.
4. A crash may leave an ``applying`` journal.  :meth:`DropinApplyGuard.recover`
   authenticates the journal shape, backup bytes/ownership and current target
   state, re-runs the static guard against current unit content, and only then
   resumes.  A guard rejection rolls back instead of completing the apply.
5. Rollback prevalidates *all* backups and destinations before changing any
   destination.  A corrupt/wrong-owned backup therefore aborts the whole
   rollback rather than producing a partially restored unit.

Only local, reversible fixture mutations are represented here.  No product,
native-systemd, or production qualification is claimed.

References: PRODUCT:F03, PRODUCT:F04.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import v27_systemd_dropin_guard as static_guard

SCHEMA = "jarvis.v27_rollback_safety_dropin_guard/1"
JOURNAL_SCHEMA = "jarvis.v27_rollback_safety_dropin_guard.journal/1"
SOURCE_REFS = ("PRODUCT:F03", "PRODUCT:F04")
SYSTEMCTL_EXECUTED = False

STATUS_APPLIED = "APPLIED"
STATUS_RECOVERED = "RECOVERED"
STATUS_ROLLED_BACK = "ROLLED_BACK"
STATUS_NO_ACTIVE = "NO_ACTIVE_TRANSACTION"

REASON_INVALID_INPUT = "INVALID_INPUT"
REASON_ACTIVE_TRANSACTION = "ACTIVE_TRANSACTION"
REASON_SYMLINK_ESCAPE = "SYMLINK_ESCAPE"
REASON_UNSAFE_FILE = "UNSAFE_FILE_TYPE"
REASON_UNSAFE_OWNER = "UNSAFE_OWNERSHIP"
REASON_UNSAFE_DIRECTORY = "UNSAFE_DIRECTORY"
REASON_GUARD_REJECTED = "GUARD_REJECTED"
REASON_TARGET_DRIFT = "TARGET_STATE_DRIFT"
REASON_BACKUP_DIGEST = "BACKUP_DIGEST_MISMATCH"
REASON_BACKUP_OWNER = "BACKUP_OWNERSHIP_MISMATCH"
REASON_BACKUP_TYPE = "BACKUP_TYPE_REJECTED"
REASON_JOURNAL_INVALID = "JOURNAL_INVALID"
REASON_APPLY_FAILED = "APPLY_FAILED"

_STATE_DIRNAME = ".v27-dropin-rollback"
_JOURNAL_NAME = "journal.json"
_JOURNAL_TMP_NAME = "journal.tmp"
_MAX_DROPINS = 64
_MAX_CONTENT_BYTES = 1_048_576
_MAX_JOURNAL_BYTES = 80_000_000
_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_HEX64_RE = re.compile(r"[0-9a-f]{64}")
_TRANSACTION_RE = re.compile(r"[0-9a-f]{32}")
_PHASES = frozenset({"prepared", "applying", "committed"})


class DropinGuardError(ValueError):
    """Typed refusal/failure with a stable machine-readable reason code."""

    def __init__(self, code: str, detail: str, path: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.path = path


@dataclass(frozen=True)
class ApplyResult:
    """Observable terminal result; never implies native systemd activation."""

    status: str
    transaction_id: str | None
    changed: tuple[str, ...] = ()
    recovered: bool = False
    reason: str | None = None
    guard_verdict: str | None = None

    @property
    def rolled_back(self) -> bool:
        return self.status == STATUS_ROLLED_BACK

    @property
    def applied(self) -> bool:
        return self.status in (STATUS_APPLIED, STATUS_RECOVERED)

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "status": self.status,
            "transaction_id": self.transaction_id,
            "changed": list(self.changed),
            "recovered": self.recovered,
            "reason": self.reason,
            "guard_verdict": self.guard_verdict,
            "rolled_back": self.rolled_back,
            "applied": self.applied,
            "systemctl_executed": SYSTEMCTL_EXECUTED,
            "qualification": "local_fixture_only",
        }


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _path_exists(path: Path) -> bool:
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    return True


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class DropinApplyGuard:
    """Apply ``<unit>.d/*.conf`` fragments transactionally below ``root``.

    ``owner_uid`` defaults to the current uid and is checked on the root, unit,
    drop-in directory and existing files.  Backups additionally pin their own
    uid *and* gid at creation.  There is deliberately no default root and no
    option to disable path, symlink, digest, or backup-ownership checks.
    """

    def __init__(
        self,
        root: str | os.PathLike[str],
        unit_name: str,
        *,
        owner_uid: int | None = None,
        allowed_units: set[str] | None = None,
    ):
        self.root = Path(os.path.abspath(os.fspath(root)))
        self.unit_name = unit_name
        self.owner_uid = os.getuid() if owner_uid is None else owner_uid
        self.allowed_units = allowed_units
        self.unit_path = self.root / unit_name
        self.dropin_dir = self.root / f"{unit_name}.d"
        self.state_dir = self.root / _STATE_DIRNAME
        self.journal_path = self.state_dir / _JOURNAL_NAME
        if not _NAME_RE.fullmatch(unit_name) or not static_guard._is_dropin_dir(
            f"{unit_name}.d"
        ):
            raise DropinGuardError(
                REASON_INVALID_INPUT, "unit_name must be a simple systemd unit name", unit_name
            )
        if not _is_int(self.owner_uid) or self.owner_uid < 0:
            raise DropinGuardError(REASON_INVALID_INPUT, "owner_uid must be a non-negative integer")
        if allowed_units is not None and not isinstance(allowed_units, set):
            self.allowed_units = set(allowed_units)

    # ------------------------------------------------------------------
    # Validated, no-follow filesystem primitives
    # ------------------------------------------------------------------

    def _lstat(self, path: Path, *, missing_ok: bool = False) -> os.stat_result | None:
        try:
            return os.lstat(path)
        except FileNotFoundError:
            if missing_ok:
                return None
            raise DropinGuardError(REASON_INVALID_INPUT, "required path is absent", str(path))
        except OSError as exc:
            raise DropinGuardError(REASON_INVALID_INPUT, f"cannot stat path: {exc}", str(path)) from exc

    def _assert_owner(self, info: os.stat_result, path: Path) -> None:
        if info.st_uid != self.owner_uid:
            raise DropinGuardError(
                REASON_UNSAFE_OWNER,
                f"uid {info.st_uid} does not match expected uid {self.owner_uid}",
                str(path),
            )

    def _assert_directory(self, path: Path, *, missing_ok: bool = False) -> bool:
        info = self._lstat(path, missing_ok=missing_ok)
        if info is None:
            return False
        if stat.S_ISLNK(info.st_mode):
            raise DropinGuardError(REASON_SYMLINK_ESCAPE, "directory symlink refused", str(path))
        if not stat.S_ISDIR(info.st_mode):
            raise DropinGuardError(REASON_UNSAFE_DIRECTORY, "not a real directory", str(path))
        self._assert_owner(info, path)
        if stat.S_IMODE(info.st_mode) & 0o022:
            raise DropinGuardError(
                REASON_UNSAFE_DIRECTORY, "group/world-writable directory refused", str(path)
            )
        return True

    def _validate_root(self) -> None:
        """Pin a real root entry, then canonicalize its trusted ancestors.

        On macOS, temporary directories commonly live below ``/var``, an alias
        of ``/private/var``.  Rejecting that platform alias masks every real
        guard verdict.  The root entry itself is checked with ``lstat`` before
        resolution and is therefore still rejected when symlinked.  Subsequent
        operations use the canonical root and independently apply no-follow
        checks to every unit, drop-in and transaction path below it.
        """
        self._assert_directory(self.root)
        try:
            resolved = self.root.resolve(strict=True)
        except OSError as exc:
            raise DropinGuardError(REASON_INVALID_INPUT, f"cannot resolve root: {exc}", str(self.root)) from exc
        self.root = resolved
        self.unit_path = resolved / self.unit_name
        self.dropin_dir = resolved / f"{self.unit_name}.d"
        self.state_dir = resolved / _STATE_DIRNAME
        self.journal_path = self.state_dir / _JOURNAL_NAME

    def _assert_regular_file(self, path: Path, *, missing_ok: bool = False) -> bool:
        info = self._lstat(path, missing_ok=missing_ok)
        if info is None:
            return False
        if stat.S_ISLNK(info.st_mode):
            raise DropinGuardError(REASON_SYMLINK_ESCAPE, "file symlink refused", str(path))
        if not stat.S_ISREG(info.st_mode):
            raise DropinGuardError(REASON_UNSAFE_FILE, "not a regular file", str(path))
        self._assert_owner(info, path)
        return True

    def _read_regular(self, path: Path, *, limit: int = _MAX_CONTENT_BYTES) -> tuple[bytes, os.stat_result]:
        """Read one regular file with O_NOFOLLOW and identity/race checks."""
        before = self._lstat(path)
        self._assert_regular_file(path)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags)
            with os.fdopen(fd, "rb", closefd=True) as stream:
                opened = os.fstat(stream.fileno())
                if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                    raise DropinGuardError(REASON_TARGET_DRIFT, "file identity changed while opening", str(path))
                data = stream.read(limit + 1)
        except DropinGuardError:
            raise
        except OSError as exc:
            raise DropinGuardError(REASON_INVALID_INPUT, f"cannot read file: {exc}", str(path)) from exc
        if len(data) > limit:
            raise DropinGuardError(REASON_INVALID_INPUT, "file exceeds configured size bound", str(path))
        after = self._lstat(path)
        identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        if identity_before != identity_after:
            raise DropinGuardError(REASON_TARGET_DRIFT, "file changed while being read", str(path))
        return data, before

    def _capture(self, path: Path) -> dict[str, Any] | None:
        if not self._assert_regular_file(path, missing_ok=True):
            return None
        data, info = self._read_regular(path)
        return {
            "data": data,
            "sha256": _sha256(data),
            "mode": stat.S_IMODE(info.st_mode),
            "uid": info.st_uid,
            "gid": info.st_gid,
            "atime_ns": info.st_atime_ns,
            "mtime_ns": info.st_mtime_ns,
        }

    @staticmethod
    def _write_new(path: Path, data: bytes, mode: int = 0o600) -> os.stat_result:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags, mode)
            with os.fdopen(fd, "wb", closefd=True) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(path, mode, follow_symlinks=False)
            return os.lstat(path)
        except OSError as exc:
            raise DropinGuardError(REASON_APPLY_FAILED, f"cannot create transaction file: {exc}", str(path)) from exc

    def _atomic_journal(self, journal: dict[str, Any]) -> None:
        payload = json.dumps(journal, sort_keys=True, separators=(",", ":")).encode("utf-8")
        tmp = self.state_dir / _JOURNAL_TMP_NAME
        if _path_exists(tmp):
            self._assert_regular_file(tmp)
            tmp.unlink()
        self._write_new(tmp, payload)
        os.replace(tmp, self.journal_path)

    def _decode(self, data: bytes, path: Path) -> str:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DropinGuardError(
                REASON_GUARD_REJECTED, f"drop-in is not UTF-8: {exc}", str(path)
            ) from exc

    # ------------------------------------------------------------------
    # Static guard integration: always validate the complete final view
    # ------------------------------------------------------------------

    def _current_dropins(self) -> dict[str, str]:
        if not self._assert_directory(self.dropin_dir, missing_ok=True):
            return {}
        result: dict[str, str] = {}
        try:
            entries = sorted(os.scandir(self.dropin_dir), key=lambda entry: entry.name)
        except OSError as exc:
            raise DropinGuardError(REASON_INVALID_INPUT, f"cannot scan drop-in directory: {exc}") from exc
        for entry in entries:
            path = Path(entry.path)
            info = self._lstat(path)
            if stat.S_ISLNK(info.st_mode):
                raise DropinGuardError(REASON_SYMLINK_ESCAPE, "drop-in entry symlink refused", str(path))
            if stat.S_ISDIR(info.st_mode):
                raise DropinGuardError(REASON_UNSAFE_DIRECTORY, "subdirectory in drop-in directory refused", str(path))
            if path.suffix.lower() != ".conf":
                continue
            data, _info = self._read_regular(path)
            result[path.name] = self._decode(data, path)
        return result

    def _validate_final_guard(self, proposed: Mapping[str, str]) -> str:
        """Analyze current base + current non-target overlays + proposal."""
        self._validate_root()
        layers: list[tuple[str, str]] = []
        if self._assert_regular_file(self.unit_path, missing_ok=True):
            data, _info = self._read_regular(self.unit_path)
            layers.append((str(self.unit_path), self._decode(data, self.unit_path)))
        final = self._current_dropins()
        final.update(proposed)
        for name in sorted(final):
            layers.append((str(self.dropin_dir / name), final[name]))
        report = static_guard.analyze_unit_content(
            layers, name=self.unit_name, allowed_units=self.allowed_units
        )
        if report.blocked:
            codes = [item.code for item in report.rejections]
            codes.extend(
                item.code for item in report.findings if item.severity == static_guard.SEVERITY_BLOCK
            )
            raise DropinGuardError(
                REASON_GUARD_REJECTED,
                "static guard rejects final unit view: " + ", ".join(sorted(set(codes))),
                str(self.dropin_dir),
            )
        return report.verdict

    @staticmethod
    def _validate_proposal(dropins: Mapping[str, str]) -> dict[str, str]:
        if not isinstance(dropins, Mapping) or not dropins:
            raise DropinGuardError(REASON_INVALID_INPUT, "dropins must be a non-empty mapping")
        if len(dropins) > _MAX_DROPINS:
            raise DropinGuardError(REASON_INVALID_INPUT, "too many drop-ins in one transaction")
        proposal: dict[str, str] = {}
        for name, text in dropins.items():
            if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
                raise DropinGuardError(REASON_INVALID_INPUT, "unsafe drop-in filename", str(name))
            if name in (".", "..") or Path(name).name != name or name.startswith("."):
                raise DropinGuardError(REASON_INVALID_INPUT, "drop-in path escape refused", name)
            if Path(name).suffix.lower() != ".conf":
                raise DropinGuardError(REASON_INVALID_INPUT, "drop-in filename must end in .conf", name)
            if not isinstance(text, str):
                raise DropinGuardError(REASON_INVALID_INPUT, "drop-in content must be text", name)
            if len(text.encode("utf-8")) > _MAX_CONTENT_BYTES:
                raise DropinGuardError(REASON_INVALID_INPUT, "drop-in content exceeds size bound", name)
            # Parse before *any* write; the full layered guard runs afterwards.
            try:
                static_guard.parse_unit_text(text, name)
            except static_guard.GuardError as exc:
                raise DropinGuardError(REASON_GUARD_REJECTED, exc.detail, name) from exc
            proposal[name] = text
        return proposal

    # ------------------------------------------------------------------
    # Journal construction and validation
    # ------------------------------------------------------------------

    def _new_journal(self, proposal: Mapping[str, str]) -> dict[str, Any]:
        entries: list[dict[str, Any]] = []
        for index, name in enumerate(sorted(proposal)):
            target = self.dropin_dir / name
            old = self._capture(target)
            text = proposal[name]
            entry: dict[str, Any] = {
                "name": name,
                "content": text,
                "new_sha256": _sha256(text.encode("utf-8")),
                "new_mode": old["mode"] if old else 0o644,
                "new_uid": old["uid"] if old else self.owner_uid,
                "new_gid": old["gid"] if old else os.getgid(),
                "staged": f"new-{index:03d}",
                "existed": old is not None,
                "original_sha256": old["sha256"] if old else None,
                "original_mode": old["mode"] if old else None,
                "original_uid": old["uid"] if old else None,
                "original_gid": old["gid"] if old else None,
                "original_atime_ns": old["atime_ns"] if old else None,
                "original_mtime_ns": old["mtime_ns"] if old else None,
                "backup": f"backup-{index:03d}" if old else None,
                "backup_sha256": old["sha256"] if old else None,
                "backup_uid": None,
                "backup_gid": None,
            }
            entries.append(entry)
        return {
            "schema": JOURNAL_SCHEMA,
            "transaction_id": uuid.uuid4().hex,
            "unit_name": self.unit_name,
            "phase": "prepared",
            "dropin_dir_existed": self._assert_directory(self.dropin_dir, missing_ok=True),
            "entries": entries,
            "applied": [],
        }

    def _load_journal(self) -> dict[str, Any]:
        self._assert_directory(self.state_dir)
        journal_info = self._lstat(self.journal_path)
        if stat.S_ISLNK(journal_info.st_mode) or not stat.S_ISREG(journal_info.st_mode):
            raise DropinGuardError(REASON_JOURNAL_INVALID, "journal is not a regular no-follow file")
        if journal_info.st_uid != os.getuid():
            raise DropinGuardError(REASON_JOURNAL_INVALID, "journal owner changed")
        data, _info = self._read_regular(self.journal_path, limit=_MAX_JOURNAL_BYTES)
        try:
            journal = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DropinGuardError(REASON_JOURNAL_INVALID, f"invalid journal JSON: {exc}") from exc
        self._validate_journal(journal)
        return journal

    def _validate_journal(self, journal: Any) -> None:
        if not isinstance(journal, dict) or journal.get("schema") != JOURNAL_SCHEMA:
            raise DropinGuardError(REASON_JOURNAL_INVALID, "wrong journal object or schema")
        if not isinstance(journal.get("transaction_id"), str) or not _TRANSACTION_RE.fullmatch(
            journal["transaction_id"]
        ):
            raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid transaction id")
        if journal.get("unit_name") != self.unit_name or journal.get("phase") not in _PHASES:
            raise DropinGuardError(REASON_JOURNAL_INVALID, "journal unit or phase mismatch")
        if not isinstance(journal.get("dropin_dir_existed"), bool):
            raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid directory snapshot")
        entries = journal.get("entries")
        if not isinstance(entries, list) or not 1 <= len(entries) <= _MAX_DROPINS:
            raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid journal entries")
        names: set[str] = set()
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise DropinGuardError(REASON_JOURNAL_INVALID, "journal entry is not an object")
            name = entry.get("name")
            if name in names:
                raise DropinGuardError(REASON_JOURNAL_INVALID, "duplicate journal target")
            # Reuse all filename/content bounds; parsing occurs during guard revalidation.
            self._validate_proposal({name: entry.get("content")})
            names.add(name)
            if entry.get("staged") != f"new-{index:03d}":
                raise DropinGuardError(REASON_JOURNAL_INVALID, "unexpected staged path")
            new_digest = entry.get("new_sha256")
            if not isinstance(new_digest, str) or not _HEX64_RE.fullmatch(new_digest):
                raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid new-content digest")
            if _sha256(entry["content"].encode("utf-8")) != new_digest:
                raise DropinGuardError(REASON_JOURNAL_INVALID, "journal content digest mismatch")
            existed = entry.get("existed")
            if not isinstance(existed, bool):
                raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid original-state marker")
            required_new = ("new_mode", "new_uid", "new_gid")
            if any(not _is_int(entry.get(key)) for key in required_new):
                raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid new-file metadata")
            if existed:
                expected_backup = f"backup-{index:03d}"
                if entry.get("backup") != expected_backup:
                    raise DropinGuardError(REASON_JOURNAL_INVALID, "unexpected backup path")
                for key in (
                    "original_mode", "original_uid", "original_gid", "original_atime_ns",
                    "original_mtime_ns", "backup_uid", "backup_gid",
                ):
                    if not _is_int(entry.get(key)):
                        raise DropinGuardError(REASON_JOURNAL_INVALID, f"invalid {key}")
                for key in ("original_sha256", "backup_sha256"):
                    value = entry.get(key)
                    if not isinstance(value, str) or not _HEX64_RE.fullmatch(value):
                        raise DropinGuardError(REASON_JOURNAL_INVALID, f"invalid {key}")
                if entry["original_sha256"] != entry["backup_sha256"]:
                    raise DropinGuardError(REASON_JOURNAL_INVALID, "original/backup digest disagreement")
            elif any(entry.get(key) is not None for key in ("backup", "backup_sha256", "original_sha256")):
                raise DropinGuardError(REASON_JOURNAL_INVALID, "absent original unexpectedly has backup")
        applied = journal.get("applied")
        if not isinstance(applied, list) or any(
            not _is_int(item) or not 0 <= item < len(entries) for item in applied
        ) or len(set(applied)) != len(applied):
            raise DropinGuardError(REASON_JOURNAL_INVALID, "invalid applied-index list")

    # ------------------------------------------------------------------
    # Apply / recover / rollback
    # ------------------------------------------------------------------

    def apply(self, dropins: Mapping[str, str]) -> ApplyResult:
        """Apply a mapping transactionally; operational failure returns ROLLED_BACK.

        Invalid content, unsafe paths and an already active transaction raise
        :class:`DropinGuardError` before creating any transaction state.
        """
        proposal = self._validate_proposal(dropins)
        self._validate_root()
        if _path_exists(self.state_dir):
            self._assert_directory(self.state_dir)
            raise DropinGuardError(REASON_ACTIVE_TRANSACTION, "recover or rollback the active transaction first")
        verdict = self._validate_final_guard(proposal)
        journal = self._new_journal(proposal)
        started = False
        try:
            self.state_dir.mkdir(mode=0o700)
            os.chmod(self.state_dir, 0o700)
            for index, entry in enumerate(journal["entries"]):
                target = self.dropin_dir / entry["name"]
                old = self._capture(target)
                if (old is None) != (not entry["existed"]):
                    raise DropinGuardError(REASON_TARGET_DRIFT, "target existence changed during setup", str(target))
                if old and old["sha256"] != entry["original_sha256"]:
                    raise DropinGuardError(REASON_TARGET_DRIFT, "target changed during setup", str(target))
                if old:
                    backup_info = self._write_new(
                        self.state_dir / entry["backup"], old["data"], mode=0o600
                    )
                    entry["backup_uid"] = backup_info.st_uid
                    entry["backup_gid"] = backup_info.st_gid
                self._write_new(
                    self.state_dir / entry["staged"], entry["content"].encode("utf-8"), mode=0o600
                )
            self._atomic_journal(journal)
            journal["phase"] = "applying"
            self._atomic_journal(journal)
            started = True
            self._continue_apply(journal)
            journal["phase"] = "committed"
            self._atomic_journal(journal)
        except Exception as exc:
            if not started:
                self._cleanup_state()
                raise
            # A rollback integrity error deliberately supersedes the apply error.
            self._rollback_journal(journal)
            self._cleanup_state()
            return ApplyResult(
                STATUS_ROLLED_BACK,
                journal["transaction_id"],
                tuple(sorted(proposal)),
                reason=getattr(exc, "code", REASON_APPLY_FAILED),
            )
        self._cleanup_state()
        return ApplyResult(
            STATUS_APPLIED,
            journal["transaction_id"],
            tuple(sorted(proposal)),
            guard_verdict=verdict,
        )

    def _continue_apply(self, journal: dict[str, Any]) -> None:
        if not self._assert_directory(self.dropin_dir, missing_ok=True):
            if journal["dropin_dir_existed"]:
                raise DropinGuardError(REASON_TARGET_DRIFT, "original drop-in directory disappeared")
            self.dropin_dir.mkdir(mode=0o755)
            os.chmod(self.dropin_dir, 0o755)
        for index, entry in enumerate(journal["entries"]):
            state = self._target_state(entry)
            if state == "new":
                if index not in journal["applied"]:
                    journal["applied"].append(index)
                    self._atomic_journal(journal)
                continue
            target = self.dropin_dir / entry["name"]
            if state == "drift":
                raise DropinGuardError(REASON_TARGET_DRIFT, "target is neither old nor proposed state", str(target))
            staged = self.state_dir / entry["staged"]
            if not _path_exists(staged):
                self._write_new(staged, entry["content"].encode("utf-8"), mode=0o600)
            staged_info = self._lstat(staged)
            if stat.S_ISLNK(staged_info.st_mode) or not stat.S_ISREG(staged_info.st_mode):
                raise DropinGuardError(REASON_UNSAFE_FILE, "staged file is not regular", str(staged))
            os.chmod(staged, entry["new_mode"], follow_symlinks=False)
            self._chown_if_needed(staged, entry["new_uid"], entry["new_gid"])
            self._assert_directory(self.dropin_dir)
            self._install(staged, target)
            if index not in journal["applied"]:
                journal["applied"].append(index)
                self._atomic_journal(journal)

    def _install(self, staged: Path, target: Path) -> None:
        """Single replace seam; tests subclass this to inject local failures."""
        os.replace(staged, target)

    @staticmethod
    def _chown_if_needed(path: Path, uid: int, gid: int) -> None:
        info = os.lstat(path)
        if (info.st_uid, info.st_gid) != (uid, gid):
            os.chown(path, uid, gid, follow_symlinks=False)

    def _target_state(self, entry: Mapping[str, Any]) -> str:
        target = self.dropin_dir / entry["name"]
        if not self._assert_regular_file(target, missing_ok=True):
            return "old" if not entry["existed"] else "missing"
        data, _info = self._read_regular(target)
        digest = _sha256(data)
        if digest == entry["new_sha256"]:
            return "new"
        if entry["existed"] and digest == entry["original_sha256"]:
            return "old"
        return "drift"

    def recover(self) -> ApplyResult:
        """Resume an interrupted apply only after fresh full-guard validation.

        Backup integrity/ownership and all current targets are prevalidated
        first.  A current guard rejection causes a complete rollback.  Unsafe
        symlinks, journal tampering, target drift and backup failures abort
        without mutating any destination.
        """
        self._validate_root()
        if not _path_exists(self.state_dir):
            return ApplyResult(STATUS_NO_ACTIVE, None)
        journal = self._load_journal()
        changed = tuple(entry["name"] for entry in journal["entries"])
        self._prevalidate_rollback(journal)
        try:
            verdict = self._validate_final_guard(
                {entry["name"]: entry["content"] for entry in journal["entries"]}
            )
        except DropinGuardError as exc:
            if exc.code != REASON_GUARD_REJECTED:
                raise
            self._rollback_journal(journal)
            self._cleanup_state()
            return ApplyResult(
                STATUS_ROLLED_BACK,
                journal["transaction_id"],
                changed,
                recovered=True,
                reason=exc.code,
            )
        try:
            if journal["phase"] != "committed":
                journal["phase"] = "applying"
                self._atomic_journal(journal)
                self._continue_apply(journal)
                journal["phase"] = "committed"
                self._atomic_journal(journal)
        except Exception as exc:
            self._rollback_journal(journal)
            self._cleanup_state()
            return ApplyResult(
                STATUS_ROLLED_BACK,
                journal["transaction_id"],
                changed,
                recovered=True,
                reason=getattr(exc, "code", REASON_APPLY_FAILED),
            )
        self._cleanup_state()
        return ApplyResult(
            STATUS_RECOVERED,
            journal["transaction_id"],
            changed,
            recovered=True,
            guard_verdict=verdict,
        )

    def rollback(self) -> ApplyResult:
        """Explicitly roll back an active transaction after full backup checks."""
        self._validate_root()
        if not _path_exists(self.state_dir):
            return ApplyResult(STATUS_NO_ACTIVE, None)
        journal = self._load_journal()
        self._rollback_journal(journal)
        self._cleanup_state()
        return ApplyResult(
            STATUS_ROLLED_BACK,
            journal["transaction_id"],
            tuple(entry["name"] for entry in journal["entries"]),
            recovered=True,
            reason="EXPLICIT_ROLLBACK",
        )

    def _prevalidate_rollback(self, journal: Mapping[str, Any]) -> None:
        """Validate every restore input/output before the first restoration."""
        self._assert_directory(self.state_dir)
        self._assert_directory(self.dropin_dir, missing_ok=True)
        for entry in journal["entries"]:
            if entry["existed"]:
                backup = self.state_dir / entry["backup"]
                info = self._lstat(backup)
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise DropinGuardError(REASON_BACKUP_TYPE, "backup must be a single regular file", str(backup))
                if (info.st_uid, info.st_gid) != (entry["backup_uid"], entry["backup_gid"]):
                    raise DropinGuardError(
                        REASON_BACKUP_OWNER,
                        f"backup owner {(info.st_uid, info.st_gid)} differs from pinned owner "
                        f"{(entry['backup_uid'], entry['backup_gid'])}",
                        str(backup),
                    )
                data, _info = self._read_regular(backup)
                if _sha256(data) != entry["backup_sha256"]:
                    raise DropinGuardError(REASON_BACKUP_DIGEST, "backup content digest mismatch", str(backup))
            if self._target_state(entry) == "drift":
                raise DropinGuardError(
                    REASON_TARGET_DRIFT,
                    "refusing to overwrite an unexpected current target state",
                    str(self.dropin_dir / entry["name"]),
                )

    def _rollback_journal(self, journal: Mapping[str, Any]) -> None:
        self._prevalidate_rollback(journal)
        self._assert_directory(self.state_dir)
        if not self._assert_directory(self.dropin_dir, missing_ok=True):
            if journal["dropin_dir_existed"] or any(entry["existed"] for entry in journal["entries"]):
                raise DropinGuardError(REASON_TARGET_DRIFT, "drop-in directory vanished before rollback")
        for entry in reversed(journal["entries"]):
            target = self.dropin_dir / entry["name"]
            if not entry["existed"]:
                if _path_exists(target):
                    self._assert_regular_file(target)
                    target.unlink()
                continue
            backup_data, _info = self._read_regular(self.state_dir / entry["backup"])
            restore = self.state_dir / f"restore-{entry['name']}"
            if _path_exists(restore):
                self._assert_regular_file(restore)
                restore.unlink()
            self._write_new(restore, backup_data, mode=entry["original_mode"])
            self._chown_if_needed(restore, entry["original_uid"], entry["original_gid"])
            os.utime(
                restore,
                ns=(entry["original_atime_ns"], entry["original_mtime_ns"]),
                follow_symlinks=False,
            )
            self._assert_directory(self.dropin_dir)
            os.replace(restore, target)
            os.chmod(target, entry["original_mode"], follow_symlinks=False)
            self._chown_if_needed(target, entry["original_uid"], entry["original_gid"])
            os.utime(
                target,
                ns=(entry["original_atime_ns"], entry["original_mtime_ns"]),
                follow_symlinks=False,
            )
        if not journal["dropin_dir_existed"] and _path_exists(self.dropin_dir):
            self._assert_directory(self.dropin_dir)
            try:
                self.dropin_dir.rmdir()
            except OSError:
                # Preserve an unrelated file added concurrently; never delete it.
                pass

    def _cleanup_state(self) -> None:
        """Remove only the known, fixed transaction directory (never recursively)."""
        if not _path_exists(self.state_dir):
            return
        self._assert_directory(self.state_dir)
        for entry in os.scandir(self.state_dir):
            path = Path(entry.path)
            info = self._lstat(path)
            if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                raise DropinGuardError(REASON_JOURNAL_INVALID, "unexpected directory in transaction state", str(path))
            path.unlink()
        self.state_dir.rmdir()


def apply_dropins(
    root: str | os.PathLike[str],
    unit_name: str,
    dropins: Mapping[str, str],
    **kwargs: Any,
) -> ApplyResult:
    """Functional integration surface for one local transaction."""
    return DropinApplyGuard(root, unit_name, **kwargs).apply(dropins)


def recover_dropin_apply(
    root: str | os.PathLike[str], unit_name: str, **kwargs: Any
) -> ApplyResult:
    """Functional integration surface for restart recovery."""
    return DropinApplyGuard(root, unit_name, **kwargs).recover()
