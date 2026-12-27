"""V27-M01 release rollback and restart-recovery invariants (DEV candidate, M01).

A transactional release store over a caller-designated scratch root that keeps
two bound pieces of state committed together: the release **inventory** (built
and validated by :mod:`release_inventory`, PRODUCT:F01) and the **systemd
drop-in** set (every drop-in content validated with
:mod:`v27_systemd_dropin_guard` before publication, PRODUCT:F02).

Commit protocol (crash-safe by construction):

1. ``begin_apply``  -- validate inputs *before any effect*, write the journal
   (status ``STAGED``) and the staged payload files under ``staged/<txn>/``.
2. ``commit_apply`` -- re-validate staged digests, write the immutable
   generation record (content-addressed by its own SHA-256), then atomically
   swap ``pointer.json`` with ``os.replace``. The pointer swap is the single
   commit point: the inventory and the drop-ins become current together, or not
   at all (SFD: "rollback restores the prior release inventory and systemd
   drop-in *atomically*").
3. journal and lock are then removed (idempotent cleanup, never a commit point).

Restart recovery (:func:`ReleaseStore.recover`) inspects the journal after a
crash/restart:

* journal ``STAGED`` (interrupted apply)   -> abort: staged payload discarded,
  committed state untouched (SFD: "restart during release application recovers
  to a consistent inventory and drop-in state").
* journal ``GENERATION_WRITTEN`` with pointer already current -> complete the
  bookkeeping cleanup (the commit already happened).
* journal ``GENERATION_WRITTEN`` with pointer not swapped     -> the orphan
  generation is discarded and the transaction aborted.
* corrupt journal / pointer / generation record -> **fail closed**: a typed
  :class:`RecoveryError` is raised and no file is touched (the last known good
  state is preserved byte-for-byte).

Negative invariants enforced here:

* A partial write (truncated/edited staged file, corrupt committed record) is
  detected by SHA-256 validation and refused; committed state is never
  corrupted by the refusal.
* A lock whose recorded holder process is dead is a *stale lock*: it blocks new
  work with ``STALE_LOCK`` until :meth:`ReleaseStore.recover` with
  ``discard_stale_lock=True`` proves and discards it; a live holder yields
  ``LOCK_ACTIVE``. Rollback refuses to run while any transaction is pending
  (``UNCOMMITTED_TRANSACTION``) -- it fails closed and preserves the last known
  good state.

Scope and hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib, no network, no
subprocess, no ``systemctl``, no production paths -- every effect happens
inside the caller-supplied scratch ``root``. Local fixture tests only: not
product-qualified, no GO claimed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import uuid
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping

import release_inventory as _ri
from v27_systemd_dropin_guard import VERDICT_BLOCK, VERDICT_REJECT, analyze_unit_content

SCHEMA = "jarvis.v27_release_rollback_recovery/1"
POINTER_SCHEMA = "jarvis.v27_release_pointer/1"
GENERATION_SCHEMA = "jarvis.v27_release_generation/1"
JOURNAL_SCHEMA = "jarvis.v27_release_journal/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

# External-effect guarantees: this module never shells out and never reloads a
# unit -- drop-in validation is the guard's static analysis only.
SYSTEMCTL_EXECUTED = False
NETWORK_USED = False

POINTER_FILE = "pointer.json"
JOURNAL_FILE = "journal.json"
LOCK_FILE = "lock.json"
GENERATIONS_DIR = "generations"
STAGED_DIR = "staged"

# Journal transaction statuses.
STATUS_STAGED = "STAGED"
STATUS_GENERATION_WRITTEN = "GENERATION_WRITTEN"

# Recovery result statuses.
STATUS_RECOVERED_CLEAN = "RECOVERED_CLEAN"
STATUS_RECOVERED_ABORTED = "RECOVERED_ABORTED"
STATUS_RECOVERED_ORPHAN_DISCARDED = "RECOVERED_ORPHAN_DISCARDED"
STATUS_RECOVERED_COMMIT_COMPLETED = "RECOVERED_COMMIT_COMPLETED"
STATUS_RECOVERED_STALE_LOCK_DISCARDED = "RECOVERED_STALE_LOCK_DISCARDED"

# Stable rejection reasons.
REASON_STALE_LOCK = "STALE_LOCK"
REASON_LOCK_ACTIVE = "LOCK_ACTIVE"
REASON_UNCOMMITTED_TRANSACTION = "UNCOMMITTED_TRANSACTION"
REASON_PARTIAL_WRITE = "PARTIAL_WRITE"
REASON_STATE_CORRUPT = "STATE_CORRUPT"
REASON_POINTER_CORRUPT = "POINTER_CORRUPT"
REASON_CORRUPT_JOURNAL = "CORRUPT_JOURNAL"
REASON_UNKNOWN_TXN = "UNKNOWN_TXN"
REASON_INVALID_RELEASE = "INVALID_RELEASE"
REASON_INVALID_TXN = "INVALID_TXN"
REASON_INVALID_DROPIP = "INVALID_DROPIP"
REASON_DROPIN_INVALID = "DROPIN_INVALID"
REASON_NO_PREVIOUS_RELEASE = "NO_PREVIOUS_RELEASE"
REASON_RELEASE_UNCHANGED = "RELEASE_UNCHANGED"

_TXN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")

GENERATED_TXN = "generated"


class RecoveryError(RuntimeError):
    """Typed refusal with a stable ``reason``; committed state is untouched."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class SimulatedInterrupt(RuntimeError):
    """Raised by the built-in crash-injection hooks; leaves on-disk state at
    exactly the requested crash window so :meth:`ReleaseStore.recover` runs."""

    def __init__(self, window: str, txn_id: str):
        super().__init__(f"simulated interrupt in window {window} (txn {txn_id})")
        self.window = window
        self.txn_id = txn_id


# ---------------------------------------------------------------------------
# Low-level primitives (all effects confined to the caller's scratch root)
# ---------------------------------------------------------------------------

def _process_alive(pid: int) -> bool:
    """Best-effort liveness probe; unknown states are treated as *alive* so a
    lock is never discarded on guesswork (fail closed)."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def _atomic_write_bytes(path: Path, payload: bytes) -> None:
    """Write bytes then atomically replace ``path`` (single commit primitive)."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _atomic_write_json(path: Path, record: Mapping) -> None:
    _atomic_write_bytes(path, _ri.canonical(record).encode("utf-8"))


def _read_bytes(path: Path, reason: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise RecoveryError(reason, f"cannot read {path.name}: {exc}") from exc


def _load_json_record(raw: bytes, reason: str, expect_schema: str, where: str) -> dict:
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise RecoveryError(reason, f"{where} is not canonical JSON: {exc}") from exc
    if not isinstance(record, dict):
        raise RecoveryError(reason, f"{where} is not a mapping")
    if record.get("schema") != expect_schema:
        raise RecoveryError(reason, f"{where} schema is not {expect_schema!r}")
    return record


def _valid_txn_id(txn_id: Any) -> str:
    if not isinstance(txn_id, str) or not _TXN_RE.match(txn_id):
        raise RecoveryError(REASON_INVALID_TXN, f"transaction id is not path-safe: {txn_id!r}")
    return txn_id


def _dropin_text(name: str, value: Any) -> str:
    if isinstance(value, (bytes, bytearray)):
        try:
            return bytes(value).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise RecoveryError(REASON_INVALID_DROPIP, f"{name}: value is not valid utf-8: {exc}") from exc
    if isinstance(value, str):
        return value
    raise RecoveryError(REASON_INVALID_DROPIP, f"{name}: value must be str or bytes")


def _validate_dropins(dropins: Mapping[str, str]) -> None:
    """CONNECT: every drop-in is analyzed by the drop-in guard *before* any
    effect. Malformed fragments (guard REJECT) and forbidden pull-ins (guard
    BLOCK) never enter the staged or committed state."""
    for name, text in dropins.items():
        report = analyze_unit_content([(name, text)])
        if report.rejections or report.verdict in (VERDICT_BLOCK, VERDICT_REJECT):
            details = "; ".join(
                [f"{r.code}: {r.detail}" for r in report.rejections]
                + [f"{f.code}: {f.detail}" for f in report.findings if f.severity == "block"]
            )
            raise RecoveryError(
                REASON_DROPIN_INVALID,
                f"drop-in {name!r} refused by v27_systemd_dropin_guard "
                f"(verdict {report.verdict}): {details}",
            )


# ---------------------------------------------------------------------------
# Generation records: inventory + drop-ins bound by one content hash
# ---------------------------------------------------------------------------

def generation_record_sha256(record: Mapping) -> str:
    """Exact digest covered by ``record_sha256`` (everything but the field)."""
    payload = {key: value for key, value in record.items() if key != "record_sha256"}
    return _ri.digest(_ri.canonical(payload).encode("utf-8"))


def build_generation(seq: int, inventory: Mapping, dropins: Mapping[str, str]) -> dict:
    record = {
        "schema": GENERATION_SCHEMA,
        "generation": seq,
        "inventory": dict(inventory),
        "dropins": dict(sorted(dropins.items())),
    }
    record["record_sha256"] = generation_record_sha256(record)
    return record


def validate_generation(record: Mapping) -> None:
    if not isinstance(record, Mapping) or record.get("schema") != GENERATION_SCHEMA:
        raise RecoveryError(REASON_STATE_CORRUPT, "generation record has an unexpected schema")
    if record.get("record_sha256") != generation_record_sha256(record):
        raise RecoveryError(REASON_STATE_CORRUPT, "generation record hash mismatch (partial write?)")


# ---------------------------------------------------------------------------
# The store
# ---------------------------------------------------------------------------

class ReleaseStore:
    """Transactional release state machine confined to one scratch ``root``.

    The store keeps no cached state: every call reads the on-disk records, so a
    fresh instance in a "restarted process" sees exactly what survives a crash.
    """

    def __init__(self, root, *, process_probe: Callable[[int], bool] = _process_alive):
        self.root = Path(root)
        self.process_probe = process_probe

    # -- paths ---------------------------------------------------------------
    @property
    def pointer_path(self) -> Path:
        return self.root / POINTER_FILE

    @property
    def journal_path(self) -> Path:
        return self.root / JOURNAL_FILE

    @property
    def lock_path(self) -> Path:
        return self.root / LOCK_FILE

    def _generation_path(self, gen_id: str) -> Path:
        return self.root / GENERATIONS_DIR / f"{gen_id}.json"

    def _staged_root(self, txn_id: str) -> Path:
        return self.root / STAGED_DIR / txn_id

    def _prune_staged_dir(self) -> None:
        """Remove the staging parent once it holds no transaction tree, so a
        finished lifecycle never leaves a stray empty directory behind."""
        try:
            (self.root / STAGED_DIR).rmdir()
        except OSError:
            pass  # missing or still holding other transactions: nothing to do

    # -- committed state readers (fail closed) --------------------------------
    def _read_pointer(self) -> dict | None:
        if not self.pointer_path.exists():
            return None
        raw = _read_bytes(self.pointer_path, REASON_POINTER_CORRUPT)
        record = _load_json_record(raw, REASON_POINTER_CORRUPT, POINTER_SCHEMA, "pointer")
        current = record.get("current")
        previous = record.get("previous")
        if not isinstance(current, str) or not current:
            raise RecoveryError(REASON_POINTER_CORRUPT, "pointer has no current generation")
        if previous is not None and (not isinstance(previous, str) or not previous):
            raise RecoveryError(REASON_POINTER_CORRUPT, "pointer previous is neither null nor a generation id")
        if current == previous:
            raise RecoveryError(REASON_POINTER_CORRUPT, "pointer current and previous are identical")
        return record

    def _load_generation(self, gen_id: str) -> dict:
        path = self._generation_path(gen_id)
        raw = _read_bytes(path, REASON_STATE_CORRUPT)
        record = _load_json_record(raw, REASON_STATE_CORRUPT, GENERATION_SCHEMA, f"generation {gen_id[:16]}")
        validate_generation(record)
        if not isinstance(record.get("inventory"), dict) or not isinstance(record.get("dropins"), dict):
            raise RecoveryError(REASON_STATE_CORRUPT, "generation record is missing inventory/dropins")
        return record

    def current_state(self) -> dict | None:
        """The validated committed state, or ``None`` on a pristine root.

        Raises :class:`RecoveryError`` (POINTER_CORRUPT / STATE_CORRUPT) without
        touching anything when the committed records are inconsistent.
        """
        pointer = self._read_pointer()
        if pointer is None:
            return None
        record = self._load_generation(pointer["current"])
        return {
            "generation_id": pointer["current"],
            "previous_generation_id": pointer["previous"],
            "generation": record["generation"],
            "inventory": record["inventory"],
            "dropins": MappingProxyType(dict(record["dropins"])),
            "record_sha256": record["record_sha256"],
        }

    def _committed_pointer(self) -> dict | None:
        """Pointer plus full current-generation validation (raises fail closed)."""
        pointer = self._read_pointer()
        if pointer is None:
            return None
        self._load_generation(pointer["current"])
        return pointer

    # -- locks and journal ----------------------------------------------------
    def _read_lock(self) -> dict | None:
        if not self.lock_path.exists():
            return None
        raw = _read_bytes(self.lock_path, REASON_STALE_LOCK)
        try:
            record = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise RecoveryError(
                REASON_STALE_LOCK, f"lock record is unreadable and cannot name a live holder: {exc}"
            ) from exc
        if not isinstance(record, dict) or not isinstance(record.get("txn_id"), str) or not record["txn_id"]:
            raise RecoveryError(REASON_STALE_LOCK, "lock record has no transaction id")
        return record

    def _read_journal(self) -> dict | None:
        if not self.journal_path.exists():
            return None
        raw = _read_bytes(self.journal_path, REASON_CORRUPT_JOURNAL)
        record = _load_json_record(raw, REASON_CORRUPT_JOURNAL, JOURNAL_SCHEMA, "journal")
        for field in ("txn_id", "gen_id", "status"):
            if not isinstance(record.get(field), str) or not record[field]:
                raise RecoveryError(REASON_CORRUPT_JOURNAL, f"journal is missing field {field!r}")
        if record["status"] not in (STATUS_STAGED, STATUS_GENERATION_WRITTEN):
            raise RecoveryError(REASON_CORRUPT_JOURNAL, f"journal status is unknown: {record['status']!r}")
        try:
            _valid_txn_id(record["txn_id"])
        except RecoveryError as exc:
            # A persisted journal naming an unsafe transaction id was written
            # by someone else or truncated mid-write: that is journal damage,
            # not a caller mistake with a transaction argument.
            raise RecoveryError(
                REASON_CORRUPT_JOURNAL, f"journal names an unsafe transaction id: {exc}"
            ) from exc
        if not isinstance(record.get("staged"), dict) or not isinstance(record.get("seq"), int):
            raise RecoveryError(REASON_CORRUPT_JOURNAL, "journal is missing staged map or seq")
        return record

    def _holder_alive(self, record: Mapping) -> bool:
        pid = record.get("pid")
        return self.process_probe(pid if isinstance(pid, int) else -1)

    def _require_no_pending(self) -> None:
        journal = self._read_journal()
        if journal is not None:
            raise RecoveryError(
                REASON_UNCOMMITTED_TRANSACTION,
                f"transaction {journal['txn_id']} ({journal['status']}) is pending; "
                "run recover() first -- failing closed and preserving committed state",
            )

    def _require_no_lock(self) -> None:
        lock = self._read_lock()
        if lock is None:
            return
        if self._holder_alive(lock):
            raise RecoveryError(
                REASON_LOCK_ACTIVE,
                f"lock held by live holder pid {lock.get('pid')!r} for txn {lock['txn_id']!r}",
            )
        raise RecoveryError(
            REASON_STALE_LOCK,
            f"stale lock for txn {lock['txn_id']!r}: holder pid {lock.get('pid')!r} is dead; "
            "recover(discard_stale_lock=True) before any new transaction",
        )

    def _write_lock(self, txn_id: str, holder: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(self.lock_path, {
            "schema": "jarvis.v27_release_lock/1",
            "txn_id": txn_id,
            "pid": os.getpid(),
            "holder": holder,
        })

    def _release_lock(self, txn_id: str) -> None:
        lock = None
        try:
            lock = self._read_lock()
        except RecoveryError:
            lock = None
        if lock is not None and lock.get("txn_id") != txn_id:
            raise RecoveryError(
                REASON_LOCK_ACTIVE,
                f"refusing to release lock held by txn {lock.get('txn_id')!r} for txn {txn_id!r}",
            )
        try:
            self.lock_path.unlink()
        except FileNotFoundError:
            pass

    # -- transaction steps -----------------------------------------------------
    def begin_validate(self, manifest: Mapping, dropins: Mapping[str, str] = {}, *, txn_id: str | None = None) -> dict:
        """Pure validation + next-generation planning. Performs **no** effect
        and never touches a pending journal (so callers can probe safety)."""
        txn = GENERATED_TXN if txn_id is None else _valid_txn_id(txn_id)
        if not isinstance(dropins, Mapping):
            raise RecoveryError(REASON_INVALID_DROPIP, "dropins must be a mapping of name -> text")
        try:
            inventory = _ri.build_inventory(manifest)
        except _ri.InventoryError as exc:
            raise RecoveryError(REASON_INVALID_RELEASE, f"release manifest refused: {exc}") from exc
        normalized: dict[str, str] = {}
        for raw_name, value in dropins.items():
            try:
                name = _ri.normalize_path(raw_name)
            except _ri.InventoryError as exc:
                raise RecoveryError(REASON_INVALID_DROPIP, f"drop-in name refused: {exc}") from exc
            normalized[name] = _dropin_text(name, value)
        _validate_dropins(normalized)
        pointer = self._committed_pointer()
        pending = self._read_journal()
        if pending is not None:
            raise RecoveryError(
                REASON_UNCOMMITTED_TRANSACTION,
                f"cannot validate a new release while txn {pending['txn_id']} is pending; recover() first",
            )
        current_id = pointer["current"] if pointer is not None else None
        new_record = None
        if current_id is not None:
            current_record = self._load_generation(current_id)
            if current_record["inventory"] == inventory and current_record["dropins"] == normalized:
                raise RecoveryError(REASON_RELEASE_UNCHANGED, "release content is identical to the current generation")
        new_record = build_generation((current_record["generation"] + 1) if pointer is not None else 1, inventory, normalized)
        return {
            "txn_id": txn,
            "previous_generation_id": pointer["previous"] if pointer is not None else None,
            "current_generation_id": current_id,
            "seq": new_record["generation"],
            "gen_id": new_record["record_sha256"],
            "inventory": inventory,
            "dropins": normalized,
        }

    def begin_apply(self, manifest: Mapping, dropins: Mapping[str, str] = {}, *, txn_id: str | None = None, holder: str = "") -> dict:
        """Stage a release: journal (STAGED) + staged payload files. Nothing
        becomes visible until :meth:`commit_apply` swaps the pointer."""
        plan = self.begin_validate(manifest, dropins, txn_id=txn_id)
        self._require_no_lock()
        txn = plan["txn_id"]
        if txn == GENERATED_TXN:
            txn = _valid_txn_id("txn-" + uuid.uuid4().hex[:20])
        self._write_lock(txn, holder)
        staged_root = self._staged_root(txn)
        dropins_dir = staged_root / "dropins"
        dropins_dir.mkdir(parents=True, exist_ok=True)
        staged: dict[str, str] = {}
        inventory_bytes = _ri.canonical(plan["inventory"]).encode("utf-8")
        _atomic_write_bytes(staged_root / "inventory.json", inventory_bytes)
        staged["inventory.json"] = _ri.digest(inventory_bytes)
        for name, text in plan["dropins"].items():
            payload = text.encode("utf-8")
            target = dropins_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write_bytes(target, payload)
            staged[f"dropins/{name}"] = _ri.digest(payload)
        journal = {
            "schema": JOURNAL_SCHEMA,
            "txn_id": txn,
            "pid": os.getpid(),
            "holder": holder,
            "status": STATUS_STAGED,
            "gen_id": plan["gen_id"],
            "seq": plan["seq"],
            "previous_generation_id": plan["current_generation_id"],
            "staged": staged,
        }
        _atomic_write_json(self.journal_path, journal)
        return dict(journal)

    def _require_journal(self, txn_id: str) -> dict:
        journal = self._read_journal()
        if journal is None or journal["txn_id"] != txn_id:
            raise RecoveryError(
                REASON_UNKNOWN_TXN,
                f"no pending transaction {txn_id!r} "
                f"(journal: {journal['txn_id'] if journal else 'none'})",
            )
        return journal

    def validate_transaction(self, txn_id: str) -> list:
        """Verify every staged file against the journal digests. Returns the
        list of mismatching paths; ``[]`` when staging is intact."""
        journal = self._require_journal(txn_id)
        return self._staged_mismatches(journal)

    def _staged_mismatches(self, journal: Mapping) -> list:
        staged_root = self._staged_root(journal["txn_id"])
        mismatches: list[str] = []
        for rel, expected in sorted(journal["staged"].items()):
            path = staged_root / rel
            try:
                raw = path.read_bytes()
            except OSError:
                mismatches.append(rel)
                continue
            if _ri.digest(raw) != expected:
                mismatches.append(rel)
        return mismatches

    def commit_apply(
        self,
        txn_id: str,
        *,
        break_before_pointer: bool = False,
        crash_after_pointer: bool = False,
    ) -> dict:
        """Validate staging, write the generation record, then atomically swap
        the pointer. The swap is the only commit point.

        ``break_before_pointer`` / ``crash_after_pointer`` are DEV crash-window
        injection hooks: they leave the on-disk state exactly as it would be
        after a restart at that point and raise :class:`SimulatedInterrupt`.
        """
        if break_before_pointer and crash_after_pointer:
            raise RecoveryError(REASON_UNKNOWN_TXN, "crash hooks are mutually exclusive")
        journal = self._require_journal(txn_id)
        mismatches = self._staged_mismatches(journal)
        if mismatches:
            raise RecoveryError(
                REASON_PARTIAL_WRITE,
                "staged payload does not match the journal digests: " + ", ".join(mismatches),
            )
        staged_root = self._staged_root(txn_id)
        inventory = _load_json_record(
            (staged_root / "inventory.json").read_bytes(),
            REASON_PARTIAL_WRITE, _ri.SCHEMA, "staged inventory",
        )
        dropins: dict[str, str] = {}
        for rel, digest in sorted(journal["staged"].items()):
            if not rel.startswith("dropins/"):
                continue
            name = rel[len("dropins/"):]
            dropins[name] = (staged_root / rel).read_text(encoding="utf-8")
        record = build_generation(journal["seq"], inventory, dropins)
        expected_id = record["record_sha256"]
        if expected_id != journal["gen_id"]:
            raise RecoveryError(
                REASON_PARTIAL_WRITE,
                "staged content does not reproduce the journal generation id",
            )

        # Reject a pointer change made by someone else while we staged.
        pointer = self._committed_pointer()
        if (pointer["current"] if pointer else None) != journal["previous_generation_id"]:
            raise RecoveryError(
                REASON_STATE_CORRUPT,
                "committed pointer moved while this transaction was staged; refusing to clobber it",
            )

        generations = self.root / GENERATIONS_DIR
        generations.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(self._generation_path(expected_id), record)

        journal = dict(journal)
        journal["status"] = STATUS_GENERATION_WRITTEN
        _atomic_write_json(self.journal_path, journal)
        if break_before_pointer:
            raise SimulatedInterrupt("before_pointer_swap", txn_id)

        new_pointer = {
            "schema": POINTER_SCHEMA,
            "current": expected_id,
            "previous": journal["previous_generation_id"],
            "txn_id": txn_id,
        }
        _atomic_write_json(self.pointer_path, new_pointer)
        # Post-swap: the commit is durable; never leave a pointer that cannot
        # be validated.
        self._load_generation(expected_id)
        if crash_after_pointer:
            raise SimulatedInterrupt("after_pointer_swap", txn_id)

        try:
            self.journal_path.unlink()
        except FileNotFoundError:
            pass
        self._release_lock(txn_id)
        shutil.rmtree(staged_root, ignore_errors=True)
        self._prune_staged_dir()
        return {
            "generation_id": expected_id,
            "previous_generation_id": new_pointer["previous"],
            "generation": record["generation"],
            "inventory": record["inventory"],
            "dropins": MappingProxyType(dict(record["dropins"])),
            "record_sha256": expected_id,
        }

    def apply_release(self, manifest: Mapping, dropins: Mapping[str, str] = {}, *, txn_id: str | None = None, holder: str = "") -> dict:
        """Nominal one-shot apply: ``begin_apply`` + ``commit_apply``."""
        journal = self.begin_apply(manifest, dropins, txn_id=txn_id, holder=holder)
        return self.commit_apply(journal["txn_id"])

    # -- rollback ---------------------------------------------------------------
    def rollback(self) -> dict:
        """Atomically restore the previous generation (inventory + drop-ins
        together, via one pointer swap). Fails closed -- touching nothing --
        while a transaction is pending, when the committed state is corrupt, or
        when no previous release exists."""
        self._require_no_pending()
        self._require_no_lock()
        pointer = self._committed_pointer()
        if pointer is None:
            raise RecoveryError(REASON_NO_PREVIOUS_RELEASE, "nothing is committed yet; there is nothing to roll back")
        previous = pointer["previous"]
        if previous is None:
            raise RecoveryError(
                REASON_NO_PREVIOUS_RELEASE,
                "current generation is the first release; no prior release to restore",
            )
        self._load_generation(previous)  # fail closed before any effect
        new_pointer = {
            "schema": POINTER_SCHEMA,
            "current": previous,
            "previous": pointer["current"],
            "txn_id": "rollback",
        }
        _atomic_write_json(self.pointer_path, new_pointer)
        record = self._load_generation(previous)
        return {
            "generation_id": previous,
            "previous_generation_id": new_pointer["previous"],
            "generation": record["generation"],
            "inventory": record["inventory"],
            "dropins": MappingProxyType(dict(record["dropins"])),
            "record_sha256": record["record_sha256"],
        }

    # -- restart recovery ---------------------------------------------------------
    def recover(self, *, discard_stale_lock: bool = True) -> dict:
        """Bring the store back to a consistent committed state after a crash
        or restart. Never corrupts committed state; corrupt records fail
        closed (:class:`RecoveryError`) with nothing touched."""
        journal = self._read_journal()
        if journal is None:
            pointer = self._read_pointer()
            if pointer is not None:
                self._load_generation(pointer["current"])
            try:
                lock = self._read_lock()
            except RecoveryError as exc:
                # A lock that cannot name its holder can never name a *live*
                # one either: it is stale by definition and may be discarded.
                if exc.reason != REASON_STALE_LOCK:
                    raise
                lock = {"txn_id": None, "pid": -1}
            if lock is None:
                return self._recovery_report(STATUS_RECOVERED_CLEAN, None, "nothing pending; committed state is consistent")
            if self._holder_alive(lock):
                raise RecoveryError(
                    REASON_LOCK_ACTIVE,
                    f"live holder pid {lock.get('pid')!r} still holds txn {lock['txn_id']!r}",
                )
            if not discard_stale_lock:
                raise RecoveryError(
                    REASON_STALE_LOCK,
                    f"stale lock for txn {lock['txn_id']!r} present and discarding not allowed",
                )
            self.lock_path.unlink()
            return self._recovery_report(
                STATUS_RECOVERED_STALE_LOCK_DISCARDED, lock["txn_id"],
                "stale lock discarded; committed state untouched",
            )

        if journal["status"] == STATUS_GENERATION_WRITTEN:
            pointer = self._read_pointer()
            current = pointer["current"] if pointer else None
            if current == journal["gen_id"]:
                # The commit already happened; finish only the bookkeeping.
                record = self._load_generation(current)
                try:
                    self.journal_path.unlink()
                except FileNotFoundError:
                    pass
                self._release_lock(journal["txn_id"])
                shutil.rmtree(self._staged_root(journal["txn_id"]), ignore_errors=True)
                self._prune_staged_dir()
                return self._recovery_report(
                    STATUS_RECOVERED_COMMIT_COMPLETED, journal["txn_id"],
                    "pointer already current; journal/lock cleanup finished",
                )
            # Pointer never swapped: discard the orphan generation, abort.
            if current is not None:
                self._load_generation(current)
            try:
                self._generation_path(journal["gen_id"]).unlink()
            except FileNotFoundError:
                pass
            return self._abort_journal(journal, STATUS_RECOVERED_ORPHAN_DISCARDED, "orphan generation discarded")
        return self._abort_journal(journal, STATUS_RECOVERED_ABORTED, "staged transaction aborted")

    def _abort_journal(self, journal: Mapping, status: str, detail: str) -> dict:
        pointer = self._read_pointer()
        if pointer is not None:
            self._load_generation(pointer["current"])
        try:
            self.journal_path.unlink()
        except FileNotFoundError:
            pass
        self._release_lock(journal["txn_id"])
        shutil.rmtree(self._staged_root(journal["txn_id"]), ignore_errors=True)
        self._prune_staged_dir()
        return self._recovery_report(status, journal["txn_id"], detail)

    def _recovery_report(self, status: str, txn_id: str | None, detail: str) -> dict:
        state = self.current_state()
        return {
            "schema": SCHEMA,
            "status": status,
            "txn_id": txn_id,
            "detail": detail,
            "current_generation_id": state["generation_id"] if state else None,
            "current_inventory_sha256": state["inventory"]["inventory_sha256"] if state else None,
            "source_refs": list(SOURCE_REFS),
            "systemctl_executed": SYSTEMCTL_EXECUTED,
        }


# ---------------------------------------------------------------------------
# Module-level convenience surface (thin delegations)
# ---------------------------------------------------------------------------

def apply_release(root, manifest: Mapping, dropins: Mapping[str, str] = {}, **kwargs) -> dict:
    return ReleaseStore(root).apply_release(manifest, dropins, **kwargs)


def begin_apply(root, manifest: Mapping, dropins: Mapping[str, str] = {}, **kwargs) -> dict:
    return ReleaseStore(root).begin_apply(manifest, dropins, **kwargs)


def commit_apply(root, txn_id: str, **kwargs) -> dict:
    return ReleaseStore(root).commit_apply(txn_id, **kwargs)


def rollback(root) -> dict:
    return ReleaseStore(root).rollback()


def recover(root, **kwargs) -> dict:
    return ReleaseStore(root).recover(**kwargs)


def current_state(root) -> dict | None:
    return ReleaseStore(root).current_state()


def _selfcheck() -> None:  # pragma: no cover - import-time invariants
    if SYSTEMCTL_EXECUTED or NETWORK_USED:
        raise AssertionError("external-effect guarantee violated")


_selfcheck()

__all__ = [
    "SCHEMA",
    "POINTER_SCHEMA",
    "GENERATION_SCHEMA",
    "JOURNAL_SCHEMA",
    "SOURCE_REFS",
    "SYSTEMCTL_EXECUTED",
    "NETWORK_USED",
    "POINTER_FILE",
    "JOURNAL_FILE",
    "LOCK_FILE",
    "GENERATIONS_DIR",
    "STAGED_DIR",
    "STATUS_STAGED",
    "STATUS_GENERATION_WRITTEN",
    "STATUS_RECOVERED_CLEAN",
    "STATUS_RECOVERED_ABORTED",
    "STATUS_RECOVERED_ORPHAN_DISCARDED",
    "STATUS_RECOVERED_COMMIT_COMPLETED",
    "STATUS_RECOVERED_STALE_LOCK_DISCARDED",
    "REASON_STALE_LOCK",
    "REASON_LOCK_ACTIVE",
    "REASON_UNCOMMITTED_TRANSACTION",
    "REASON_PARTIAL_WRITE",
    "REASON_STATE_CORRUPT",
    "REASON_POINTER_CORRUPT",
    "REASON_CORRUPT_JOURNAL",
    "REASON_UNKNOWN_TXN",
    "REASON_INVALID_RELEASE",
    "REASON_INVALID_TXN",
    "REASON_INVALID_DROPIP",
    "REASON_DROPIN_INVALID",
    "REASON_NO_PREVIOUS_RELEASE",
    "REASON_RELEASE_UNCHANGED",
    "GENERATED_TXN",
    "RecoveryError",
    "SimulatedInterrupt",
    "generation_record_sha256",
    "build_generation",
    "validate_generation",
    "ReleaseStore",
    "apply_release",
    "begin_apply",
    "commit_apply",
    "rollback",
    "recover",
    "current_state",
]
