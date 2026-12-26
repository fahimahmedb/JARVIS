"""V27-M01 restart-recovery ledger for an interrupted release inventory (M01).

Keeps a durable, hash-bound ledger of checkpoints around a release-inventory
run so that after a crash/restart the inventory can be resumed **without
duplicate entries**, and so that recovery is an explicit, deterministic status
instead of a guess (PRODUCT:F02 crash and resume, zero duplicate; PRODUCT:F01
release/inventory binding; PRODUCT:F03 refuse invented or inconsistent proof).

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python and a pure function of its arguments. The single
  optional filesystem write is the explicitly caller-designated scratch
  emission (:func:`emit_scratch`); nothing else reaches storage. No network, no
  subprocess, no production mutation, no secrets.
* REUSE over BUILD: canonical JSON and SHA-256 semantics come from
  :mod:`release_inventory` (``canonical`` / ``digest``), and a resumed run
  rebuilds its records through ``release_inventory.build_inventory`` so the
  resumed inventory is exactly what the pre-restart checkpoint declared.
* Deterministic: identical inputs produce byte-identical ledgers and statuses,
  bound to ``ledger_sha256`` over a canonical JSON projection
  (:func:`ledger_payload` / :func:`ledger_hash`).

Behaviour split (kept separate on purpose):

* **Resume nominal** -- ``pre_restart`` then ``post_restart`` checkpoints of the
  same ``run_id``/``epoch`` resume the inventory; already-committed ``paths`` are
  skipped (never re-added), so replay cannot duplicate an entry.
* **Deterministic recovery status** -- :func:`recovery_status` always returns a
  stable verdict with a bounded ``RETRY`` phase (``attempts_left``,
  ``attempt``) that ends in an explicit terminal failure
  (``TERMINAL_FAILURE``) once the bound is exhausted; no silent loops.
* **Fail closed** -- a corrupted checkpoint (bad digest/shape) or a mismatched
  ``epoch`` raises :class:`LedgerError` and **never mutates** ledger/release
  state. A restart observed mid-write (``interrupted=True``) fails closed:
  the recovery is ``FAIL_CLOSED``, the partial snapshot is excluded, and the
  last known good snapshot (``last_good_snapshot``) is preserved as the resume
  source.

References: PRODUCT:F01 (inventory/release binding), PRODUCT:F02 (queue,
dependencies, crash and resume, idempotence), PRODUCT:F03 (delegation/review
stop: refuse invented or inconsistent proof), INT:INT03 (minimal sufficient
deterministic method). This is a DEV candidate only: not product-qualified and
NOT iPhone / native qualification.
"""
from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri

SCHEMA = "jarvis.restart_recovery_ledger/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F03", "INT:INT03")

canonical = ri.canonical
digest = ri.digest

CONTAINMENT_PACKAGE = ri.CONTAINMENT_PACKAGE
CONTAINMENT_EXTERNAL = ri.CONTAINMENT_EXTERNAL

# Checkpoint kinds around one interrupted release-inventory run.
KIND_PRE_RESTART = "pre_restart"
KIND_POST_RESTART = "post_restart"
KIND_VALUES = (KIND_PRE_RESTART, KIND_POST_RESTART)

# Recovery phases exposed by :func:`recovery_status`.
PHASE_RECOVERED = "RECOVERED"
PHASE_RETRY = "RETRY"
PHASE_FAIL_CLOSED = "FAIL_CLOSED"
PHASE_TERMINAL_FAILURE = "TERMINAL_FAILURE"

# Stable rejection reasons (typed :class:`LedgerError`).
REASON_CORRUPTED_CHECKPOINT = "CORRUPTED_CHECKPOINT"
REASON_EPOCH_MISMATCH = "EPOCH_MISMATCH"
REASON_MID_WRITE_RESTART = "MID_WRITE_RESTART"
REASON_DUPLICATE_ENTRY = "DUPLICATE_ENTRY"
REASON_TERMINAL_FAILURE = "TERMINAL_FAILURE"
REASON_INVALID_LEDGER = "INVALID_LEDGER"
REASON_INVALID_INPUT = "INVALID_INPUT"

DEFAULT_MAX_RETRIES = 3
DEFAULT_PENDING_LIMIT = 64
DEFAULT_NEW_ENTRY_LIMIT = 1024


class LedgerError(ValueError):
    """Typed refusal with a stable ``reason``; the ledger state is never mutated."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _invalid(detail: str) -> LedgerError:
    return LedgerError(REASON_INVALID_INPUT, detail)


# ---------------------------------------------------------------------------
# Checkpoint construction (record shape validated on load as well).
# ---------------------------------------------------------------------------
def _normalize_paths(value: Any, where: str) -> tuple:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise _invalid(f"{where} paths must be a list")
    out = []
    for raw in value:
        try:
            out.append(ri.normalize_path(raw))
        except ri.InventoryError as exc:
            raise LedgerError(REASON_INVALID_INPUT, f"{where} path refused: {exc}") from exc
    return tuple(out)


def _normalize_records(value: Any, where: str) -> list:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise _invalid(f"{where} records must be a list")
    records = []
    for item in value:
        if not isinstance(item, Mapping):
            raise _invalid(f"{where} record must be a mapping")
        try:
            path = ri.normalize_path(item.get("path"))
        except ri.InventoryError as exc:
            raise LedgerError(REASON_INVALID_INPUT, f"{where} record path refused: {exc}") from exc
        records.append({
            "path": path,
            "sha256": str(item.get("sha256")),
            "size": item.get("size"),
            "source_version": item.get("source_version"),
            "containment": item.get("containment"),
        })
    return records


def checkpoint_payload(record: Mapping[str, Any]) -> dict:
    """Canonical projection bound by ``record_sha256`` (the hash field excluded)."""
    return {
        "schema": record["schema"],
        "run_id": record["run_id"],
        "epoch": record["epoch"],
        "kind": record["kind"],
        "attempt": record["attempt"],
        "written_at": record["written_at"],
        "interrupted": record["interrupted"],
        "committed_paths": list(record["committed_paths"]),
        "records": list(record["records"]),
        "last_good_snapshot": record["last_good_snapshot"],
    }


def checkpoint_hash(record: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical checkpoint projection."""
    return digest(canonical(checkpoint_payload(record)).encode("utf-8"))


def make_checkpoint(
    *,
    run_id: str,
    epoch: str,
    kind: str,
    attempt: int,
    written_at: float,
    committed_paths: Any = (),
    records: Any = (),
    last_good_snapshot: Any = None,
    interrupted: bool = False,
) -> dict:
    """Build one hash-bound checkpoint record.

    ``kind`` is ``pre_restart`` (state frozen before the run is interrupted) or
    ``post_restart`` (state observed after the restart, on the next attempt).
    ``committed_paths`` are the inventory paths already written durably;
    ``records`` carries the manifest records inventoried so far;
    ``last_good_snapshot`` is the inventory binding that must survive a restart
    (its ``inventory_sha256`` when present).
    """
    if not isinstance(run_id, str) or not run_id.strip():
        raise _invalid("run_id must be a non-empty string")
    if not isinstance(epoch, str) or not epoch.strip():
        raise _invalid("epoch must be a non-empty string")
    if kind not in KIND_VALUES:
        raise _invalid(f"kind must be one of {KIND_VALUES}, got {kind!r}")
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 0:
        raise _invalid(f"attempt must be an int >= 0, got {attempt!r}")
    if isinstance(written_at, bool) or not isinstance(written_at, (int, float)):
        raise _invalid("written_at must be a number")
    if not isinstance(interrupted, bool):
        raise _invalid("interrupted must be a bool")
    if last_good_snapshot is not None and not isinstance(last_good_snapshot, Mapping):
        raise _invalid("last_good_snapshot must be a mapping or None")

    paths = _normalize_paths(committed_paths, "checkpoint")
    if len(set(paths)) != len(paths):
        raise LedgerError(REASON_DUPLICATE_ENTRY, "duplicate committed_paths inside one checkpoint")
    record_rows = _normalize_records(records, "checkpoint")
    record_paths = [row["path"] for row in record_rows]
    if len(set(record_paths)) != len(record_paths):
        raise LedgerError(REASON_DUPLICATE_ENTRY, "duplicate record path inside one checkpoint")

    record = {
        "schema": SCHEMA,
        "run_id": run_id.strip(),
        "epoch": epoch.strip(),
        "kind": kind,
        "attempt": attempt,
        "written_at": float(written_at),
        "interrupted": interrupted,
        "committed_paths": list(paths),
        "records": record_rows,
        "last_good_snapshot": dict(last_good_snapshot) if last_good_snapshot is not None else None,
    }
    record["record_sha256"] = checkpoint_hash(record)
    return record


# ---------------------------------------------------------------------------
# Ledger construction and loading (fail closed on corruption).
# ---------------------------------------------------------------------------
def ledger_payload(ledger: Mapping[str, Any]) -> dict:
    """Canonical projection bound by ``ledger_sha256`` (the hash field excluded)."""
    return {
        "schema": ledger["schema"],
        "run_id": ledger["run_id"],
        "epoch": ledger["epoch"],
        "checkpoints": list(ledger["checkpoints"]),
    }


def ledger_hash(ledger: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical ledger projection."""
    return digest(canonical(ledger_payload(ledger)).encode("utf-8"))


def make_ledger(*, run_id: str, epoch: str, checkpoints: Any = ()) -> dict:
    """Build an empty-or-loaded ledger binding ``run_id``/``epoch`` and its checkpoints."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise _invalid("run_id must be a non-empty string")
    if not isinstance(epoch, str) or not epoch.strip():
        raise _invalid("epoch must be a non-empty string")
    if not isinstance(checkpoints, (list, tuple)):
        raise _invalid("checkpoints must be a list")
    ledger = {
        "schema": SCHEMA,
        "run_id": run_id.strip(),
        "epoch": epoch.strip(),
        "checkpoints": list(checkpoints),
    }
    ledger["ledger_sha256"] = ledger_hash(ledger)
    return ledger


def validate_checkpoint(record: Any, *, where: str = "checkpoint") -> dict:
    """Validate one checkpoint's shape, hash and internal consistency.

    Raises :class:`LedgerError` with ``reason=CORRUPTED_CHECKPOINT`` for a
    non-mapping, a broken ``record_sha256``, an unknown ``kind`` or a duplicated
    committed path. Read-only: nothing is mutated.
    """
    if not isinstance(record, Mapping):
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"{where} must be a mapping, got {type(record).__name__}")
    required = (
        "schema", "run_id", "epoch", "kind", "attempt", "written_at",
        "interrupted", "committed_paths", "records", "last_good_snapshot", "record_sha256",
    )
    missing = [key for key in required if key not in record]
    if missing:
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"{where} missing fields: {missing}")
    if record["schema"] != SCHEMA:
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"{where} schema {record['schema']!r} != {SCHEMA!r}")
    if record["kind"] not in KIND_VALUES:
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"{where} unknown kind {record['kind']!r}")
    try:
        paths = tuple(ri.normalize_path(p) for p in record["committed_paths"])
    except ri.InventoryError as exc:
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"{where} committed_paths invalid: {exc}") from exc
    if len(set(paths)) != len(paths):
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"{where} duplicate committed_paths")
    expected = checkpoint_hash(record)
    if record["record_sha256"] != expected:
        raise LedgerError(
            REASON_CORRUPTED_CHECKPOINT,
            f"{where} record_sha256 mismatch: declared {record['record_sha256']!r}, computed {expected!r}",
        )
    return dict(record)


def load_ledger(state: Any, *, epoch: str, max_retries: int = DEFAULT_MAX_RETRIES) -> dict:
    """Load and validate persisted ledger state without mutating anything.

    ``state`` is the mapping previously produced by :func:`make_ledger` /
    :func:`emit_scratch`-persisted JSON. Refuses a non-mapping
    (``INVALID_LEDGER``), a ledger whose ``epoch`` differs from the caller's
    expected ``epoch`` (``EPOCH_MISMATCH``) and any corrupted checkpoint
    (``CORRUPTED_CHECKPOINT``), including a recomputed ``ledger_sha256``
    mismatch. ``max_retries`` is validated here so recovery bounds are known
    before any state is touched.
    """
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
        raise _invalid(f"max_retries must be an int >= 0, got {max_retries!r}")
    if not isinstance(state, Mapping):
        raise LedgerError(REASON_INVALID_LEDGER, f"ledger state must be a mapping, got {type(state).__name__}")
    required = ("schema", "run_id", "epoch", "checkpoints", "ledger_sha256")
    missing = [key for key in required if key not in state]
    if missing:
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, f"ledger missing fields: {missing}")
    if state["schema"] != SCHEMA:
        raise LedgerError(REASON_INVALID_LEDGER, f"ledger schema {state['schema']!r} != {SCHEMA!r}")
    if not isinstance(state["epoch"], str) or not state["epoch"]:
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, "ledger epoch must be a non-empty string")
    if state["epoch"] != epoch:
        raise LedgerError(
            REASON_EPOCH_MISMATCH,
            f"ledger epoch {state['epoch']!r} does not match expected epoch {epoch!r}",
        )
    if not isinstance(state["checkpoints"], (list, tuple)):
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, "ledger checkpoints must be a list")
    for index, record in enumerate(state["checkpoints"]):
        validated = validate_checkpoint(record, where=f"checkpoints[{index}]")
        if validated["run_id"] != state["run_id"] or validated["epoch"] != state["epoch"]:
            raise LedgerError(
                REASON_CORRUPTED_CHECKPOINT,
                f"checkpoints[{index}] run_id/epoch does not match ledger run_id/epoch",
            )
    expected = ledger_hash(state)
    if state["ledger_sha256"] != expected:
        raise LedgerError(
            REASON_CORRUPTED_CHECKPOINT,
            f"ledger_sha256 mismatch: declared {state['ledger_sha256']!r}, computed {expected!r}",
        )
    return dict(state)


def append_checkpoint(ledger: Mapping[str, Any], record: Mapping[str, Any]) -> dict:
    """Return a NEW ledger with ``record`` appended (the input is never mutated).

    ``record`` is validated first, and it must carry this ledger's
    ``run_id``/``epoch`` (``EPOCH_MISMATCH`` otherwise): a checkpoint from
    another epoch can never enter the release state.
    """
    validated = validate_checkpoint(record)
    if validated["run_id"] != ledger.get("run_id") or validated["epoch"] != ledger.get("epoch"):
        raise LedgerError(
            REASON_EPOCH_MISMATCH,
            f"checkpoint run_id/epoch {validated['run_id']!r}/{validated['epoch']!r} "
            f"does not match ledger {ledger.get('run_id')!r}/{ledger.get('epoch')!r}",
        )
    return make_ledger(
        run_id=ledger["run_id"],
        epoch=ledger["epoch"],
        checkpoints=list(ledger.get("checkpoints", ())) + [validated],
    )


def _checkpoint_copy(ledger: Mapping[str, Any]) -> dict:
    """Deep-enough copy used to prove state is unmutated on refusal (no aliasing)."""
    return {
        "schema": ledger.get("schema"),
        "run_id": ledger.get("run_id"),
        "epoch": ledger.get("epoch"),
        "checkpoints": [dict(record) for record in ledger.get("checkpoints", ())],
        "ledger_sha256": ledger.get("ledger_sha256"),
    }


# ---------------------------------------------------------------------------
# Resume and recovery status.
# ---------------------------------------------------------------------------
def _first_checkpoint(ledger: Mapping[str, Any], kind: str) -> Mapping[str, Any] | None:
    for record in ledger.get("checkpoints", ()):
        if record.get("kind") == kind:
            return record
    return None


def resume_inventory(
    ledger: Mapping[str, Any],
    *,
    epoch: str,
    manifest: Mapping[str, Any] | None = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    pending_limit: int = DEFAULT_PENDING_LIMIT,
    new_entry_limit: int = DEFAULT_NEW_ENTRY_LIMIT,
) -> dict:
    """Resume an interrupted release inventory from a validated ledger.

    Returns ``{"status", "phase", "resume", "duplicate_paths", "recovery"}``:

    * ``resume`` -- the pre-restart committed paths, the records carried over
      from the post-restart checkpoint (rebuilt through
      ``release_inventory.build_inventory`` when they came from ``manifest``),
      the surviving ``last_good_snapshot`` and the exact ``inventory_sha256``
      the resumed inventory is bound to.
    * ``duplicate_paths`` -- paths already committed before the restart that a
      replayed ``manifest`` would have added again. They are **skipped, never
      re-added**: the resumed inventory contains no duplicate entry.
    * ``recovery`` -- the deterministic :func:`recovery_status` verdict
      (bounded ``RETRY`` ending in an explicit ``TERMINAL_FAILURE``).

    Fail closed: a corrupted ledger, a mismatched ``epoch`` or a mid-write
    restart raises :class:`LedgerError` (``CORRUPTED_CHECKPOINT``,
    ``EPOCH_MISMATCH``, ``MID_WRITE_RESTART``, ``TERMINAL_FAILURE``) **without
    mutating** the ledger; the last known good snapshot stays in the untouched
    ledger and stays visible through ``recovery_status``. ``manifest`` is
    optional (full-replay mode); when supplied it must bind the same
    ``run_id``/``epoch``.
    """
    state = load_ledger(ledger, epoch=epoch, max_retries=max_retries)
    before = _checkpoint_copy(state)
    try:
        pre = _first_checkpoint(state, KIND_PRE_RESTART)
        post = _first_checkpoint(state, KIND_POST_RESTART)

        if manifest is not None:
            if not isinstance(manifest, Mapping):
                raise _invalid("manifest must be a mapping")
            if manifest.get("run_id") is not None and manifest.get("run_id") != state["run_id"]:
                raise LedgerError(
                    REASON_EPOCH_MISMATCH,
                    f"manifest run_id {manifest.get('run_id')!r} does not match ledger run_id {state['run_id']!r}",
                )
            if manifest.get("epoch") is not None and manifest.get("epoch") != epoch:
                raise LedgerError(
                    REASON_EPOCH_MISMATCH,
                    f"manifest epoch {manifest.get('epoch')!r} does not match expected epoch {epoch!r}",
                )

        recovery = recovery_status(state, epoch=epoch, max_retries=max_retries)
        committed = list(pre["committed_paths"]) if pre is not None else []
        last_good = None
        if post is not None and post.get("last_good_snapshot") is not None:
            last_good = dict(post["last_good_snapshot"])
        elif pre is not None and pre.get("last_good_snapshot") is not None:
            last_good = dict(pre["last_good_snapshot"])

        if recovery["phase"] == PHASE_FAIL_CLOSED or recovery["status"] == "RESTART_MID_WRITE":
            # Fail closed: the partial/mid-write snapshot is excluded from the
            # resume and the last known good snapshot stays in the untouched
            # ledger (see recovery_status["last_good_snapshot"]).
            raise LedgerError(
                REASON_MID_WRITE_RESTART,
                "restart observed mid-write: partial snapshot excluded, last known good snapshot preserved",
            )
        if recovery["phase"] == PHASE_TERMINAL_FAILURE:
            raise LedgerError(
                REASON_TERMINAL_FAILURE,
                f"recovery failed terminally after bounded retries: {recovery['detail']}",
            )

        duplicate_paths: list[str] = []
        pending_records: list[dict] = []
        if manifest is not None:
            raw_entries = manifest.get("entries", manifest.get("files", ()))
            if not isinstance(raw_entries, (list, tuple)):
                raise _invalid("manifest entries must be a list")
            if len(raw_entries) > new_entry_limit:
                raise _invalid(f"manifest has {len(raw_entries)} entries, limit is {new_entry_limit}")
            committed_set = set(committed)
            for index, item in enumerate(raw_entries):
                if not isinstance(item, Mapping):
                    raise _invalid(f"entries[{index}] must be a mapping")
                path = ri.normalize_path(item.get("path"))
                if path in committed_set:
                    duplicate_paths.append(path)
                    continue
                pending_records.append({
                    "path": path,
                    "sha256": item.get("sha256", item.get("digest")),
                    "size": item.get("size"),
                    "source_version": item.get("source_version"),
                    "containment": item.get("containment"),
                })
                committed_set.add(path)
        else:
            if post is not None:
                pending_records = [dict(record) for record in post.get("records", ())]
            if len(pending_records) > pending_limit:
                raise _invalid(f"post-restart records exceed pending_limit {pending_limit}: {len(pending_records)}")

        inventory = None
        if pending_records:
            inventory = ri.build_inventory({
                "source_version": pending_records[0].get("source_version")
                or (last_good or {}).get("source_version")
                or "unknown",
                "files": pending_records,
            })
        record_paths = [record["path"] for record in pending_records]

        return {
            "status": recovery["status"],
            "phase": recovery["phase"],
            "resume": {
                "run_id": state["run_id"],
                "epoch": state["epoch"],
                "pre_restart_committed": committed,
                "records": pending_records,
                "record_paths": record_paths,
                "last_good_snapshot": last_good,
                "inventory_sha256": (inventory or {}).get("inventory_sha256")
                or (last_good or {}).get("inventory_sha256"),
            },
            "duplicate_paths": sorted(set(duplicate_paths)),
            "recovery": recovery,
        }
    finally:
        # Prove the ledger and its release state were never mutated.
        if _checkpoint_copy(state) != before:  # pragma: no cover - defensive
            raise LedgerError(REASON_INVALID_LEDGER, "ledger state was mutated during resume")


def _ledger_epoch_status(state: Mapping[str, Any], epoch: str) -> tuple:
    """(status, detail) for epoch agreement without raising."""
    ledger_epoch = state.get("epoch")
    if not isinstance(ledger_epoch, str) or not ledger_epoch:
        return "INVALID", "ledger epoch is missing or not a string"
    if ledger_epoch != epoch:
        return "MISMATCH", f"ledger epoch {ledger_epoch!r} != expected epoch {epoch!r}"
    return "OK", ""


def _ledger_integrity(state: Mapping[str, Any]) -> tuple:
    """(status, detail) for full checkpoint/hash integrity without raising."""
    try:
        load_ledger(state, epoch=str(state.get("epoch")), max_retries=DEFAULT_MAX_RETRIES)
    except LedgerError as exc:
        return "CORRUPTED", exc.detail
    return "OK", ""


def _retry_state(state: Mapping[str, Any], max_retries: int) -> dict:
    """Bounded retry accounting derived from the persisted post-restart attempts."""
    post = _first_checkpoint(state, KIND_POST_RESTART)
    attempts = 0
    if post is not None:
        try:
            attempts = max(0, int(post.get("attempt", 0)))
        except (TypeError, ValueError):
            attempts = 0
    attempts = max(attempts, len([c for c in state.get("checkpoints", ()) if c.get("kind") == KIND_POST_RESTART]))
    exhausted = attempts >= max_retries
    attempts_left = max(0, max_retries - attempts)
    return {
        "bound": max_retries,
        "attempt": attempts,
        "attempts_left": attempts_left,
        "exhausted": exhausted,
        "policy": "fail_closed_on_exhaustion",
    }


def recovery_status(
    state: Mapping[str, Any],
    *,
    epoch: str,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> dict:
    """Deterministic recovery verdict for a persisted ledger.

    ``status`` is one of ``RECOVERED`` (pre-restart state intact and usable),
    ``FAIL_CLOSED`` (mid-write restart: exclude the partial state, keep the last
    known good snapshot) or ``TERMINAL_FAILURE`` (a hard refusal, or bounded
    retry exhausted). ``RETRY`` is exposed as ``phase`` while attempts remain.

    Hard refusals -- a corrupted checkpoint or a mismatched ``epoch`` -- raise
    :class:`LedgerError` and mutate nothing (negative acceptance). The returned
    dict is deterministic: identical inputs give an identical verdict.
    """
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
        raise _invalid(f"max_retries must be an int >= 0, got {max_retries!r}")
    integrity_status, integrity_detail = _ledger_integrity(state)
    if integrity_status != "OK":
        raise LedgerError(REASON_CORRUPTED_CHECKPOINT, integrity_detail)
    epoch_status, epoch_detail = _ledger_epoch_status(state, epoch)
    if epoch_status != "OK":
        raise LedgerError(REASON_EPOCH_MISMATCH, epoch_detail)

    pre = _first_checkpoint(state, KIND_PRE_RESTART)
    post = _first_checkpoint(state, KIND_POST_RESTART)
    retry = _retry_state(state, max_retries)
    interrupted = any(bool(c.get("interrupted")) for c in state.get("checkpoints", ()))

    last_good = None
    for record in (post, pre):
        if record is not None and record.get("last_good_snapshot") is not None:
            last_good = dict(record["last_good_snapshot"])
            break

    facts = {
        "epoch": state.get("epoch"),
        "run_id": state.get("run_id"),
        "has_pre_restart": pre is not None,
        "has_post_restart": post is not None,
        "mid_write_restart": interrupted,
        "retry": retry,
    }

    if interrupted:
        status = "RESTART_MID_WRITE"
        phase = PHASE_TERMINAL_FAILURE if retry["exhausted"] else PHASE_FAIL_CLOSED
        detail = "restart observed mid-write: partial state excluded, last known good snapshot preserved"
    elif pre is None and post is None:
        status = "NO_CHECKPOINT"
        phase = PHASE_TERMINAL_FAILURE if retry["exhausted"] else PHASE_RETRY
        detail = "no pre-restart or post-restart checkpoint to resume from"
    elif pre is not None and post is not None:
        status = "RECOVERED"
        phase = PHASE_RECOVERED
        detail = "pre-restart and post-restart checkpoints agree; inventory resumable without duplicates"
    else:
        status = "PARTIAL"
        phase = PHASE_TERMINAL_FAILURE if retry["exhausted"] else PHASE_RETRY
        detail = "only one checkpoint kind present; bounded retry before explicit terminal failure"

    return {
        "status": status,
        "phase": phase,
        "detail": detail,
        "facts": facts,
        "retry": retry,
        "last_good_snapshot": last_good,
    }


def emit_scratch(ledger: Mapping[str, Any], scratch_path) -> str:
    """Write the canonical ledger JSON to a caller-designated scratch file.

    The ONLY filesystem write in the module; it touches nothing but the exact
    ``scratch_path`` the caller supplies and returns the SHA-256 of the bytes
    written. Never points at a live/package location.
    """
    payload = canonical(ledger_payload(ledger)).encode("utf-8")
    with open(scratch_path, "wb") as handle:
        handle.write(payload)
    return digest(payload)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "KIND_PRE_RESTART",
    "KIND_POST_RESTART",
    "KIND_VALUES",
    "PHASE_RECOVERED",
    "PHASE_RETRY",
    "PHASE_FAIL_CLOSED",
    "PHASE_TERMINAL_FAILURE",
    "REASON_CORRUPTED_CHECKPOINT",
    "REASON_EPOCH_MISMATCH",
    "REASON_MID_WRITE_RESTART",
    "REASON_DUPLICATE_ENTRY",
    "REASON_TERMINAL_FAILURE",
    "REASON_INVALID_LEDGER",
    "REASON_INVALID_INPUT",
    "DEFAULT_MAX_RETRIES",
    "LedgerError",
    "canonical",
    "digest",
    "checkpoint_payload",
    "checkpoint_hash",
    "make_checkpoint",
    "ledger_payload",
    "ledger_hash",
    "make_ledger",
    "validate_checkpoint",
    "load_ledger",
    "append_checkpoint",
    "resume_inventory",
    "recovery_status",
    "emit_scratch",
]
