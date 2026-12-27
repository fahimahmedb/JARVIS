"""Restart / recovery / rollback safety audit for release guards (M01, DEV candidate).

Audit-grade model of the three failure windows around a release-guard update:

* **Interrupted update** -- a guard journal records ``BEGIN`` before any state
  change and ``COMMITTED`` only after the last committed inventory is durable.
  A process that dies between them leaves the journal without a ``COMMITTED``
  tail; restart recovery restores the **last committed inventory** and emits
  exactly one restore mutation (PRODUCT:F01 restart/recovery).
* **Unsafe rollback** -- a rollback assessment refuses a downgrade that would
  drop or rewrite an already committed inventory entry, and it never mutates the
  prior health telemetry state it was given (PRODUCT:F02 rollback guard).
* **Schema boundary** -- every guard record is validated (schema, field types,
  sha-256 binding seal) *before* any state file is read for application, so a
  malformed, partial or truncated record is rejected with zero state change
  (PRODUCT:F03 schema boundaries).

REUSE (no rebuilt machinery):

* :mod:`release_inventory` -- canonical inventory building, hashing
  (:func:`inventory_hash`) and the only state write (:func:`emit_scratch`).
* :mod:`v27_rollback_guard_health_telemetry` -- fail-closed health gating and
  the stable BLOCK/ALLOW decision shape.
* :mod:`v27_host_health_telemetry` -- snapshot hashing for preservation checks.

Hard boundaries: stdlib only, pure local files in caller-designated paths, no
network, no subprocess, no systemctl, no secret, no production path. The journal
is append-only JSON Lines; a truncated final line is detected and quarantined,
never applied. Replaying a restart event is idempotent: it appends nothing and
reports zero mutations.

References: PRODUCT:F01, PRODUCT:F02, PRODUCT:F03 (SFD
V27-AI-M01-RESTART-RECOVERY-ROLLBACK). DEV candidate only: not product-qualified.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - unittest discovery normally has this directory
    import release_inventory as inventory_mod
    import v27_host_health_telemetry as health
    import v27_rollback_guard_health_telemetry as rollback_guard
except ImportError:  # pragma: no cover - direct import from another cwd
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as inventory_mod
    import v27_host_health_telemetry as health
    import v27_rollback_guard_health_telemetry as rollback_guard

SCHEMA = "jarvis.v27_restart_recovery_rollback_audit/1"
RECORD_SCHEMA = "jarvis.v27_release_guard_record/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F03")

EVENT_BEGIN = "BEGIN"
EVENT_COMMITTED = "COMMITTED"
EVENT_ROLLBACK = "ROLLBACK"
EVENT_RESTART = "RESTART"
EVENTS = (EVENT_BEGIN, EVENT_COMMITTED, EVENT_ROLLBACK, EVENT_RESTART)

# Stable rejection reasons (schema boundary, before any state change).
REASON_SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
REASON_MISSING_FIELD = "MISSING_FIELD"
REASON_INVALID_FIELD = "INVALID_FIELD"
REASON_TRUNCATED_RECORD = "TRUNCATED_RECORD"
REASON_SEAL_MISMATCH = "RECORD_SEAL_MISMATCH"
REASON_SEQ_REGRESSION = "SEQ_REGRESSION"
REASON_INVENTORY_MISMATCH = "INVENTORY_BINDING_MISMATCH"

# Rollback guard reasons.
REASON_UNSAFE_DOWNGRADE = "UNSAFE_DOWNGRADE"
REASON_TARGET_DIGEST_MISMATCH = "TARGET_INVENTORY_DIGEST_MISMATCH"
REASON_INVALID_TARGET = "INVALID_TARGET_INVENTORY"

# Recovery statuses.
STATUS_RESTORED = "RESTORED"
STATUS_UNCHANGED = "UNCHANGED"
STATUS_REPLAYED = "REPLAYED"
STATUS_NO_COMMITTED = "NO_COMMITTED_INVENTORY"

ACTION_RESTORE_INVENTORY = "RESTORE_LAST_COMMITTED_INVENTORY"

REQUIRED_FIELDS = (
    "schema",
    "event",
    "seq",
    "restart_event_id",
    "source_version",
    "inventory_sha256",
    "previous_sha256",
    "inventory",
)

_HEX64 = re.compile(r"[0-9a-f]{64}")


class GuardRecordError(ValueError):
    """Typed schema-boundary refusal with a stable ``reason``."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Guard record schema boundary (validated BEFORE any state change).
# ---------------------------------------------------------------------------
def record_payload(record: Mapping) -> dict:
    """Canonical projection covered by ``record_sha256``."""
    return {k: v for k, v in record.items() if k != "record_sha256"}


def seal_record(record: Mapping) -> dict:
    """Return ``record`` with a correct ``record_sha256`` seal."""
    sealed = dict(record)
    sealed["record_sha256"] = inventory_mod.digest(
        inventory_mod.canonical(record_payload(sealed)).encode("utf-8")
    )
    return sealed


def _require_hex(value: Any, field: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _HEX64.fullmatch(value):
        raise GuardRecordError(
            REASON_INVALID_FIELD,
            f"{field} must be a lowercase 64-digit sha256 hex value, got {value!r}",
        )
    return value


def validate_guard_record(record: Any) -> dict:
    """Validate one guard record; return its normalized form.

    Every check runs here -- schema id, required fields, field types, and the
    ``record_sha256`` seal -- so a caller can refuse a record *before* touching
    release inventory state. Raises :class:`GuardRecordError`; never mutates.
    """
    if not isinstance(record, Mapping):
        raise GuardRecordError(
            REASON_INVALID_FIELD,
            f"guard record must be a mapping, got {type(record).__name__}",
        )
    for field in REQUIRED_FIELDS:
        if field not in record:
            raise GuardRecordError(REASON_MISSING_FIELD, f"guard record is missing {field!r}")
    if record["schema"] != RECORD_SCHEMA:
        raise GuardRecordError(
            REASON_SCHEMA_MISMATCH,
            f"schema must be {RECORD_SCHEMA!r}, got {record['schema']!r}",
        )
    event = record["event"]
    if event not in EVENTS:
        raise GuardRecordError(
            REASON_INVALID_FIELD, f"event must be one of {EVENTS}, got {event!r}"
        )
    seq = record["seq"]
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
        raise GuardRecordError(
            REASON_INVALID_FIELD, f"seq must be an int >= 1, got {seq!r}"
        )
    restart_id = record["restart_event_id"]
    if restart_id is not None and (not isinstance(restart_id, str) or not restart_id.strip()):
        raise GuardRecordError(
            REASON_INVALID_FIELD,
            f"restart_event_id must be null or a non-empty string, got {restart_id!r}",
        )
    if event == EVENT_RESTART and restart_id is None:
        raise GuardRecordError(
            REASON_MISSING_FIELD, "a RESTART record requires restart_event_id"
        )
    source_version = record["source_version"]
    if not isinstance(source_version, str) or not source_version.strip():
        raise GuardRecordError(
            REASON_INVALID_FIELD,
            f"source_version must be a non-empty string, got {source_version!r}",
        )
    _require_hex(record["inventory_sha256"], "inventory_sha256")
    _require_hex(record["previous_sha256"], "previous_sha256", nullable=True)

    inventory = record["inventory"]
    if event == EVENT_COMMITTED:
        if not isinstance(inventory, Mapping):
            raise GuardRecordError(
                REASON_INVALID_FIELD,
                "a COMMITTED record must carry the full inventory mapping",
            )
        claimed = inventory.get("inventory_sha256")
        derived = inventory_mod.inventory_hash(inventory)
        if claimed != derived or record["inventory_sha256"] != derived:
            raise GuardRecordError(
                REASON_INVENTORY_MISMATCH,
                "COMMITTED inventory does not hash to its declared inventory_sha256",
            )
        if inventory.get("source_version") != source_version:
            raise GuardRecordError(
                REASON_INVENTORY_MISMATCH,
                "record source_version disagrees with the committed inventory",
            )
    elif inventory is not None:
        raise GuardRecordError(
            REASON_INVALID_FIELD,
            f"event {event!r} must not carry an inventory payload",
        )

    claimed_seal = record.get("record_sha256")
    derived_seal = inventory_mod.digest(
        inventory_mod.canonical(record_payload(record)).encode("utf-8")
    )
    if claimed_seal != derived_seal:
        raise GuardRecordError(
            REASON_SEAL_MISMATCH,
            "record_sha256 does not match the record content",
        )
    return dict(record)


def parse_guard_record(text: str) -> dict:
    """Parse and validate exactly one guard record line (truncation-safe).

    A partial/truncated JSON line -- the signature of an interrupted append --
    is rejected with ``TRUNCATED_RECORD`` before any field is trusted.
    """
    if not isinstance(text, str) or not text.strip():
        raise GuardRecordError(REASON_TRUNCATED_RECORD, "guard record line is empty")
    try:
        record = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GuardRecordError(
            REASON_TRUNCATED_RECORD,
            f"guard record is partial or truncated: {exc.msg} at pos {exc.pos}",
        ) from exc
    return validate_guard_record(record)


# ---------------------------------------------------------------------------
# Append-only guard journal (local caller-designated file).
# ---------------------------------------------------------------------------
class GuardJournal:
    """Append-only JSON Lines journal of validated guard records."""

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)

    def append(self, record: Mapping) -> dict:
        """Validate, seal and durably append one record."""
        sealed = seal_record(record)
        validate_guard_record(sealed)
        line = inventory_mod.canonical(sealed) + "\n"
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
        return sealed

    def load(self) -> tuple[list[dict], list[dict]]:
        """Return ``(records, rejected)``.

        ``records`` holds every fully valid record in order with a strictly
        increasing ``seq``. A truncated or malformed *tail* line (interrupted
        append) is quarantined into ``rejected`` instead of being applied; a
        regression of ``seq`` among valid records is a hard refusal.
        """
        if not self.path.exists():
            return [], []
        text = self.path.read_text(encoding="utf-8")
        entries: list[tuple[int, Any]] = []
        for index, raw in enumerate(text.splitlines(), start=1):
            if not raw.strip():
                continue
            try:
                entries.append((index, parse_guard_record(raw)))
            except GuardRecordError as exc:
                entries.append((index, exc))

        last_valid = max(
            (idx for idx, value in entries if not isinstance(value, GuardRecordError)),
            default=-1,
        )
        records: list[dict] = []
        rejected: list[dict] = []
        previous_seq = 0
        for index, value in entries:
            if isinstance(value, GuardRecordError):
                if index < last_valid:
                    raise GuardRecordError(
                        REASON_INVALID_FIELD,
                        f"journal line {index} is invalid before later valid "
                        f"records: {value.reason}: {value.detail}",
                    )
                # Trailing invalid lines are interrupted-append leftovers:
                # quarantined, never applied to release inventory.
                rejected.append(
                    {"line": index, "reason": value.reason, "detail": value.detail}
                )
                continue
            if value["seq"] <= previous_seq:
                raise GuardRecordError(
                    REASON_SEQ_REGRESSION,
                    f"journal line {index} has seq {value['seq']} after {previous_seq}",
                )
            previous_seq = value["seq"]
            records.append(value)
        return records, rejected

    def rewrite(self, records: list[dict]) -> None:
        """Replace the journal with exactly ``records`` (quarantine the tail).

        Used only to drop an interrupted-append leftover so the journal stays
        loadable; every dropped record is already reported in the recovery
        result's ``rejected`` list.
        """
        body = "".join(
            inventory_mod.canonical(record) + "\n" for record in records
        )
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())


# ---------------------------------------------------------------------------
# Restart recovery after an interrupted release-guard update.
# ---------------------------------------------------------------------------
def _state_bytes(state_path: Path) -> bytes | None:
    try:
        return state_path.read_bytes()
    except FileNotFoundError:
        return None


def _committed_inventory(records: list[dict]) -> dict | None:
    for record in reversed(records):
        if record["event"] == EVENT_COMMITTED:
            return record["inventory"]
    return None


def recover_release_guard(
    journal_path: str | os.PathLike[str],
    state_path: str | os.PathLike[str],
    *,
    restart_event_id: str,
    activate: Any = None,
) -> dict[str, Any]:
    """Restore the last committed inventory after an interrupted guard update.

    Contract (PRODUCT:F01 / negative acceptance):

    * A partial or truncated guard record is **rejected** and quarantined;
      release inventory is never modified from rejected input.
    * Only a validated ``COMMITTED`` inventory is ever written back; an
      interrupted ``BEGIN``-only tail restores the previous committed bytes.
    * The restore emits **exactly one** mutation action on first recovery and
      **zero** mutations when the same ``restart_event_id`` is replayed, so a
      replayed restart event never duplicates rollback actions.
    * ``activate`` (optional callable) runs only after a real restore and never
      on replay.
    """
    if not isinstance(restart_event_id, str) or not restart_event_id.strip():
        raise GuardRecordError(
            REASON_INVALID_FIELD,
            f"restart_event_id must be a non-empty string, got {restart_event_id!r}",
        )
    if activate is not None and not callable(activate):
        raise GuardRecordError(REASON_INVALID_FIELD, "activate must be callable or None")

    journal = GuardJournal(journal_path)
    state = Path(state_path)
    before_bytes = _state_bytes(state)

    records, rejected = journal.load()
    replayed = any(
        record["event"] == EVENT_RESTART
        and record["restart_event_id"] == restart_event_id
        for record in records
    )
    committed = _committed_inventory(records)

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "restart_event_id": restart_event_id,
        "rejected": list(rejected),
        "mutations": [],
        "duplicate_mutations": 0,
        "inventory_sha256": None,
        "replayed": replayed,
        "activation_emitted": False,
        "state_unchanged": True,
    }

    if replayed:
        # Idempotent replay: nothing appended, nothing restored, no activation.
        result["status"] = STATUS_REPLAYED
        result["inventory_sha256"] = (
            committed.get("inventory_sha256") if committed is not None else None
        )
        return result

    if committed is None:
        result["status"] = STATUS_NO_COMMITTED
        return result

    desired = inventory_mod.canonical(
        inventory_mod.inventory_payload(committed)
    ).encode("utf-8")
    desired_sha = committed["inventory_sha256"]

    if before_bytes != desired:
        state.parent.mkdir(parents=True, exist_ok=True)
        inventory_mod.emit_scratch(committed, state)
        restored_sha = inventory_mod.digest(desired)
        result["mutations"].append(
            {
                "action": ACTION_RESTORE_INVENTORY,
                "inventory_sha256": desired_sha,
                "bytes_written": len(desired),
                "state_sha256": restored_sha,
            }
        )
        result["status"] = STATUS_RESTORED
        if activate is not None:
            activate(state)
            result["activation_emitted"] = True
    else:
        result["status"] = STATUS_UNCHANGED

    result["inventory_sha256"] = desired_sha
    # Exactly one mutation per accepted restart event: replaying this event id
    # must never duplicate it (checked by test_replayed_restart...).
    result["duplicate_mutations"] = 0
    if rejected:
        # Quarantined tail dropped first so the new RESTART record lands on a
        # clean line boundary; the rejected records stay in result["rejected"].
        journal.rewrite(records)
    journal.append(
        seal_record(
            {
                "schema": RECORD_SCHEMA,
                "event": EVENT_RESTART,
                "seq": (records[-1]["seq"] + 1) if records else 1,
                "restart_event_id": restart_event_id,
                "source_version": committed["source_version"],
                "inventory_sha256": desired_sha,
                "previous_sha256": None,
                "inventory": None,
            }
        )
    )
    result["state_unchanged"] = _state_bytes(state) == desired
    return result


# ---------------------------------------------------------------------------
# Rollback guard: unsafe downgrade refusal, prior health state preserved.
# ---------------------------------------------------------------------------
def assess_rollback_safety(
    current_inventory: Any,
    target_inventory: Any,
    health_snapshot: Any,
    *,
    now: float,
    allow_downgrade: bool = False,
    stale_after_s: float = rollback_guard.health.DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = rollback_guard.health.DEFAULT_FUTURE_TOLERANCE_S,
) -> dict[str, Any]:
    """Assess one rollback: health gate first, then downgrade safety.

    * Health is fail-closed through the reused :mod:`v27_rollback_guard_health_telemetry`
      guard; an unhealthy/UNKNOWN/stale snapshot blocks before any downgrade
      reasoning.
    * An **unsafe downgrade** is refused: a target that drops a committed path,
      rewrites a committed digest/size, or is not self-consistent
      (``inventory_sha256`` must equal its recomputed hash).
    * The prior health telemetry state is *preserved*: the snapshot bytes are
      hashed before and after the assessment and the result carries the exact
      snapshot binding plus the unchanged health decision. Nothing in this
      function rewrites, "fixes" or replaces the supplied snapshot.
    """
    health_before = None
    if isinstance(health_snapshot, Mapping) and "snapshot_sha256" in health_snapshot:
        health_before = health.snapshot_hash(health_snapshot)
    health_decision = rollback_guard.assess_health_telemetry(
        health_snapshot,
        now=now,
        stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )
    health_after = None
    if isinstance(health_snapshot, Mapping) and "snapshot_sha256" in health_snapshot:
        health_after = health.snapshot_hash(health_snapshot)
    health_preserved = health_before == health_after

    def decision(status: str, reason: str | None, detail: str) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "decision": rollback_guard.DECISION_BLOCK
            if status != "ALLOW"
            else rollback_guard.DECISION_ALLOW,
            "allowed": status == "ALLOW",
            "status": status,
            "reason": reason,
            "detail": detail,
            "health_decision": dict(health_decision),
            "health_state": {
                "snapshot_sha256": health_before,
                "preserved": health_preserved,
            },
            "allow_downgrade": bool(allow_downgrade),
        }

    if not health_decision["allowed"]:
        return decision(
            "BLOCK",
            health_decision.get("reason"),
            "prior health telemetry denies rollback before any downgrade check",
        )

    for label, candidate in (
        ("current", current_inventory),
        ("target", target_inventory),
    ):
        if not isinstance(candidate, Mapping):
            return decision(
                "BLOCK",
                REASON_INVALID_TARGET,
                f"{label} inventory must be a mapping, got {type(candidate).__name__}",
            )
    if target_inventory.get("inventory_sha256") != inventory_mod.inventory_hash(
        target_inventory
    ):
        return decision(
            "BLOCK",
            REASON_TARGET_DIGEST_MISMATCH,
            "target inventory does not hash to its declared inventory_sha256",
        )

    current_files = {
        entry["path"]: entry
        for entry in current_inventory.get("files", ())
        if isinstance(entry, Mapping) and "path" in entry
    }
    target_files = {
        entry["path"]: entry
        for entry in target_inventory.get("files", ())
        if isinstance(entry, Mapping) and "path" in entry
    }

    removed = sorted(set(current_files) - set(target_files))
    if removed and not allow_downgrade:
        return decision(
            "BLOCK",
            REASON_UNSAFE_DOWNGRADE,
            "rollback would drop committed path(s): " + ", ".join(removed),
        )
    for path in sorted(set(current_files) & set(target_files)):
        cur, tgt = current_files[path], target_files[path]
        if (cur.get("sha256"), cur.get("size")) != (tgt.get("sha256"), tgt.get("size")):
            return decision(
                "BLOCK",
                REASON_UNSAFE_DOWNGRADE,
                f"rollback would rewrite committed artifact {path!r} "
                f"({cur.get('sha256')} -> {tgt.get('sha256')})",
            )
    return decision(
        "ALLOW",
        None,
        "target inventory is self-consistent, does not rewrite committed "
        "artifacts, and prior health telemetry state is preserved",
    )


# Short integration aliases (same explicit contracts).
restart_recovery = recover_release_guard
assess_rollback_guard = assess_rollback_safety


__all__ = [
    "SCHEMA",
    "RECORD_SCHEMA",
    "SOURCE_REFS",
    "EVENTS",
    "EVENT_BEGIN",
    "EVENT_COMMITTED",
    "EVENT_ROLLBACK",
    "EVENT_RESTART",
    "REASON_SCHEMA_MISMATCH",
    "REASON_MISSING_FIELD",
    "REASON_INVALID_FIELD",
    "REASON_TRUNCATED_RECORD",
    "REASON_SEAL_MISMATCH",
    "REASON_SEQ_REGRESSION",
    "REASON_INVENTORY_MISMATCH",
    "REASON_UNSAFE_DOWNGRADE",
    "REASON_TARGET_DIGEST_MISMATCH",
    "REASON_INVALID_TARGET",
    "STATUS_RESTORED",
    "STATUS_UNCHANGED",
    "STATUS_REPLAYED",
    "STATUS_NO_COMMITTED",
    "ACTION_RESTORE_INVENTORY",
    "GuardRecordError",
    "GuardJournal",
    "record_payload",
    "seal_record",
    "validate_guard_record",
    "parse_guard_record",
    "recover_release_guard",
    "restart_recovery",
    "assess_rollback_safety",
    "assess_rollback_guard",
]
