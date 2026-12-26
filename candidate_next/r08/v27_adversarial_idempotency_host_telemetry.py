"""Adversarial failure handling and idempotency for host health telemetry (R08).

The M01 collector (``candidate_next/m01/v27_host_health_telemetry.py`` -- a
read-only integration reference, never imported or modified here) turns raw
probes into one deterministic health snapshot.  This module answers the question
that comes *after* collection: **may an incoming telemetry sample update the
committed health state?**  Four adversarial cases define the contract:

1. **Duplicate idempotency** -- a sample resubmitted with the same
   ``sequence_id`` and the same payload is answered ``DEDUPLICATED`` and the
   committed state stays byte-identical: no drift in the committed snapshot,
   its binding hash, the last committed sequence id, or the durable log.
2. **Restart after interrupted flush** -- every commit is written ahead as a
   ``flush_begin`` record and only applied once its ``flush_commit`` record
   lands.  A crash between the two (or a torn final write) leaves pending
   intent that replay discards, so reopening the log preserves the last
   committed snapshot exactly.
3. **Out-of-order / schema-invalid rejection** -- a never-seen sequence id at or
   below the last committed one, a structurally invalid envelope, a dishonest
   snapshot (status/tier mismatch, broken ``snapshot_sha256`` binding) or a
   future-dated ``observed_at`` are answered ``REJECTED`` with a stable reason
   and change nothing: no log write, no state mutation.
4. **Conflicting duplicate quarantine** -- the same ``sequence_id`` with a
   *different* payload is answered ``QUARANTINED``.  One quarantine record is
   appended durably, the quarantine ledger grows, and the committed snapshot is
   provably untouched (same binding hash, same sequence id).

How to use it: build a store over a :class:`TelemetryFlushLog` and call
:meth:`IdempotentTelemetryStore.submit`.  Constructing a *new* store over the
same log **is** a restart: all committed state, dedup memory and the quarantine
ledger are rebuilt deterministically from the durable records (replay is the
single source of truth).  ``submit`` returns an explicit outcome dict
(``verdict`` / ``reason`` / hashes) for every telemetry-level adversarial case;
:class:`IdempotencyError` is reserved for caller errors (bad clock) and
durability failures (``FLUSH_INTERRUPTED``), while a corrupt log is refused
outright at construction (``LOG_CORRUPT``).

Honest limits, stated plainly: ``snapshot_sha256`` is verified as a *binding*
(the collector's canonical SHA-256 over the snapshot minus that field, same
canonical/SHA-256 semantics as ``jarvis.core`` and byte-identical to the M01
fixture pin).  It detects accidental drift and un-refreshed edits, not a hostile
actor who recomputes it -- there is no secret or MAC in scope, and none is
invented here.  The adversarial defence is the sequence/dedup/quarantine layer
plus fail-closed replay, not a signature.

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, pure in-memory functions of caller-supplied data and an injected
  clock ``now``.  No I/O, no network, no subprocess, no production mutation, no
  secrets.  The log object is an injected append-only sink; the store never
  assumes a filesystem.
* Single writer assumed per log (records are appended whole; replay tolerates
  exactly one torn trailing record, the signature of an interrupted write).
* Deterministic: same inputs and ``now`` always produce the same outcomes,
  records, and hashes.

References: PRODUCT:F07, PRODUCT:F08.  This is a DEV candidate only: not
product-qualified, not a native/iPhone qualification, and it grants no execution
authority.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import Any

# Record-stream schema identifier (one canonical JSON record per line).
SCHEMA = "jarvis.host_health_idempotency/1"

SOURCE_REFS = ("PRODUCT:F07", "PRODUCT:F08")

# ---------------------------------------------------------------------------
# Snapshot honesty vocabulary -- mirrors candidate_next/m01 (read-only ref).
# ---------------------------------------------------------------------------
STATUS_OK = "OK"
STATUS_UNKNOWN = "UNKNOWN"
STATUSES = (STATUS_OK, STATUS_UNKNOWN)

TIER_NOMINAL = "NOMINAL"
TIER_ELEVATED = "ELEVATED"
TIER_CRITICAL = "CRITICAL"
TIERS = (TIER_NOMINAL, TIER_ELEVATED, TIER_CRITICAL)

# ---------------------------------------------------------------------------
# Verdicts returned by submit() for every telemetry-level decision.
# ---------------------------------------------------------------------------
VERDICT_COMMIT = "COMMIT"
VERDICT_DEDUPLICATED = "DEDUPLICATED"
VERDICT_QUARANTINED = "QUARANTINED"
VERDICT_REJECTED = "REJECTED"
VERDICTS = (VERDICT_COMMIT, VERDICT_DEDUPLICATED, VERDICT_QUARANTINED, VERDICT_REJECTED)

# ---------------------------------------------------------------------------
# Stable reasons (also used as IdempotencyError.reason).
# ---------------------------------------------------------------------------
REASON_SCHEMA_INVALID = "SCHEMA_INVALID"
REASON_FUTURE_TIMESTAMP = "FUTURE_TIMESTAMP"
REASON_OUT_OF_ORDER = "OUT_OF_ORDER"
REASON_SEQUENCE_CONFLICT = "SEQUENCE_CONFLICT"
REASON_FLUSH_INTERRUPTED = "FLUSH_INTERRUPTED"
REASON_LOG_CORRUPT = "LOG_CORRUPT"
REASON_INVALID_CLOCK = "INVALID_CLOCK"

# Reasons a REJECTED/QUARANTINED outcome may carry (telemetry-level refusals).
REJECTIONS = (
    REASON_SCHEMA_INVALID,
    REASON_FUTURE_TIMESTAMP,
    REASON_OUT_OF_ORDER,
    REASON_SEQUENCE_CONFLICT,
)

# ---------------------------------------------------------------------------
# Durable record kinds written to the flush log.
# ---------------------------------------------------------------------------
KIND_FLUSH_BEGIN = "flush_begin"     # write-ahead intent; NEVER applied by replay
KIND_FLUSH_COMMIT = "flush_commit"   # the only record that commits state
KIND_QUARANTINE = "quarantine"       # conflicting duplicate evidence; never commits
RECORD_KINDS = (KIND_FLUSH_BEGIN, KIND_FLUSH_COMMIT, KIND_QUARANTINE)

_RECORD_REQUIRED = {
    KIND_FLUSH_BEGIN: frozenset(
        ("kind", "schema", "sequence_id", "payload_sha256", "snapshot", "started_at")
    ),
    KIND_FLUSH_COMMIT: frozenset(
        ("kind", "schema", "sequence_id", "payload_sha256", "snapshot",
         "started_at", "committed_at")
    ),
    KIND_QUARANTINE: frozenset(
        ("kind", "schema", "sequence_id", "expected_sha256", "offender_sha256",
         "reason", "recorded_at")
    ),
}

QUARANTINE_FIELDS = ("sequence_id", "expected_sha256", "offender_sha256",
                     "reason", "recorded_at")

# ---------------------------------------------------------------------------
# Sample envelope schema (strict) and snapshot honesty core (collector-owned).
# ---------------------------------------------------------------------------
REQUIRED_SAMPLE_FIELDS = ("sequence_id", "snapshot")
ALLOWED_SAMPLE_FIELDS = frozenset(("sequence_id", "snapshot", "observed_at", "producer"))
REQUIRED_SNAPSHOT_FIELDS = ("schema", "status", "tier", "snapshot_sha256")

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class IdempotencyError(ValueError):
    """Refusal with a stable ``reason`` (see module docstring for who raises)."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Canonical JSON + SHA-256 -- same semantics as jarvis.core / the M01 collector.
# ---------------------------------------------------------------------------
def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN/Inf)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def snapshot_payload(snapshot: Mapping[str, Any]) -> dict:
    """Projection bound by ``snapshot_sha256`` (the hash field itself excluded)."""
    if not isinstance(snapshot, Mapping):
        raise IdempotencyError(REASON_SCHEMA_INVALID, "snapshot must be a mapping")
    return {k: v for k, v in snapshot.items() if k != "snapshot_sha256"}


def snapshot_binding(snapshot: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical projection -- matches the M01 ``snapshot_hash``.

    Byte-identical to ``v27_host_health_telemetry.snapshot_hash``: constructing
    it over the M01 fixture snapshot reproduces M01's own pinned digest, which
    is how this module proves interface compatibility without importing the
    read-only reference.
    """
    return digest(canonical(snapshot_payload(snapshot)).encode("utf-8"))


def _check_json(value: Any, path: str) -> None:
    """Fail closed on anything that is not a finite, str-keyed JSON value.

    Without this, ``json`` would silently coerce ``{1: "x"}`` to ``{"1": "x}"``
    (two different samples collapsing onto one payload hash) and ``NaN`` would
    either survive canonicalization or blow up with a bare ``ValueError``.
    """
    if value is None or isinstance(value, (str, bool)):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise IdempotencyError(REASON_SCHEMA_INVALID,
                                    f"{path}: non-finite number {value!r}")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise IdempotencyError(REASON_SCHEMA_INVALID,
                                        f"{path}: object key {key!r} is not a string")
            _check_json(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _check_json(item, f"{path}[{index}]")
        return
    raise IdempotencyError(REASON_SCHEMA_INVALID,
                           f"{path}: {type(value).__name__} is not a JSON value")


def _check_clock(now: Any) -> float:
    """Validate the injected evaluation clock (caller error, not telemetry)."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        raise IdempotencyError(REASON_INVALID_CLOCK, "now must be a finite number")
    return float(now)


# ---------------------------------------------------------------------------
# Snapshot honesty core -- the collector owns the inner schema; we enforce only
# its contract: explicit schema/status, no fabricated tier, no fake heartbeat,
# and a binding hash that matches the payload.
# ---------------------------------------------------------------------------
def _validate_snapshot(snapshot: Any, path: str) -> None:
    if not isinstance(snapshot, Mapping):
        raise IdempotencyError(REASON_SCHEMA_INVALID, f"{path} must be a mapping")
    missing = [field for field in REQUIRED_SNAPSHOT_FIELDS if field not in snapshot]
    if missing:
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"{path}: missing field {missing[0]!r}")
    schema = snapshot["schema"]
    if not isinstance(schema, str) or not schema:
        raise IdempotencyError(REASON_SCHEMA_INVALID, f"{path}.schema must be a string")
    status = snapshot["status"]
    if status not in STATUSES:
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"{path}.status {status!r} is outside {STATUSES}")
    tier = snapshot["tier"]
    if status == STATUS_OK and tier not in TIERS:
        # An OK heartbeat must carry an explicit tier -- never a bare "healthy".
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"{path}: OK status requires a tier in {TIERS}")
    if status == STATUS_UNKNOWN and tier is not None:
        # UNKNOWN must not carry a fabricated tier.
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"{path}: UNKNOWN status requires tier None")
    try:
        expected = snapshot_binding(snapshot)
    except (IdempotencyError, TypeError, ValueError) as exc:
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"{path}: snapshot is not canonical JSON ({exc})") from None
    actual = snapshot["snapshot_sha256"]
    if not isinstance(actual, str) or actual != expected:
        raise IdempotencyError(
            REASON_SCHEMA_INVALID,
            f"{path}.snapshot_sha256 binding mismatch: snapshot declares "
            f"{actual!r} but the payload binds to {expected}")


def validate_sample(sample: Any, *, now: Any = None) -> dict:
    """Validate one telemetry sample against the strict envelope schema.

    Returns ``{"sequence_id", "snapshot", "payload_sha256"}`` where the payload
    hash is the canonical SHA-256 of the whole sample (envelope + snapshot), or
    raises :class:`IdempotencyError` with ``REASON_SCHEMA_INVALID`` (structural
    or dishonest input) or ``REASON_FUTURE_TIMESTAMP`` (``observed_at`` later
    than the injected ``now``).  The envelope is strict -- unknown or missing
    fields are refused -- while unknown *snapshot* fields are allowed: the
    collector owns its inner schema, we only enforce the honesty core plus the
    binding.
    """
    if not isinstance(sample, Mapping):
        raise IdempotencyError(REASON_SCHEMA_INVALID, "sample must be a mapping")
    now_value = None if now is None else _check_clock(now)
    keys = set(sample)
    if any(not isinstance(key, str) for key in keys):
        raise IdempotencyError(REASON_SCHEMA_INVALID, "sample keys must be strings")
    unknown = sorted(keys - ALLOWED_SAMPLE_FIELDS)
    if unknown:
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"unknown sample field {unknown[0]!r}")
    missing = [field for field in REQUIRED_SAMPLE_FIELDS if field not in keys]
    if missing:
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"missing sample field {missing[0]!r}")

    sequence_id = sample["sequence_id"]
    if type(sequence_id) is not int or sequence_id < 0:
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               "sequence_id must be a non-negative integer")

    if "observed_at" in keys:
        observed_at = sample["observed_at"]
        if isinstance(observed_at, bool) or not isinstance(observed_at, (int, float)) \
                or not math.isfinite(observed_at):
            raise IdempotencyError(REASON_SCHEMA_INVALID,
                                   "observed_at must be a finite number")
        if now_value is not None and float(observed_at) > now_value:
            raise IdempotencyError(REASON_FUTURE_TIMESTAMP,
                                   f"observed_at {observed_at} is after now {now}")
    if "producer" in keys:
        producer = sample["producer"]
        if not isinstance(producer, str) or not producer:
            raise IdempotencyError(REASON_SCHEMA_INVALID,
                                   "producer must be a non-empty string tag")

    _check_json(sample, "sample")
    _validate_snapshot(sample["snapshot"], "sample.snapshot")
    try:
        payload_sha256 = digest(canonical(dict(sample)).encode("utf-8"))
    except (TypeError, ValueError) as exc:  # defence in depth; _check_json ran
        raise IdempotencyError(REASON_SCHEMA_INVALID,
                               f"sample is not canonical JSON ({exc})") from None
    return {"sequence_id": sequence_id,
            "snapshot": sample["snapshot"],
            "payload_sha256": payload_sha256}


# ---------------------------------------------------------------------------
# Durable log: an append-only stream of canonical JSON records, one per line.
# ---------------------------------------------------------------------------
class _DuplicateKeyError(ValueError):
    """Raised by the strict loader when one record repeats an object key."""


def _strict_pairs(pairs: list) -> dict:
    record = {}
    for key, value in pairs:
        if key in record:
            raise _DuplicateKeyError(f"duplicate object key {key!r}")
        record[key] = value
    return record


class TelemetryFlushLog:
    """Append-only durable sink: one canonical JSON record per entry.

    The store treats this as the single source of truth.  ``records`` may be
    seeded (restart, corruption fixtures) and ``from_text`` re-reads a byte
    stream whose final record may be torn by an interrupted write.
    """

    def __init__(self, records=None):
        if isinstance(records, str):
            raise TypeError("use TelemetryFlushLog.from_text(...) for newline-delimited text")
        self._records = list(records) if records is not None else []

    @classmethod
    def from_text(cls, text: str) -> "TelemetryFlushLog":
        """Re-read a newline-delimited log; a torn trailing record is kept as-is."""
        if not isinstance(text, str):
            raise IdempotencyError(REASON_LOG_CORRUPT, "log text must be a string")
        return cls([line for line in text.split("\n") if line != ""])

    @property
    def records(self) -> tuple:
        """Tuple of durable record strings (immutable view)."""
        return tuple(self._records)

    @property
    def text(self) -> str:
        """Newline-delimited form of the log (one record per line)."""
        return "".join(record + "\n" for record in self._records)

    def __len__(self) -> int:
        return len(self._records)

    def write(self, record) -> None:
        """Append one whole record (canonical JSON).  The durability boundary."""
        self._records.append(canonical(record))


def _loads(line: str) -> Any:
    """Parse one record; fail closed on duplicate object keys."""
    return json.loads(line, object_pairs_hook=_strict_pairs)


def _validate_record(record: Any, path: str) -> dict:
    """Validate one parsed record against the exact per-kind schema."""
    if type(record) is not dict:
        raise IdempotencyError(REASON_LOG_CORRUPT, f"{path} must be an object")
    _check_json(record, path)
    kind = record.get("kind")
    required = _RECORD_REQUIRED.get(kind)
    if required is None:
        raise IdempotencyError(REASON_LOG_CORRUPT,
                               f"{path}.kind {kind!r} is not a known record kind")
    keys = set(record)
    if keys != required:
        missing = sorted(required - keys)
        unknown = sorted(keys - required)
        detail = (f"missing field {missing[0]!r}" if missing
                  else f"unknown field {unknown[0]!r}")
        raise IdempotencyError(REASON_LOG_CORRUPT, f"{path}: {detail}")
    if record["schema"] != SCHEMA:
        raise IdempotencyError(REASON_LOG_CORRUPT,
                               f"{path}.schema {record['schema']!r} != {SCHEMA!r}")
    sequence_id = record["sequence_id"]
    if type(sequence_id) is not int or sequence_id < 0:
        raise IdempotencyError(REASON_LOG_CORRUPT,
                               f"{path}.sequence_id must be a non-negative integer")
    for field in ("payload_sha256", "expected_sha256", "offender_sha256"):
        if field in record:
            value = record[field]
            if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
                raise IdempotencyError(REASON_LOG_CORRUPT,
                                       f"{path}.{field} is not a SHA-256 hex digest")
    for field in ("started_at", "committed_at", "recorded_at"):
        if field in record:
            stamp = record[field]
            if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) \
                    or not math.isfinite(stamp):
                raise IdempotencyError(REASON_LOG_CORRUPT,
                                       f"{path}.{field} must be a finite number")
    if kind == KIND_QUARANTINE:
        reason = record["reason"]
        if not isinstance(reason, str) or not reason:
            raise IdempotencyError(REASON_LOG_CORRUPT,
                                   f"{path}.reason must be a non-empty string")
    else:
        # Only a flush record carries a snapshot; it must pass the honesty core
        # exactly as a fresh sample would (a tampered log cannot recommit).
        _validate_snapshot(record["snapshot"], f"{path}.snapshot")
    return record


def replay_log(records) -> dict:
    """Rebuild committed state from durable records (restart / recovery).

    Fail-closed rules, in order:

    * a record that is not valid JSON **and** is the final record is the
      signature of an interrupted write -- discarded (nothing after it can
      exist, so nothing was durably committed after it);
    * any other unparsable, duplicate-keyed, structurally unknown or dishonest
      record raises ``LOG_CORRUPT`` -- corruption is never silently skipped;
    * ``flush_begin`` records are validated but **never applied**: pending intent
      from an interrupted flush must not become committed state;
    * only ``flush_commit`` records commit, and their sequence ids must strictly
      increase; quarantine records must reference an already-committed sequence
      and a genuinely different payload.
    """
    committed = None
    last_sequence_id = None
    payloads: dict = {}
    quarantined: list = []
    material = list(records)
    for index, line in enumerate(material):
        is_tail = index == len(material) - 1
        if not isinstance(line, str):
            raise IdempotencyError(REASON_LOG_CORRUPT,
                                   f"record {index} is not a text record")
        try:
            record = _loads(line)
        except json.JSONDecodeError:
            if is_tail:
                break  # torn trailing write: the interrupted flush leaves no commit
            raise IdempotencyError(REASON_LOG_CORRUPT,
                                   f"record {index} is not valid JSON") from None
        except _DuplicateKeyError as exc:
            raise IdempotencyError(REASON_LOG_CORRUPT, f"record {index}: {exc}") from None
        try:
            normalized = _validate_record(record, f"record {index}")
        except IdempotencyError as exc:
            raise IdempotencyError(REASON_LOG_CORRUPT, f"record {index}: {exc}") from None

        kind = normalized["kind"]
        if kind == KIND_FLUSH_BEGIN:
            continue  # write-ahead intent only; applied iff its commit landed
        sequence_id = normalized["sequence_id"]
        if kind == KIND_FLUSH_COMMIT:
            if last_sequence_id is not None and sequence_id <= last_sequence_id:
                raise IdempotencyError(
                    REASON_LOG_CORRUPT,
                    f"record {index}: sequence {sequence_id} does not increase "
                    f"(last committed {last_sequence_id})")
            committed = normalized["snapshot"]
            last_sequence_id = sequence_id
            payloads[sequence_id] = normalized["payload_sha256"]
            continue
        # KIND_QUARANTINE -- evidence about a committed sequence, never a commit.
        if sequence_id not in payloads:
            raise IdempotencyError(
                REASON_LOG_CORRUPT,
                f"record {index}: quarantine references uncommitted sequence {sequence_id}")
        if normalized["offender_sha256"] == normalized["expected_sha256"]:
            raise IdempotencyError(
                REASON_LOG_CORRUPT,
                f"record {index}: quarantine offender equals the committed payload")
        quarantined.append({field: normalized[field] for field in QUARANTINE_FIELDS})
    return {
        "committed": committed,
        "last_sequence_id": last_sequence_id,
        "payloads": payloads,
        "quarantined": quarantined,
    }


# ---------------------------------------------------------------------------
# The store: submit() decides COMMIT / DEDUPLICATED / QUARANTINED / REJECTED.
# ---------------------------------------------------------------------------
class IdempotentTelemetryStore:
    """Idempotent, order-safe commit gate over a durable host-health log.

    Construction *is* the restart: state is replayed from the log, never
    carried over from a previous process.  ``submit`` never mutates committed
    state without first landing both flush records durably, so an interrupted
    flush leaves the previous snapshot exactly as it was.
    """

    def __init__(self, log=None):
        self._log = log if log is not None else TelemetryFlushLog()
        state = replay_log(self._log.records)
        self._committed = state["committed"]
        self._last_sequence_id = state["last_sequence_id"]
        self._payloads = state["payloads"]
        self._quarantined = state["quarantined"]

    # -- read side ---------------------------------------------------------
    @property
    def log(self) -> TelemetryFlushLog:
        """The durable log backing this store (shared, append-only)."""
        return self._log

    @property
    def committed(self):
        """Deep copy of the last committed snapshot, or ``None`` before any commit."""
        return copy.deepcopy(self._committed)

    @property
    def committed_sequence_id(self):
        """Sequence id of the last committed snapshot, or ``None``."""
        return self._last_sequence_id

    @property
    def committed_sha256(self):
        """Binding hash of the last committed snapshot (drift detector), or ``None``."""
        if self._committed is None:
            return None
        return snapshot_binding(self._committed)

    @property
    def quarantined(self) -> tuple:
        """Tuple of quarantine ledger entries (deep copies, oldest first)."""
        return tuple(copy.deepcopy(entry) for entry in self._quarantined)

    def payload_sha(self, sequence_id: int):
        """Committed payload hash for a sequence id, or ``None`` if uncommitted."""
        return self._payloads.get(sequence_id)

    # -- decision ----------------------------------------------------------
    def submit(self, sample: Any, *, now: Any) -> dict:
        """Decide whether ``sample`` may update the committed state.

        ``now`` is the injected evaluation clock (also stamped into flush
        records).  Returns an outcome dict::

            {"verdict", "reason", "sequence_id", "payload_sha256",
             "committed_sequence_id", "committed_sha256"}

        where ``committed_*`` describe the state *after* the decision -- so a
        caller (or test) can assert non-drift by comparing before/after.
        Rejections and quarantines return verdicts instead of raising;
        :class:`IdempotencyError` escapes only for a bad clock
        (``INVALID_CLOCK``) or a durability failure (``FLUSH_INTERRUPTED``).
        """
        now = _check_clock(now)
        try:
            validated = validate_sample(sample, now=now)
        except IdempotencyError as exc:
            # Schema-invalid or future-dated input: reject, change nothing.
            return self._outcome(VERDICT_REJECTED, exc.reason, None, None)

        sequence_id = validated["sequence_id"]
        payload_sha256 = validated["payload_sha256"]
        known = self._payloads.get(sequence_id)
        if known is not None:
            if payload_sha256 == known:
                # Duplicate: idempotent no-op, no log write, no drift.
                return self._outcome(VERDICT_DEDUPLICATED, None,
                                     sequence_id, payload_sha256)
            return self._quarantine(sequence_id, known, payload_sha256, now)
        if self._last_sequence_id is not None and sequence_id <= self._last_sequence_id:
            # Never-seen id at or below the committed frontier: out of order.
            return self._outcome(VERDICT_REJECTED, REASON_OUT_OF_ORDER,
                                 sequence_id, payload_sha256)

        snapshot = validated["snapshot"]
        begin = {
            "kind": KIND_FLUSH_BEGIN,
            "schema": SCHEMA,
            "sequence_id": sequence_id,
            "payload_sha256": payload_sha256,
            "snapshot": snapshot,
            "started_at": now,
        }
        commit = dict(begin, kind=KIND_FLUSH_COMMIT, committed_at=now)
        try:
            self._log.write(begin)
            self._log.write(commit)
        except IdempotencyError:
            raise
        except Exception as exc:
            # Durability failed: committed state is untouched, replay will
            # discard the dangling begin on the next restart.
            raise IdempotencyError(
                REASON_FLUSH_INTERRUPTED,
                f"flush of sequence {sequence_id} was interrupted: {exc}") from exc
        # Only now -- with both records durable -- does memory move forward.
        self._committed = copy.deepcopy(snapshot)
        self._last_sequence_id = sequence_id
        self._payloads[sequence_id] = payload_sha256
        return self._outcome(VERDICT_COMMIT, None, sequence_id, payload_sha256)

    # -- helpers -----------------------------------------------------------
    def _quarantine(self, sequence_id: int, expected: str, offender: str,
                    now: float) -> dict:
        record = {
            "kind": KIND_QUARANTINE,
            "schema": SCHEMA,
            "sequence_id": sequence_id,
            "expected_sha256": expected,
            "offender_sha256": offender,
            "reason": REASON_SEQUENCE_CONFLICT,
            "recorded_at": now,
        }
        try:
            self._log.write(record)
        except IdempotencyError:
            raise
        except Exception as exc:
            raise IdempotencyError(
                REASON_FLUSH_INTERRUPTED,
                f"quarantine record for sequence {sequence_id} was interrupted: {exc}"
            ) from exc
        self._quarantined.append({field: record[field] for field in QUARANTINE_FIELDS})
        # committed snapshot, its hash and the sequence frontier all unchanged.
        return self._outcome(VERDICT_QUARANTINED, REASON_SEQUENCE_CONFLICT,
                             sequence_id, offender)

    def _outcome(self, verdict: str, reason, sequence_id, payload_sha256) -> dict:
        return {
            "verdict": verdict,
            "reason": reason,
            "sequence_id": sequence_id,
            "payload_sha256": payload_sha256,
            "committed_sequence_id": self._last_sequence_id,
            "committed_sha256": self.committed_sha256,
        }
