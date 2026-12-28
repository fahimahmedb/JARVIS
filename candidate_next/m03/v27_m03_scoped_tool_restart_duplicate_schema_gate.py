"""Schema-bound scoped-tool completion with crash-safe M04 residual replay.

DEV candidate only: an in-memory, stdlib-first fixture, not a product or Oracle
qualification claim.  It connects the M03 completion boundary to the real
``candidate_next/m04/civil_allocation_residual.py::allocate_phases`` function.
The restart and rollback-receipt shape mirrors the inspected M03 conversation
turn boundary; no reference module is modified.

Protocol
--------
1. Validate the exact completion envelope and its supported ``schema_version``
   before touching the journal or M04.  Bind the completion id to canonical
   SHA-256 digests of both the complete envelope and its payload.
2. Append a durable journal intent, including the pre-effect M04 snapshot.
   Only then invoke M04.  Its allocation list is replaced in one commit step.
3. Commit one hash-bound rollback-boundary receipt.  An identical completion
   after restart returns that receipt without another allocation.  Reusing the
   id with another payload returns a deterministic conflict and preserves the
   first committed residual and receipt.
4. A simulated crash immediately after the journal append leaves the M04
   snapshot untouched.  ``recover`` (or a valid retry) resumes the intent once;
   further recovery and replay are bookkeeping-only.

``UngatedCompletionPath`` is deliberately regression-only: it models the naive
current replay path, applies the residual on every duplicate and overwrites the
prior receipt.  ``assert_duplicate_completion_contract`` must reject its trace
and accept the gated trace.

References: PRODUCT:F02, PRODUCT:F04.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re
import sys
from decimal import Decimal, localcontext
from typing import Any, Mapping

_HERE = pathlib.Path(__file__).resolve().parent
for _path in (str(_HERE), str(_HERE.parent / "m04")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# Real read-only integration targets inspected at the mandated base revision.
import v27_m03_conversation_turn_crash_idempotent_rollback as turn_boundary  # noqa: E402
from civil_allocation_residual import PhaseInput, allocate_phases  # noqa: E402

__all__ = [
    "COMPLETION_SCHEMA",
    "SUPPORTED_SCHEMA_VERSION",
    "COMPLETION_FIELDS",
    "PAYLOAD_FIELDS",
    "RESULT_SCHEMA",
    "JOURNAL_SCHEMA",
    "ROLLBACK_RECEIPT_SCHEMA",
    "RESIDUAL_STATE_SCHEMA",
    "SOURCE_REFS",
    "CRASH_POINTS",
    "DECIMAL_PRECISION",
    "CompletionRefusal",
    "UnsupportedSchemaVersion",
    "StoreIntegrityError",
    "SimulatedCrash",
    "CompletionStore",
    "M04ResidualTarget",
    "ScopedToolCompletionGate",
    "UngatedCompletionPath",
    "canonical_json",
    "sha256_hex",
    "value_sha256",
    "payload_sha256",
    "build_completion",
    "validate_completion",
    "completion_trace",
    "duplicate_completion_violations",
    "assert_duplicate_completion_contract",
    "turn_boundary",
    "allocate_phases",
]

COMPLETION_SCHEMA = "v27.m03.scoped-tool-residual-completion"
SUPPORTED_SCHEMA_VERSION = "v1"
COMPLETION_FIELDS = (
    "schema",
    "schema_version",
    "scope",
    "tool",
    "completion_id",
    "payload",
)
PAYLOAD_FIELDS = ("total_minor_units", "currency", "source_date", "phases")
PHASE_FIELDS = ("phase_id", "weight")
RESULT_SCHEMA = "v27.m03.scoped-tool-residual-result.v1"
JOURNAL_SCHEMA = "v27.m03.scoped-tool-residual-journal.v1"
ROLLBACK_RECEIPT_SCHEMA = "v27.m03.scoped-tool-residual-rollback-receipt.v1"
RESIDUAL_STATE_SCHEMA = "v27.m04.civil-allocation-residual-state.v1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F04")
SCOPE = "M03->M04"
TOOL = "civil_allocation_residual"
CRASH_POINTS = ("after_journal",)
DECIMAL_PRECISION = 50

_KEY_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
_MAX_COMPLETION_BYTES = 64 * 1024
_MAX_PHASES = 32

# Reuse the reference boundary's crash semantics: BaseException prevents normal
# Exception handlers from accidentally converting process death into success.
SimulatedCrash = turn_boundary.SimulatedCrash


class CompletionRefusal(ValueError):
    """Total, side-effect-free caller refusal with a stable reason code."""

    code = "COMPLETION_INVALID"

    def __init__(self, detail: str, *, code: str | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if code is not None:
            self.code = code


class UnsupportedSchemaVersion(CompletionRefusal):
    code = "UNSUPPORTED_SCHEMA_VERSION"


class StoreIntegrityError(CompletionRefusal):
    code = "DURABLE_RECORD_INTEGRITY"


def canonical_json(value: Any) -> str:
    """Strict deterministic JSON; NaN and infinity are never admitted."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def value_sha256(value: Any) -> str:
    return sha256_hex(canonical_json(value))


def payload_sha256(payload: Any) -> str:
    """Canonical digest used by conflicts, journals and rollback receipts."""
    return value_sha256(payload)


def _json_clone(value: Any, field: str) -> Any:
    try:
        encoded = canonical_json(value)
        decoded = json.loads(encoded)
        if canonical_json(decoded) != encoded or decoded != value:
            raise CompletionRefusal(f"{field} is not exact round-trippable JSON")
    except CompletionRefusal:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise CompletionRefusal(f"{field} is not canonical JSON") from exc
    if len(encoded.encode("utf-8")) > _MAX_COMPLETION_BYTES:
        raise CompletionRefusal(f"{field} exceeds {_MAX_COMPLETION_BYTES} UTF-8 bytes")
    return decoded


def _positive_decimal(value: Any, field: str) -> Decimal:
    if type(value) is not str or not value or value.strip() != value or len(value) > 64:
        raise CompletionRefusal(f"{field} must be a trimmed decimal string")
    try:
        number = Decimal(value)
    except Exception as exc:
        raise CompletionRefusal(f"{field} is not a decimal") from exc
    if not number.is_finite() or number <= 0:
        raise CompletionRefusal(f"{field} must be finite and greater than zero")
    # Bound pathological exponents while retaining ordinary scientific notation.
    if abs(number.adjusted()) > 100:
        raise CompletionRefusal(f"{field} decimal exponent is outside the fixture bound")
    return number


def build_completion(
    completion_id: str,
    *,
    total_minor_units: int = 100,
    currency: str = "EUR",
    source_date: str = "2026-12-28",
    phases: list[dict] | None = None,
    schema_version: str = SUPPORTED_SCHEMA_VERSION,
) -> dict:
    """Build a synthetic envelope; validation remains mandatory on submission."""
    if phases is None:
        phases = [
            {"phase_id": "alpha", "weight": "1"},
            {"phase_id": "beta", "weight": "2"},
            {"phase_id": "gamma", "weight": "1"},
        ]
    return {
        "schema": COMPLETION_SCHEMA,
        "schema_version": schema_version,
        "scope": SCOPE,
        "tool": TOOL,
        "completion_id": completion_id,
        "payload": {
            "total_minor_units": total_minor_units,
            "currency": currency,
            "source_date": source_date,
            "phases": copy.deepcopy(phases),
        },
    }


def validate_completion(completion: Any) -> dict:
    """Validate and detach one exact completion envelope, without any mutation.

    Unsupported versions are identified before payload validation.  This fixed
    order makes the schema-boundary verdict deterministic even for a payload
    that is also malformed.
    """
    if type(completion) is not dict:
        raise CompletionRefusal("completion must be a JSON object")
    missing = [field for field in COMPLETION_FIELDS if field not in completion]
    extra = sorted(set(completion) - set(COMPLETION_FIELDS), key=str)
    if missing or extra:
        raise CompletionRefusal(
            f"completion fields differ from {list(COMPLETION_FIELDS)!r}; "
            f"missing={missing!r}, extra={extra!r}"
        )
    if completion["schema"] != COMPLETION_SCHEMA:
        raise CompletionRefusal(f"schema must be {COMPLETION_SCHEMA!r}")
    if completion["schema_version"] != SUPPORTED_SCHEMA_VERSION:
        raise UnsupportedSchemaVersion(
            f"schema_version must be {SUPPORTED_SCHEMA_VERSION!r}"
        )
    if completion["scope"] != SCOPE:
        raise CompletionRefusal(f"scope must be {SCOPE!r}")
    if completion["tool"] != TOOL:
        raise CompletionRefusal(f"tool must be {TOOL!r}")
    key = completion["completion_id"]
    if type(key) is not str or _KEY_RE.fullmatch(key) is None:
        raise CompletionRefusal("completion_id must be 32 lowercase hex characters")

    payload = completion["payload"]
    if type(payload) is not dict:
        raise CompletionRefusal("payload must be a JSON object")
    missing = [field for field in PAYLOAD_FIELDS if field not in payload]
    extra = sorted(set(payload) - set(PAYLOAD_FIELDS), key=str)
    if missing or extra:
        raise CompletionRefusal(
            f"payload fields differ from {list(PAYLOAD_FIELDS)!r}; "
            f"missing={missing!r}, extra={extra!r}"
        )
    total = payload["total_minor_units"]
    if type(total) is not int or total < 0 or total > 10**18:
        raise CompletionRefusal("total_minor_units must be an int in [0, 10**18]")
    for field, limit in (("currency", 16), ("source_date", 32)):
        value = payload[field]
        if type(value) is not str or not value or len(value) > limit:
            raise CompletionRefusal(f"{field} must be a non-empty string of at most {limit} chars")
    phases = payload["phases"]
    if type(phases) is not list or not 1 <= len(phases) <= _MAX_PHASES:
        raise CompletionRefusal(f"phases must contain 1..{_MAX_PHASES} entries")
    phase_ids: set[str] = set()
    for index, phase in enumerate(phases):
        if type(phase) is not dict:
            raise CompletionRefusal(f"phase #{index} must be a JSON object")
        if set(phase) != set(PHASE_FIELDS):
            raise CompletionRefusal(
                f"phase #{index} fields must be exactly {list(PHASE_FIELDS)!r}"
            )
        phase_id = phase["phase_id"]
        if type(phase_id) is not str or not phase_id or len(phase_id) > 64:
            raise CompletionRefusal(f"phase #{index} id must be a non-empty string")
        if phase_id in phase_ids:
            raise CompletionRefusal(f"duplicate phase_id: {phase_id!r}")
        phase_ids.add(phase_id)
        _positive_decimal(phase["weight"], f"phase #{index} weight")

    normalized = _json_clone(completion, "completion")
    # Compute digests during validation so callers cannot substitute a supplied
    # digest or bind a key to a non-canonical serialization.
    normalized["payload_sha256"] = payload_sha256(normalized["payload"])
    wire = {field: normalized[field] for field in COMPLETION_FIELDS}
    normalized["completion_sha256"] = value_sha256(wire)
    return normalized


def _wire_completion(normalized: Mapping[str, Any]) -> dict:
    return {field: copy.deepcopy(normalized[field]) for field in COMPLETION_FIELDS}


def _safe_key(completion: Any) -> str | None:
    if isinstance(completion, Mapping):
        key = completion.get("completion_id")
        return key if type(key) is str else None
    return None


def _safe_payload_digest(completion: Any) -> str | None:
    if isinstance(completion, Mapping) and "payload" in completion:
        try:
            return payload_sha256(completion["payload"])
        except (TypeError, ValueError, OverflowError):
            return None
    return None


def _result(
    status: str,
    key: str | None,
    *,
    code: str | None = None,
    payload_digest: str | None = None,
    receipt: dict | None = None,
    detail: str = "",
) -> dict:
    result = {
        "schema": RESULT_SCHEMA,
        "status": status,
        "code": code,
        "completion_id": key,
        "payload_sha256": payload_digest,
        "receipt": copy.deepcopy(receipt),
    }
    if detail:
        result["detail"] = detail[:300]
    return result


class CompletionStore:
    """Restart-transparent journal and rollback-receipt fixture."""

    def __init__(self) -> None:
        self.journal: dict[str, dict] = {}
        self.receipts: dict[str, dict] = {}
        self.events: list[dict] = []
        self.replay_count = 0

    @property
    def rollback_receipts(self) -> dict[str, dict]:
        return {
            key: receipt
            for key, receipt in self.receipts.items()
            if receipt.get("kind") == "M04_RESIDUAL_ROLLBACK_BOUNDARY"
        }

    def snapshot(self) -> dict:
        return {
            "journal": copy.deepcopy(self.journal),
            "receipts": copy.deepcopy(self.receipts),
            "events": copy.deepcopy(self.events),
            "replay_count": self.replay_count,
        }

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "CompletionStore":
        if type(snapshot) is not dict:
            raise StoreIntegrityError("store snapshot must be an object")
        store = cls()
        for field in ("journal", "receipts"):
            value = snapshot.get(field, {})
            if type(value) is not dict:
                raise StoreIntegrityError(f"store {field} must be an object")
            setattr(store, field, copy.deepcopy(value))
        events = snapshot.get("events", [])
        replay_count = snapshot.get("replay_count", 0)
        if type(events) is not list or type(replay_count) is not int or replay_count < 0:
            raise StoreIntegrityError("malformed store event journal")
        store.events = copy.deepcopy(events)
        store.replay_count = replay_count
        return store


class M04ResidualTarget:
    """In-memory M04 allocation surface with an atomic application-list commit.

    This low-level target intentionally does not deduplicate calls: exactly-once
    behavior belongs to ``ScopedToolCompletionGate``.  Consequently the same
    target can also demonstrate the duplicate effect of the ungated baseline.
    """

    def __init__(self, applications: list[dict] | None = None) -> None:
        self.applications = copy.deepcopy(applications or [])
        self.apply_count = 0

    @property
    def mutation_count(self) -> int:
        return len(self.applications)

    def snapshot(self) -> dict:
        return {
            "schema": RESIDUAL_STATE_SCHEMA,
            "applications": copy.deepcopy(self.applications),
        }

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "M04ResidualTarget":
        if (
            type(snapshot) is not dict
            or snapshot.get("schema") != RESIDUAL_STATE_SCHEMA
            or type(snapshot.get("applications")) is not list
        ):
            raise StoreIntegrityError("malformed M04 residual snapshot")
        _json_clone(snapshot, "M04 residual snapshot")
        return cls(snapshot["applications"])

    def record_for(self, key: str, completion_digest: str) -> dict | None:
        matches = [
            record
            for record in self.applications
            if isinstance(record, dict) and record.get("completion_id") == key
        ]
        if not matches:
            return None
        if len(matches) != 1 or matches[0].get("completion_sha256") != completion_digest:
            raise StoreIntegrityError("M04 residual history is ambiguous for this completion")
        return matches[0]

    def apply(self, normalized: Mapping[str, Any]) -> dict:
        """Call the real allocator, then commit the complete record atomically."""
        self.apply_count += 1
        payload = normalized["payload"]
        phases = [
            PhaseInput(
                phase_id=phase["phase_id"],
                weight=Decimal(phase["weight"]),
                currency=payload["currency"],
                source_date=payload["source_date"],
            )
            for phase in payload["phases"]
        ]
        # The real allocator uses Decimal's active context.  Pinning precision
        # makes process-restart replay independent of caller context changes.
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            allocations, distributed_residual = allocate_phases(
                payload["total_minor_units"], phases
            )
        rows = [
            {
                "phase_id": row.phase_id,
                "unrounded_share": str(row.unrounded_share),
                "allocated_units": row.allocated_units,
                "residual": row.residual,
            }
            for row in allocations
        ]
        if sum(row["allocated_units"] for row in rows) != payload["total_minor_units"]:
            raise StoreIntegrityError("allocator output does not conserve minor units")
        result = {
            "total_minor_units": payload["total_minor_units"],
            "currency": payload["currency"],
            "source_date": payload["source_date"],
            "allocations": rows,
            "distributed_residual_units": distributed_residual,
        }
        result["result_sha256"] = value_sha256(result)
        record = {
            "application_id": "residual-"
            + sha256_hex(normalized["completion_sha256"] + ":" + str(len(self.applications)))[:20],
            "completion_id": normalized["completion_id"],
            "completion_sha256": normalized["completion_sha256"],
            "payload_sha256": normalized["payload_sha256"],
            "result": result,
        }
        # No externally visible partial list: one assignment publishes all rows.
        updated = copy.deepcopy(self.applications)
        updated.append(record)
        self.applications = updated
        return copy.deepcopy(result)


def _receipt_digest(receipt: Mapping[str, Any]) -> str:
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return value_sha256(body)


def _make_rollback_receipt(
    record: Mapping[str, Any], application: Mapping[str, Any], after: Mapping[str, Any]
) -> dict:
    before = record["before_target"]
    receipt = {
        "schema": ROLLBACK_RECEIPT_SCHEMA,
        "kind": "M04_RESIDUAL_ROLLBACK_BOUNDARY",
        "status": "COMMITTED",
        "completion_id": record["completion_id"],
        "completion_sha256": record["completion_sha256"],
        "payload_sha256": record["payload_sha256"],
        "application_id": application["application_id"],
        "result": copy.deepcopy(application["result"]),
        "before_residual_sha256": value_sha256(before),
        "after_residual_sha256": value_sha256(after),
        "rollback_snapshot": copy.deepcopy(before),
        "source_refs": list(SOURCE_REFS),
    }
    receipt["receipt_sha256"] = _receipt_digest(receipt)
    return receipt


class ScopedToolCompletionGate:
    """Single-writer M03 completion boundary with idempotent M04 recovery."""

    def __init__(
        self,
        store: CompletionStore | None = None,
        target: M04ResidualTarget | None = None,
        *,
        crash_at: str | None = None,
    ) -> None:
        if crash_at is not None and crash_at not in CRASH_POINTS:
            raise ValueError(f"crash_at must be one of {CRASH_POINTS!r} or None")
        self.store = store if store is not None else CompletionStore()
        self.target = target if target is not None else M04ResidualTarget()
        self.crash_at = crash_at

    def snapshot(self) -> dict:
        return {"store": self.store.snapshot(), "target": self.target.snapshot()}

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "ScopedToolCompletionGate":
        if type(snapshot) is not dict:
            raise StoreIntegrityError("gate snapshot must be an object")
        return cls(
            CompletionStore.from_snapshot(snapshot.get("store", {})),
            M04ResidualTarget.from_snapshot(snapshot.get("target", {})),
        )

    def restart(self) -> "ScopedToolCompletionGate":
        """Convenience restart from committed snapshots; crash injection is volatile."""
        return self.from_snapshot(self.snapshot())

    def _fire_crash(self, point: str) -> None:
        if self.crash_at == point:
            self.crash_at = None
            raise SimulatedCrash(f"simulated process crash at {point}")

    @staticmethod
    def _validated_journal_record(key: str, record: Any) -> dict:
        if type(record) is not dict:
            raise StoreIntegrityError("journal record must be an object")
        required = {
            "schema",
            "completion_id",
            "completion",
            "completion_sha256",
            "payload_sha256",
            "before_target",
            "status",
        }
        if set(record) != required or record.get("schema") != JOURNAL_SCHEMA:
            raise StoreIntegrityError("journal record has an invalid shape")
        if record.get("completion_id") != key or record.get("status") not in (
            "JOURNALED",
            "COMMITTED",
        ):
            raise StoreIntegrityError("journal identity or status is invalid")
        try:
            normalized = validate_completion(record["completion"])
        except CompletionRefusal as exc:
            raise StoreIntegrityError("journaled completion is invalid") from exc
        if (
            record.get("completion_sha256") != normalized["completion_sha256"]
            or record.get("payload_sha256") != normalized["payload_sha256"]
            or _HEX64_RE.fullmatch(str(record.get("completion_sha256", ""))) is None
            or _HEX64_RE.fullmatch(str(record.get("payload_sha256", ""))) is None
        ):
            raise StoreIntegrityError("journal digest does not match its completion")
        M04ResidualTarget.from_snapshot(record["before_target"])
        return normalized

    def _validated_receipt(self, record: Mapping[str, Any], normalized: Mapping[str, Any]) -> dict | None:
        key = normalized["completion_id"]
        receipt = self.store.receipts.get(key)
        if receipt is None:
            if record["status"] == "COMMITTED":
                raise StoreIntegrityError("committed journal intent has no receipt")
            return None
        if type(receipt) is not dict:
            raise StoreIntegrityError("rollback receipt must be an object")
        try:
            digest = _receipt_digest(receipt)
        except (TypeError, ValueError, OverflowError) as exc:
            raise StoreIntegrityError("rollback receipt is not canonical JSON") from exc
        application = self.target.record_for(key, normalized["completion_sha256"])
        expected_identity = (
            ROLLBACK_RECEIPT_SCHEMA,
            "M04_RESIDUAL_ROLLBACK_BOUNDARY",
            "COMMITTED",
            key,
            normalized["completion_sha256"],
            normalized["payload_sha256"],
        )
        identity = (
            receipt.get("schema"),
            receipt.get("kind"),
            receipt.get("status"),
            receipt.get("completion_id"),
            receipt.get("completion_sha256"),
            receipt.get("payload_sha256"),
        )
        if (
            identity != expected_identity
            or receipt.get("receipt_sha256") != digest
            or _HEX64_RE.fullmatch(str(receipt.get("receipt_sha256", ""))) is None
            or application is None
            or receipt.get("application_id") != application["application_id"]
            or receipt.get("result") != application["result"]
            or receipt.get("rollback_snapshot") != record["before_target"]
            or receipt.get("before_residual_sha256") != value_sha256(record["before_target"])
        ):
            raise StoreIntegrityError("rollback receipt diverges from durable residual evidence")
        return receipt

    def _commit_recovery(self, key: str, record: dict, normalized: dict) -> dict:
        application = self.target.record_for(key, normalized["completion_sha256"])
        if application is None:
            self.target.apply(normalized)
            application = self.target.record_for(key, normalized["completion_sha256"])
        if application is None:  # defensive: apply must publish one record
            raise StoreIntegrityError("M04 returned without a durable residual application")
        receipt = _make_rollback_receipt(record, application, self.target.snapshot())
        if key in self.store.receipts:
            raise StoreIntegrityError("receipt commit would overwrite an existing receipt")
        self.store.receipts[key] = copy.deepcopy(receipt)
        record["status"] = "COMMITTED"
        self.store.events.append(
            {
                "event": "rollback_receipt",
                "completion_id": key,
                "receipt_sha256": receipt["receipt_sha256"],
            }
        )
        return receipt

    def recover(self) -> list[dict]:
        """Resume every pending valid intent; committed receipts are not replayed."""
        recovered: list[dict] = []
        for key in sorted(self.store.journal):
            record = self.store.journal[key]
            normalized = self._validated_journal_record(key, record)
            receipt = self._validated_receipt(record, normalized)
            if receipt is not None:
                continue
            receipt = self._commit_recovery(key, record, normalized)
            recovered.append(
                _result(
                    "recovered",
                    key,
                    payload_digest=normalized["payload_sha256"],
                    receipt=receipt,
                )
            )
        return recovered

    def complete(self, completion: Any) -> dict:
        """Submit, resume or replay one completion without duplicate M04 effects."""
        try:
            normalized = validate_completion(completion)
        except CompletionRefusal as exc:
            return _result(
                "rejected",
                _safe_key(completion),
                code=exc.code,
                payload_digest=_safe_payload_digest(completion),
                detail=str(exc),
            )
        key = normalized["completion_id"]
        try:
            record = self.store.journal.get(key)
            if record is not None:
                stored = self._validated_journal_record(key, record)
                if stored["completion_sha256"] != normalized["completion_sha256"]:
                    # Conflict responses contain no clock, counter or random value
                    # and deliberately do not append a negative receipt/event.
                    conflict = _result(
                        "conflict",
                        key,
                        code="IDEMPOTENCY_PAYLOAD_CONFLICT",
                        payload_digest=normalized["payload_sha256"],
                        receipt=self.store.receipts.get(key),
                        detail="completion id is already bound to a different payload digest",
                    )
                    conflict["stored_payload_sha256"] = stored["payload_sha256"]
                    conflict["incoming_payload_sha256"] = normalized["payload_sha256"]
                    return conflict
                receipt = self._validated_receipt(record, stored)
                if receipt is not None:
                    self.store.replay_count += 1
                    return _result(
                        "replayed",
                        key,
                        payload_digest=stored["payload_sha256"],
                        receipt=receipt,
                    )
                receipt = self._commit_recovery(key, record, stored)
                return _result(
                    "recovered",
                    key,
                    payload_digest=stored["payload_sha256"],
                    receipt=receipt,
                )
            if key in self.store.receipts:
                raise StoreIntegrityError("rollback receipt exists without a journal intent")

            before = self.target.snapshot()
            record = {
                "schema": JOURNAL_SCHEMA,
                "completion_id": key,
                "completion": _wire_completion(normalized),
                "completion_sha256": normalized["completion_sha256"],
                "payload_sha256": normalized["payload_sha256"],
                "before_target": before,
                "status": "JOURNALED",
            }
            self.store.journal[key] = record
            self.store.events.append({"event": "journal_append", "completion_id": key})
            self._fire_crash("after_journal")
            receipt = self._commit_recovery(key, record, normalized)
            return _result(
                "committed",
                key,
                payload_digest=normalized["payload_sha256"],
                receipt=receipt,
            )
        except CompletionRefusal as exc:
            return _result(
                "rejected",
                key,
                code=exc.code,
                payload_digest=normalized["payload_sha256"],
                detail=str(exc),
            )


class UngatedCompletionPath:
    """Regression fixture for the naive current duplicate-completion path."""

    def __init__(self, target: M04ResidualTarget | None = None) -> None:
        self.target = target if target is not None else M04ResidualTarget()
        self.history: list[dict] = []

    def complete(self, completion: Any) -> dict:
        normalized = validate_completion(completion)
        self.target.apply(normalized)
        application = self.target.applications[-1]
        # No durable pre-effect journal and no duplicate check: each replay
        # creates a new application id and overwrites the observable receipt.
        record = {
            "completion_id": normalized["completion_id"],
            "completion_sha256": normalized["completion_sha256"],
            "payload_sha256": normalized["payload_sha256"],
            "before_target": {
                "schema": RESIDUAL_STATE_SCHEMA,
                "applications": copy.deepcopy(self.target.applications[:-1]),
            },
        }
        receipt = _make_rollback_receipt(record, application, self.target.snapshot())
        self.history.append(receipt)
        return _result(
            "committed",
            normalized["completion_id"],
            payload_digest=normalized["payload_sha256"],
            receipt=receipt,
        )

    def trace(self) -> list[dict]:
        events: list[dict] = []
        for application in self.target.applications:
            events.append(
                {
                    "event": "residual_application",
                    "completion_id": application["completion_id"],
                    "application_id": application["application_id"],
                }
            )
        for receipt in self.history:
            events.append(
                {
                    "event": "rollback_receipt",
                    "completion_id": receipt["completion_id"],
                    "receipt_sha256": receipt["receipt_sha256"],
                }
            )
        return events


def completion_trace(store: CompletionStore, target: M04ResidualTarget) -> list[dict]:
    """Flatten gated durable state for the duplicate-completion regression check."""
    events: list[dict] = []
    for application in target.applications:
        events.append(
            {
                "event": "residual_application",
                "completion_id": application["completion_id"],
                "application_id": application["application_id"],
            }
        )
    for key in sorted(store.receipts):
        events.append(
            {
                "event": "rollback_receipt",
                "completion_id": key,
                "receipt_sha256": store.receipts[key]["receipt_sha256"],
            }
        )
    return events


def duplicate_completion_violations(trace: Any) -> list[str]:
    """Return deterministic exactly-once/stable-receipt contract violations."""
    if type(trace) is not list:
        return ["malformed-trace"]
    applications: dict[str, list] = {}
    receipt_hashes: dict[str, set] = {}
    receipt_counts: dict[str, int] = {}
    violations: list[str] = []
    for event in trace:
        if type(event) is not dict or event.get("event") not in (
            "residual_application",
            "rollback_receipt",
        ):
            violations.append("malformed-trace-event")
            continue
        key = event.get("completion_id")
        if type(key) is not str:
            violations.append("trace-event-without-completion-id")
            continue
        if event["event"] == "residual_application":
            applications.setdefault(key, []).append(event.get("application_id"))
        else:
            receipt_counts[key] = receipt_counts.get(key, 0) + 1
            receipt_hashes.setdefault(key, set()).add(event.get("receipt_sha256"))
    for key in sorted(set(applications) | set(receipt_counts)):
        count = len(applications.get(key, []))
        if count > 1:
            violations.append(f"duplicate-residual-application:{key}")
        if count == 0:
            violations.append(f"rollback-receipt-without-residual:{key}")
        if receipt_counts.get(key, 0) > 1:
            violations.append(f"duplicate-rollback-receipt:{key}")
        if len(receipt_hashes.get(key, set())) > 1:
            violations.append(f"unstable-rollback-receipt:{key}")
        if count and key not in receipt_counts:
            violations.append(f"residual-without-rollback-receipt:{key}")
    return violations


def assert_duplicate_completion_contract(trace: Any) -> None:
    """Assertion used unchanged for RED baseline and GREEN fixed-path tests."""
    violations = duplicate_completion_violations(trace)
    if violations:
        raise AssertionError("; ".join(violations))
