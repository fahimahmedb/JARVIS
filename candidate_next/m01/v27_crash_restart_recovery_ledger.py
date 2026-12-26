"""V27 crash-restart recovery ledger (M01) -- pure local, DEV candidate.

Durable, crash-safe transaction layer for release-inventory and host-health
state. Every update is journaled as a durable intent **before** any effect is
applied, the resulting state is published by an all-or-nothing checkpoint write
(temp file + ``os.replace``), and a restart either resumes the interrupted
transaction from the committed checkpoint or reports that it was already
committed -- so no effect is ever applied twice (PRODUCT:F02 "crash et reprise,
zéro doublon").

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, no network, no subprocess, no production path, no secret. The
  only filesystem touchpoints are three caller-designated store files
  (:data:`CHECKPOINT_NAME`, :data:`INTENT_NAME`, :data:`RECOVERY_NAME`) and
  their ``.tmp`` staging files, confined to a caller-designated root
  (:class:`LocalStore`) or held in memory (:class:`MemoryStore`). Nothing else
  is ever written.
* Deterministic: every durable file is canonical JSON bound by an explicit
  SHA-256 payload hash, with the same canonical/SHA-256 semantics as
  ``jarvis.core`` / the sibling M01 candidates.
* **Fail closed**: a corrupt checkpoint, intent or recovery log
  (:data:`FAIL_CLOSED_REASONS`) raises :class:`RecoveryError` and advances
  nothing -- no state move, no recovery record, no partial write
  (PRODUCT:F03 "preuve inventée refuse"): negative evidence is never waived.
* **Atomic publish**: :func:`_publish_checkpoint` stages the full payload,
  ``fsync``s it and ``os.replace``s it into place, so a crash *during* the
  checkpoint write can only leave a partial ``.tmp`` file: the previously
  committed bytes stay untouched and committed/uncommitted state can never be
  mixed. Recovery discards stray staging files and records the outcome in an
  append-only, hash-bound recovery log.
* **No duplicate effects**: transaction identity is the caller's ``txn_id``,
  recorded inside the committed checkpoint's ``applied_txns`` journal. A
  restart after a crash before intent publication re-runs nothing; after intent
  publication it resumes exactly once; after checkpoint publication it observes
  the journal and applies nothing a second time.
* **Honest health projection**: an optional telemetry snapshot is projected to
  ``{status, tier, snapshot_sha256}`` where an ``UNKNOWN`` snapshot must carry
  no tier and an ``OK`` snapshot must carry an explicit tier -- a fabricated
  heartbeat is rejected (:data:`REASON_INVALID_HEALTH`), matching
  ``v27_host_health_telemetry`` semantics without importing it.

Integration targets (read-only, matched interfaces): callers hold an inventory
built by ``release_inventory.build_inventory`` as committed state, feed a host
health snapshot from ``v27_host_health_telemetry.build_snapshot`` at commit
time, and may pass a ``validate`` callable that rejects a candidate state
before publication. Rejections are typed :class:`RecoveryError` with a stable
``reason``, mirroring ``InventoryError``/``TelemetryError``.

References: PRODUCT:F01 (durable mandate/context identity, restart of an
interrupted unit of work), PRODUCT:F02 (queue, dependencies, restart,
idempotence -- crash and resume with zero duplication), PRODUCT:F03 (review,
refusal and STOP: a refused state is never advanced), INT:INT03 (minimal,
sufficient, deterministic method). This is a DEV candidate only: not
product-qualified and NOT iPhone / native qualification.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA = "jarvis.recovery_ledger/1"
INTENT_SCHEMA = "jarvis.recovery_ledger.intent/1"
RECOVERY_SCHEMA = "jarvis.recovery_ledger.recovery/1"

CHECKPOINT_NAME = "checkpoint.json"
INTENT_NAME = "intent.json"
RECOVERY_NAME = "recovery.json"
TEMP_SUFFIX = ".tmp"
KEEP_RECOVERY_EVENTS = 50

# --- Fail-closed (corrupt durable file) reasons -----------------------------
REASON_CORRUPT_CHECKPOINT = "CORRUPT_CHECKPOINT"
REASON_CORRUPT_INTENT = "CORRUPT_INTENT"
REASON_CORRUPT_RECOVERY = "CORRUPT_RECOVERY"
# --- Transaction / operation refusal reasons --------------------------------
REASON_INVALID_TXN = "INVALID_TXN"
REASON_INVALID_OP = "INVALID_OP"
REASON_INVALID_STATE = "INVALID_STATE"
REASON_INVALID_HEALTH = "INVALID_HEALTH"
REASON_MISSING_TARGET = "MISSING_TARGET"
REASON_DUPLICATE_TXN = "DUPLICATE_TXN"
REASON_INTENT_PENDING = "INTENT_PENDING"
REASON_UNKNOWN_TXN = "UNKNOWN_TXN"
REASON_NOT_RECOVERED = "NOT_RECOVERED"

FAIL_CLOSED_REASONS = (
    REASON_CORRUPT_CHECKPOINT,
    REASON_CORRUPT_INTENT,
    REASON_CORRUPT_RECOVERY,
)

OP_SET = "set"
OP_REMOVE = "remove"
OP_BUMP = "bump"
OP_KINDS = (OP_SET, OP_REMOVE, OP_BUMP)

OUTCOME_FRESH = "FRESH"
OUTCOME_CLEAN = "CLEAN"
OUTCOME_RESUMED = "RESUMED_COMMITTED"
OUTCOME_ALREADY = "ALREADY_COMMITTED_NO_DUPLICATE"
OUTCOME_PARTIAL = "PARTIAL_WRITE_DISCARDED"
OUTCOMES = (
    OUTCOME_FRESH,
    OUTCOME_CLEAN,
    OUTCOME_RESUMED,
    OUTCOME_ALREADY,
    OUTCOME_PARTIAL,
)

# Same values as v27_host_health_telemetry (re-stated, not imported: the
# telemetry module stays a read-only integration reference).
STATUS_OK = "OK"
STATUS_UNKNOWN = "UNKNOWN"
HEARTBEAT_TIERS = ("NOMINAL", "ELEVATED", "CRITICAL")

SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:F03", "INT:INT03")

_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")
_SEAL_KEYS = ("payload_sha256", "log_sha256")


class RecoveryError(RuntimeError):
    """Typed refusal with a stable ``reason`` for a rejected recovery/action."""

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


def state_hash(state: Any) -> str:
    """Exact binding hash of a committed state."""
    return digest(canonical(state).encode("utf-8"))


def heartbeat_ok(projection: Any) -> bool:
    """True only for an explicit ``OK`` status with an explicit tier."""
    if not isinstance(projection, Mapping):
        return False
    return projection.get("status") == STATUS_OK and projection.get("tier") in HEARTBEAT_TIERS


# ---------------------------------------------------------------------------
# Sealing helpers (canonical payload + explicit hash binding).
# ---------------------------------------------------------------------------
def _seal(payload: dict, key: str) -> dict:
    """Attach ``key`` = SHA-256 over the canonical payload without that key."""
    sealed = dict(payload)
    sealed[key] = digest(canonical(payload).encode("utf-8"))
    return sealed


def _verify_seal(obj: Mapping, key: str, reason: str, label: str) -> None:
    stated = obj.get(key)
    if not isinstance(stated, str) or not _HEX64.match(stated):
        raise RecoveryError(reason, f"{label} has no valid {key}")
    payload = {k: v for k, v in obj.items() if k != key}
    try:
        actual = digest(canonical(payload).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RecoveryError(reason, f"{label} payload is not canonical JSON: {exc}") from exc
    if actual != stated.lower():
        raise RecoveryError(reason, f"{label} {key} mismatch: file was altered or truncated")


def _encode(value: dict) -> bytes:
    try:
        return canonical(value).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_STATE, f"value is not canonical JSON: {exc}") from exc


def _decode(data: bytes, *, schema: str, seal_key: str, reason: str, label: str) -> dict:
    """Parse and verify one durable file; any anomaly is fail-closed."""
    try:
        text = bytes(data).decode("utf-8")
        obj = json.loads(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise RecoveryError(reason, f"{label} is not valid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise RecoveryError(reason, f"{label} must be a JSON object, got {type(obj).__name__}")
    found = obj.get("schema")
    if found != schema:
        raise RecoveryError(reason, f"{label} schema {found!r} != {schema!r}")
    _verify_seal(obj, seal_key, reason, label)
    return obj


# ---------------------------------------------------------------------------
# Stores: the only filesystem touchpoints, confined to a caller-designated
# root (LocalStore) or held in memory (MemoryStore).
# ---------------------------------------------------------------------------
class LocalStore:
    """Filesystem store confined to the caller-designated ``root`` directory.

    Writes go through ``stage`` (full payload to ``<name>.tmp`` + ``fsync``)
    and ``commit`` (``os.replace`` + directory ``fsync``), so a crash at any
    moment leaves either the previous committed file or the new one -- never a
    mixture. Only plain file names inside ``root`` are addressable.
    """

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.root.is_dir():
            raise RecoveryError(REASON_INVALID_STATE, f"store root is not a directory: {self.root}")

    def _path(self, name: str) -> Path:
        if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in (".", ".."):
            raise RecoveryError(REASON_INVALID_STATE, f"illegal store name: {name!r}")
        return self.root / name

    def _temp(self, name: str) -> Path:
        return self._path(name + TEMP_SUFFIX)

    def read(self, name: str):
        try:
            return self._path(name).read_bytes()
        except FileNotFoundError:
            return None

    def stage(self, name: str, data: bytes) -> None:
        handle = None
        try:
            handle = open(self._temp(name), "wb")
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        finally:
            if handle is not None:
                handle.close()

    def commit(self, name: str) -> None:
        temp = self._temp(name)
        if not temp.is_file():
            raise FileNotFoundError(f"no staged file for {name!r}")
        os.replace(temp, self._path(name))
        self._fsync_dir()

    def discard(self, name: str) -> None:
        try:
            self._temp(name).unlink()
        except FileNotFoundError:
            pass

    def remove(self, name: str) -> None:
        try:
            self._path(name).unlink()
        except FileNotFoundError:
            pass

    def temps(self) -> tuple:
        return tuple(
            sorted(
                p.name[: -len(TEMP_SUFFIX)]
                for p in self.root.glob(f"*{TEMP_SUFFIX}")
                if p.is_file() and p.name[: -len(TEMP_SUFFIX)]
            )
        )

    def names(self) -> tuple:
        """Every plain file currently in the store root (test/confinement aid)."""
        return tuple(sorted(p.name for p in self.root.iterdir() if p.is_file()))

    def _fsync_dir(self) -> None:
        try:
            fd = os.open(self.root, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)


class MemoryStore:
    """In-memory store with the same ``.tmp`` staging semantics as LocalStore.

    A test can subclass it and raise inside :meth:`stage`/:meth:`commit` to
    simulate a crash at an exact point of the publish sequence.
    """

    def __init__(self, files=None):
        self.files = dict(files or {})
        self._temps = {}

    def read(self, name: str):
        if name in self.files:
            return self.files[name]
        if name.endswith(TEMP_SUFFIX):
            # a staged .tmp is a readable file on a real filesystem
            staged = self._temps.get(name[: -len(TEMP_SUFFIX)])
            if staged is not None:
                return staged
        return None

    def stage(self, name: str, data: bytes) -> None:
        self._temps[name] = bytes(data)

    def commit(self, name: str) -> None:
        if name not in self._temps:
            raise FileNotFoundError(f"no staged file for {name!r}")
        self.files[name] = self._temps.pop(name)

    def discard(self, name: str) -> None:
        self._temps.pop(name, None)

    def remove(self, name: str) -> None:
        self.files.pop(name, None)

    def temps(self) -> tuple:
        return tuple(sorted(self._temps))

    def names(self) -> tuple:
        return tuple(sorted(list(self.files) + [name + TEMP_SUFFIX for name in self._temps]))


_STORE_METHODS = ("read", "stage", "commit", "discard", "remove", "temps")


# ---------------------------------------------------------------------------
# Operation schema (declarative, data-only: replayable from a durable intent).
# ---------------------------------------------------------------------------
def _validate_path(path: Any, where: str) -> list:
    if isinstance(path, (str, bytes)) or not isinstance(path, Sequence):
        raise RecoveryError(REASON_INVALID_OP, f"{where} path must be a non-empty list of key strings")
    if len(path) == 0:
        raise RecoveryError(REASON_INVALID_OP, f"{where} path must not be empty")
    for element in path:
        if not isinstance(element, str) or element == "":
            raise RecoveryError(REASON_INVALID_OP, f"{where} path key must be a non-empty string, got {element!r}")
    return list(path)


def _validate_op(op: Any, where: str) -> dict:
    if not isinstance(op, Mapping):
        raise RecoveryError(REASON_INVALID_OP, f"{where} must be a mapping, got {type(op).__name__}")
    kind = op.get("op")
    if kind not in OP_KINDS:
        raise RecoveryError(REASON_INVALID_OP, f"{where} op must be one of {OP_KINDS}, got {kind!r}")
    path = _validate_path(op.get("path"), where)
    if kind == OP_SET:
        if "value" not in op:
            raise RecoveryError(REASON_INVALID_OP, f"{where} set requires a value")
        try:
            canonical(op["value"])
        except (TypeError, ValueError) as exc:
            raise RecoveryError(REASON_INVALID_OP, f"{where} value is not JSON-serializable: {exc}") from exc
        return {"op": OP_SET, "path": path, "value": copy.deepcopy(op["value"])}
    if kind == OP_REMOVE:
        return {"op": OP_REMOVE, "path": path}
    delta = op.get("delta")
    if isinstance(delta, bool) or not isinstance(delta, int):
        raise RecoveryError(REASON_INVALID_OP, f"{where} bump delta must be an int, got {delta!r}")
    return {"op": OP_BUMP, "path": path, "delta": delta}


def _validate_ops(ops: Any) -> list:
    if isinstance(ops, (str, bytes)) or not isinstance(ops, Sequence):
        raise RecoveryError(REASON_INVALID_OP, f"ops must be a non-empty sequence, got {type(ops).__name__}")
    if len(ops) == 0:
        raise RecoveryError(REASON_INVALID_OP, "ops must not be empty")
    return [_validate_op(op, f"ops[{index}]") for index, op in enumerate(ops)]


def _apply_op(state: dict, op: Mapping) -> dict:
    kind, path = op["op"], op["path"]
    container = state
    for index, key in enumerate(path[:-1]):
        if not isinstance(container, dict):
            raise RecoveryError(REASON_MISSING_TARGET, f"{'/'.join(path[: index + 1])} is not an object")
        if key not in container:
            raise RecoveryError(REASON_MISSING_TARGET, f"missing container {'/'.join(path[: index + 1])}")
        container = container[key]
    if not isinstance(container, dict):
        raise RecoveryError(REASON_MISSING_TARGET, f"parent of {'/'.join(path)} is not an object")
    leaf = path[-1]
    if kind == OP_SET:
        container[leaf] = copy.deepcopy(op["value"])
    elif kind == OP_REMOVE:
        if leaf not in container:
            raise RecoveryError(REASON_MISSING_TARGET, f"missing target {'/'.join(path)}")
        del container[leaf]
    else:
        current = container.get(leaf, 0)
        if isinstance(current, bool) or not isinstance(current, int):
            raise RecoveryError(REASON_INVALID_STATE, f"counter {'/'.join(path)} is not an integer")
        container[leaf] = current + op["delta"]
    return state


def apply_ops(state: Any, ops: Any) -> dict:
    """Validate ``ops`` and apply them to a deep copy of ``state``.

    Pure function: the input state is never mutated. ``set`` overwrites a leaf,
    ``remove`` refuses a missing target and ``bump`` adds an integer delta
    (initializing a missing counter at 0). Refusals are :class:`RecoveryError`.
    """
    if not isinstance(state, dict):
        raise RecoveryError(REASON_INVALID_STATE, f"state must be a dict, got {type(state).__name__}")
    candidate = copy.deepcopy(state)
    for op in _validate_ops(ops):
        _apply_op(candidate, op)
    return candidate


def _project_health(health: Any, reason: str = REASON_INVALID_HEALTH):
    """Reduce a telemetry snapshot to an honest ``{status, tier, sha}`` tuple."""
    if health is None:
        return None
    if not isinstance(health, Mapping):
        raise RecoveryError(reason, f"health must be a snapshot mapping, got {type(health).__name__}")
    status, tier = health.get("status"), health.get("tier")
    if status not in (STATUS_OK, STATUS_UNKNOWN):
        raise RecoveryError(reason, f"health status must be {STATUS_OK!r} or {STATUS_UNKNOWN!r}, got {status!r}")
    if status == STATUS_UNKNOWN and tier is not None:
        raise RecoveryError(reason, "an UNKNOWN snapshot must not carry a tier (no fake heartbeat)")
    if status == STATUS_OK and tier not in HEARTBEAT_TIERS:
        raise RecoveryError(reason, f"an OK snapshot must carry an explicit tier, got {tier!r}")
    sha = health.get("snapshot_sha256")
    if sha is not None and (not isinstance(sha, str) or not _HEX64.match(sha)):
        raise RecoveryError(reason, f"snapshot_sha256 must be a sha256 hex digest, got {sha!r}")
    return {"status": status, "tier": tier, "snapshot_sha256": sha}


def _validate_txn_id(txn_id: Any) -> str:
    if not isinstance(txn_id, str) or txn_id.strip() == "":
        raise RecoveryError(REASON_INVALID_TXN, f"txn_id must be a non-empty string, got {txn_id!r}")
    return txn_id


def _fresh_state(initial_state: Any) -> dict:
    if initial_state is None:
        return {}
    if not isinstance(initial_state, dict):
        raise RecoveryError(REASON_INVALID_STATE, f"initial_state must be a dict, got {type(initial_state).__name__}")
    try:
        canonical(initial_state)
    except (TypeError, ValueError) as exc:
        raise RecoveryError(REASON_INVALID_STATE, f"initial_state is not JSON-serializable: {exc}") from exc
    return copy.deepcopy(initial_state)


# ---------------------------------------------------------------------------
# The recovery ledger.
# ---------------------------------------------------------------------------
class RecoveryLedger:
    """Crash-restart ledger over a :class:`LocalStore`/:class:`MemoryStore`.

    Lifecycle::

        ledger = RecoveryLedger.open(store)          # durable recover() first
        txn = ledger.begin("txn-1", [ ... ops ... ]) # intent written durably
        ledger.commit(health=snapshot, validate=fn)  # atomic checkpoint publish

    Crash windows and what a restart does about them:

    * crash inside ``begin`` staging -- no intent is visible: nothing was ever
      applied, the caller re-issues the transaction;
    * crash after ``begin`` -- the intent is durable: recovery resumes the
      transaction exactly once from the committed checkpoint;
    * crash during the checkpoint ``stage`` -- only a ``.tmp`` is partial: the
      previously committed bytes are untouched, recovery discards the staging
      file and records :data:`OUTCOME_PARTIAL`;
    * crash between checkpoint publish and intent clear -- the journal already
      contains the ``txn_id``: recovery observes
      :data:`OUTCOME_ALREADY` and applies nothing twice.
    """

    def __init__(self, store, *, now=None):
        for method in _STORE_METHODS:
            if not callable(getattr(store, method, None)):
                raise RecoveryError(REASON_INVALID_STATE, f"store is missing {method}()")
        self._store = store
        self._now = now if now is not None else time.time
        self._recovered = False
        self._state = None
        self._seq = 0
        self._applied: list = []
        self._intent = None
        self._health = None
        self._last_recovery = None

    @classmethod
    def open(cls, store, *, initial_state=None, now=None) -> "RecoveryLedger":
        """Build a ledger and run :meth:`recover` before exposing it."""
        ledger = cls(store, now=now)
        ledger.recover(initial_state=initial_state)
        return ledger

    # -- introspection ------------------------------------------------------
    @property
    def state(self) -> dict:
        self._require_recovered()
        return copy.deepcopy(self._state)

    @property
    def seq(self) -> int:
        self._require_recovered()
        return self._seq

    @property
    def applied_txns(self) -> tuple:
        self._require_recovered()
        return tuple(self._applied)

    @property
    def health(self):
        self._require_recovered()
        return copy.deepcopy(self._health)

    @property
    def staged_intent(self):
        self._require_recovered()
        return copy.deepcopy(self._intent)

    @property
    def last_recovery(self):
        self._require_recovered()
        return copy.deepcopy(self._last_recovery)

    def _require_recovered(self) -> None:
        if not self._recovered:
            raise RecoveryError(REASON_NOT_RECOVERED, "call open()/recover() before using the ledger")

    def _clock(self) -> float:
        try:
            value = float(self._now())
        except (TypeError, ValueError) as exc:
            raise RecoveryError(REASON_INVALID_STATE, f"now() must return a number: {exc}") from exc
        if not math.isfinite(value):
            raise RecoveryError(REASON_INVALID_STATE, f"now() must be finite, got {value!r}")
        return value

    # -- durable files ------------------------------------------------------
    def _read_recovery_log(self) -> dict:
        data = self._store.read(RECOVERY_NAME)
        if data is None:
            return {"events": []}
        obj = _decode(
            data,
            schema=RECOVERY_SCHEMA,
            seal_key="log_sha256",
            reason=REASON_CORRUPT_RECOVERY,
            label=RECOVERY_NAME,
        )
        events = obj.get("events")
        if not isinstance(events, list) or any(not isinstance(event, dict) for event in events):
            raise RecoveryError(REASON_CORRUPT_RECOVERY, "recovery log events must be a list of objects")
        return obj

    def _write_recovery_log(self, events: list) -> None:
        payload = {"schema": RECOVERY_SCHEMA, "events": events[-KEEP_RECOVERY_EVENTS:]}
        data = _encode(_seal(payload, "log_sha256"))
        self._store.stage(RECOVERY_NAME, data)
        self._store.commit(RECOVERY_NAME)

    def _read_checkpoint(self):
        data = self._store.read(CHECKPOINT_NAME)
        if data is None:
            return None
        obj = _decode(
            data,
            schema=SCHEMA,
            seal_key="payload_sha256",
            reason=REASON_CORRUPT_CHECKPOINT,
            label=CHECKPOINT_NAME,
        )
        seq = obj.get("seq")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
            raise RecoveryError(REASON_CORRUPT_CHECKPOINT, f"checkpoint seq must be an int >= 0, got {seq!r}")
        state = obj.get("state")
        if not isinstance(state, dict):
            raise RecoveryError(REASON_CORRUPT_CHECKPOINT, f"checkpoint state must be an object, got {type(state).__name__}")
        applied = obj.get("applied_txns")
        if not isinstance(applied, list) or any(
            not isinstance(txn, str) or txn == "" for txn in applied
        ):
            raise RecoveryError(REASON_CORRUPT_CHECKPOINT, "checkpoint applied_txns must be a list of txn ids")
        if len(set(applied)) != len(applied):
            raise RecoveryError(REASON_CORRUPT_CHECKPOINT, "checkpoint applied_txns contains duplicates")
        try:
            health = _project_health(obj.get("health"), reason=REASON_CORRUPT_CHECKPOINT)
        except RecoveryError as exc:
            raise RecoveryError(REASON_CORRUPT_CHECKPOINT, f"checkpoint health: {exc.detail}") from exc
        return {"seq": seq, "state": state, "applied_txns": applied, "health": health}

    def _read_intent(self):
        data = self._store.read(INTENT_NAME)
        if data is None:
            return None
        obj = _decode(
            data,
            schema=INTENT_SCHEMA,
            seal_key="payload_sha256",
            reason=REASON_CORRUPT_INTENT,
            label=INTENT_NAME,
        )
        txn_id = obj.get("txn_id")
        if not isinstance(txn_id, str) or txn_id == "":
            raise RecoveryError(REASON_CORRUPT_INTENT, f"intent txn_id must be a non-empty string, got {txn_id!r}")
        state_seq = obj.get("state_seq")
        if isinstance(state_seq, bool) or not isinstance(state_seq, int) or state_seq < 0:
            raise RecoveryError(REASON_CORRUPT_INTENT, f"intent state_seq must be an int >= 0, got {state_seq!r}")
        try:
            ops = _validate_ops(obj.get("ops"))
        except RecoveryError as exc:
            raise RecoveryError(REASON_CORRUPT_INTENT, f"intent ops: {exc.detail}") from exc
        return {"txn_id": txn_id, "state_seq": state_seq, "ops": ops}

    def _build_checkpoint(self, state: dict, seq: int, applied: list, health) -> dict:
        return _seal(
            {
                "schema": SCHEMA,
                "seq": seq,
                "state": state,
                "applied_txns": list(applied),
                "health": health,
            },
            "payload_sha256",
        )

    def _publish_checkpoint(self, payload: dict) -> None:
        """All-or-nothing publish: full stage + fsync, then atomic replace."""
        data = _encode(payload)
        self._store.stage(CHECKPOINT_NAME, data)
        self._store.commit(CHECKPOINT_NAME)

    # -- recovery -----------------------------------------------------------
    def recover(self, *, initial_state=None) -> dict:
        """Load the durable state, resolve a pending intent, record the outcome.

        Fail-closed: a corrupt recovery log, checkpoint or intent raises
        :class:`RecoveryError` before anything is advanced or written, leaving
        the ledger un-recovered (every other call then raises
        ``NOT_RECOVERED``). ``initial_state`` is used only when no committed
        checkpoint exists yet.
        """
        at = self._clock()
        # Validate every durable file first: a corrupt file fails closed before
        # any staging file is discarded (evidence is not waived) and before
        # anything can be advanced.
        log = self._read_recovery_log()
        checkpoint = self._read_checkpoint()
        pending_intent = self._read_intent()
        temps = sorted(self._store.temps())
        for name in temps:
            self._store.discard(name)

        if checkpoint is None:
            state = _fresh_state(initial_state)
            seq, applied, health = 0, [], None
            outcome, txn = OUTCOME_FRESH, None
            # Publish the baseline durably: an interruption before the first
            # committed transaction must resume from the caller's initial state,
            # not from an empty one.
            self._publish_checkpoint(self._build_checkpoint(state, seq, applied, health))
        else:
            state = checkpoint["state"]
            seq, applied, health = checkpoint["seq"], checkpoint["applied_txns"], checkpoint["health"]
            outcome, txn = OUTCOME_CLEAN, None
        from_seq = seq

        intent = pending_intent
        if intent is not None:
            txn = intent["txn_id"]
            if txn in applied:
                # The checkpoint was published before the crash: the effects are
                # already committed exactly once. Drop the stale intent and
                # apply nothing again.
                self._store.remove(INTENT_NAME)
                outcome = OUTCOME_ALREADY
            else:
                if intent["state_seq"] != seq:
                    raise RecoveryError(
                        REASON_CORRUPT_INTENT,
                        f"intent {txn} was staged at seq {intent['state_seq']}, committed seq is {seq}",
                    )
                try:
                    state = apply_ops(state, intent["ops"])
                    canonical(state)
                except RecoveryError:
                    raise
                except Exception as exc:  # pragma: no cover - defensive guard
                    raise RecoveryError(REASON_INVALID_STATE, f"resume produced an invalid state: {exc}") from exc
                seq = seq + 1
                applied = list(applied) + [txn]
                self._publish_checkpoint(self._build_checkpoint(state, seq, applied, health))
                self._store.remove(INTENT_NAME)
                outcome = OUTCOME_RESUMED

        if outcome in (OUTCOME_CLEAN, OUTCOME_FRESH) and temps:
            outcome = OUTCOME_PARTIAL

        self._state = state
        self._seq = seq
        self._applied = list(applied)
        self._health = health
        self._intent = None
        self._recovered = True

        event = {
            "at": at,
            "outcome": outcome,
            "from_seq": from_seq,
            "to_seq": seq,
            "txn_id": txn,
            "state_sha256": state_hash(state),
            "discarded_temps": list(temps),
        }
        self._write_recovery_log(list(log.get("events", [])) + [event])
        self._last_recovery = event
        return dict(event)

    # -- transactions -------------------------------------------------------
    def begin(self, txn_id: str, ops) -> str:
        """Durably stage the intent for ``txn_id`` before any effect is applied."""
        self._require_recovered()
        txn = _validate_txn_id(txn_id)
        if self._intent is not None:
            if self._intent["txn_id"] == txn:
                raise RecoveryError(REASON_DUPLICATE_TXN, f"intent {txn} is already staged")
            raise RecoveryError(REASON_INTENT_PENDING, f"intent {self._intent['txn_id']} is still staged")
        if txn in self._applied:
            raise RecoveryError(REASON_DUPLICATE_TXN, f"txn {txn} is already committed; refusing a duplicate effect")
        intent = _seal(
            {
                "schema": INTENT_SCHEMA,
                "txn_id": txn,
                "state_seq": self._seq,
                "ops": _validate_ops(ops),
                "staged_at": self._clock(),
            },
            "payload_sha256",
        )
        data = _encode(intent)
        self._store.stage(INTENT_NAME, data)
        self._store.commit(INTENT_NAME)
        self._intent = {"txn_id": txn, "state_seq": intent["state_seq"], "ops": intent["ops"]}
        return txn

    def commit(self, *, health=None, validate=None) -> dict:
        """Publish the staged intent as an atomic checkpoint.

        The candidate state is computed in memory first; a rejected candidate
        (operation refusal, non-serializable state, ``validate`` raising or
        returning ``False``, invalid ``health``) aborts the intent and leaves
        the durable state untouched. Only after a valid candidate exists is the
        checkpoint staged, ``fsync``ed and atomically published, then the
        intent is cleared.
        """
        self._require_recovered()
        intent = self._intent
        if intent is None:
            raise RecoveryError(REASON_UNKNOWN_TXN, "no staged intent: call begin() first")

        try:
            health_projection = _project_health(health)
            candidate = apply_ops(self._state, intent["ops"])
            canonical(candidate)
            if validate is not None:
                verdict = validate(copy.deepcopy(candidate))
                if verdict is False:
                    raise RecoveryError(REASON_INVALID_STATE, "validate() rejected the candidate state")
        except Exception as exc:
            self._abort_intent()
            if isinstance(exc, RecoveryError):
                raise
            raise RecoveryError(
                REASON_INVALID_STATE, f"candidate state rejected: {type(exc).__name__}: {exc}"
            ) from exc

        seq = self._seq + 1
        applied = list(self._applied) + [intent["txn_id"]]
        health_out = health_projection if health is not None else self._health
        self._publish_checkpoint(self._build_checkpoint(candidate, seq, applied, health_out))
        # The effects are durable from here on: reflect them in memory first so
        # an interrupted intent clear cannot cause a second publication.
        self._state = candidate
        self._seq = seq
        self._applied = applied
        self._health = health_out
        self._intent = None
        self._store.remove(INTENT_NAME)
        return {
            "txn_id": intent["txn_id"],
            "seq": seq,
            "effects": len(intent["ops"]),
            "state_sha256": state_hash(candidate),
            "health": copy.deepcopy(health_out),
        }

    def update(self, txn_id: str, ops, *, health=None, validate=None) -> dict:
        """Convenience ``begin`` + ``commit`` for one uninterrupted transaction."""
        self.begin(txn_id, ops)
        return self.commit(health=health, validate=validate)

    def _abort_intent(self) -> None:
        try:
            self._store.remove(INTENT_NAME)
        except OSError:
            pass
        self._intent = None


__all__ = [
    "SCHEMA",
    "INTENT_SCHEMA",
    "RECOVERY_SCHEMA",
    "CHECKPOINT_NAME",
    "INTENT_NAME",
    "RECOVERY_NAME",
    "TEMP_SUFFIX",
    "KEEP_RECOVERY_EVENTS",
    "SOURCE_REFS",
    "OP_SET",
    "OP_REMOVE",
    "OP_BUMP",
    "OP_KINDS",
    "OUTCOME_FRESH",
    "OUTCOME_CLEAN",
    "OUTCOME_RESUMED",
    "OUTCOME_ALREADY",
    "OUTCOME_PARTIAL",
    "OUTCOMES",
    "STATUS_OK",
    "STATUS_UNKNOWN",
    "HEARTBEAT_TIERS",
    "FAIL_CLOSED_REASONS",
    "REASON_CORRUPT_CHECKPOINT",
    "REASON_CORRUPT_INTENT",
    "REASON_CORRUPT_RECOVERY",
    "REASON_INVALID_TXN",
    "REASON_INVALID_OP",
    "REASON_INVALID_STATE",
    "REASON_INVALID_HEALTH",
    "REASON_MISSING_TARGET",
    "REASON_DUPLICATE_TXN",
    "REASON_INTENT_PENDING",
    "REASON_UNKNOWN_TXN",
    "REASON_NOT_RECOVERED",
    "RecoveryError",
    "LocalStore",
    "MemoryStore",
    "RecoveryLedger",
    "canonical",
    "digest",
    "state_hash",
    "heartbeat_ok",
    "apply_ops",
]
