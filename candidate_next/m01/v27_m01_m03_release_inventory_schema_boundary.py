"""Schema-boundary restart records for the M01 -> M03 release inventory.

This DEV candidate connects the real :mod:`release_inventory` builder to two
independent consumer-side state machines.  It does not alter the two existing,
read-only fixture consumers; ``CONSUMER_IDS`` names their integration points.
The boundary added here is suitable for both consumers because it is strict,
deterministic and independent of consumer identity.

A restart record carries exactly one complete inventory and one sealed rollback
receipt.  The receipt binds the restart id, new release, new inventory and exact
previous release.  Consumers validate the complete schema and both SHA-256 seals
before returning a new state.  State is caller-owned and JSON serializable:
export it before a simulated restart and restore it with ``parse_state`` or
``ReleaseInventoryConsumer.from_snapshot``.  No filesystem, network, process or
production effect is performed.

Replaying an identical restart id returns its originally retained receipt and
the byte-equivalent prior state.  A conflicting replay, divergent previous
state, unknown field, malformed/truncated receipt, or broken inventory binding
fails closed.  ``recover_after_partial_write`` retains the last valid durable
snapshot and its receipt when a newer snapshot is partial or invalid.

References: PRODUCT:F02.  Local candidate only; no product qualification claim.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # pragma: no cover - discovery normally adds it
    sys.path.insert(0, _HERE)

import release_inventory as ri  # noqa: E402

SCHEMA = "jarvis.m01.release_inventory_schema_boundary/1"
RECORD_SCHEMA = "jarvis.m01.release_inventory_restart_record/1"
RECEIPT_SCHEMA = "jarvis.m01.release_inventory_rollback_receipt/1"
STATE_SCHEMA = "jarvis.m01.release_inventory_consumer_state/1"
RESULT_SCHEMA = "jarvis.m01.release_inventory_consumer_result/1"
PAIR_SCHEMA = "jarvis.m01.release_inventory_consumer_pair/1"
EMISSION_SCHEMA = "jarvis.m01.release_inventory_emission/1"
RECOVERY_SCHEMA = "jarvis.m01.release_inventory_restart_recovery/1"
SOURCE_REFS = ("PRODUCT:F02",)

CONSUMER_IDS = (
    "consumer_8f73b84c99a6",
    "consumer_ebf043277869",
)
CONSUMER_PATHS = tuple(f"candidate_next/m01/{name}.py" for name in CONSUMER_IDS)

STATUS_ADVANCED = "ADVANCED"
STATUS_REPLAYED = "REPLAYED"
STATUS_RESTORED = "RESTORED"
STATUS_RETAINED = "RETAINED"
STATUS_PARTIAL_QUARANTINED = "PARTIAL_WRITE_QUARANTINED"

REASON_MISSING_RECORD = "MISSING_RESTART_RECORD"
REASON_TRUNCATED_RECORD = "TRUNCATED_RESTART_RECORD"
REASON_INVALID_RECORD = "INVALID_RESTART_RECORD"
REASON_SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
REASON_MISSING_FIELD = "MISSING_FIELD"
REASON_UNKNOWN_FIELD = "UNKNOWN_FIELD"
REASON_INVALID_IDENTIFIER = "INVALID_IDENTIFIER"
REASON_INVALID_INVENTORY = "INVALID_INVENTORY"
REASON_INVENTORY_MISMATCH = "INVENTORY_BINDING_MISMATCH"
REASON_MISSING_RECEIPT = "MISSING_ROLLBACK_RECEIPT"
REASON_INVALID_RECEIPT = "INVALID_ROLLBACK_RECEIPT"
REASON_RECEIPT_SEAL = "ROLLBACK_RECEIPT_SEAL_MISMATCH"
REASON_RECORD_SEAL = "RESTART_RECORD_SEAL_MISMATCH"
REASON_PREVIOUS_STATE = "PREVIOUS_RELEASE_MISMATCH"
REASON_REPLAY_CONFLICT = "RESTART_REPLAY_CONFLICT"
REASON_DUPLICATE_RELEASE = "DUPLICATE_RELEASE_ADVANCE"
REASON_INVALID_STATE = "INVALID_CONSUMER_STATE"
REASON_TRUNCATED_STATE = "TRUNCATED_CONSUMER_STATE"
REASON_STATE_DIVERGENCE = "CONSUMER_STATE_DIVERGENCE"
REASON_CONSUMER_PARITY = "CONSUMER_PARITY_DIVERGED"

RECORD_FIELDS = frozenset(
    {"schema", "restart_id", "release_id", "inventory", "rollback_receipt", "record_sha256"}
)
RECEIPT_FIELDS = frozenset(
    {
        "schema",
        "restart_id",
        "release_id",
        "inventory_sha256",
        "previous_release_id",
        "previous_inventory_sha256",
        "receipt_sha256",
    }
)
STATE_FIELDS = frozenset(
    {
        "schema",
        "release_seq",
        "release_id",
        "inventory",
        "processed_restarts",
        "last_restart_id",
        "rollback_receipt",
    }
)
PROCESSED_FIELDS = frozenset({"record_sha256", "rollback_receipt"})

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

canonical = ri.canonical
digest = ri.digest


class SchemaBoundaryError(ValueError):
    """Fail-closed input/state refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class ConsumerParityError(SchemaBoundaryError):
    """Raised when valid consumer results do not retain the same state/receipt."""

    def __init__(self, detail: str):
        super().__init__(REASON_CONSUMER_PARITY, detail)


def _fail(reason: str, detail: str) -> None:
    raise SchemaBoundaryError(reason, detail)


def _clone(value: Any) -> Any:
    return copy.deepcopy(value)


def _identifier(value: Any, field: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        _fail(
            REASON_INVALID_IDENTIFIER,
            f"{field} must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}; got {value!r}",
        )
    return value


def _sha(value: Any, field: str, reason: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        _fail(reason, f"{field} must be a lowercase 64-digit SHA-256 value; got {value!r}")
    return value


def _mapping(value: Any, reason: str, label: str) -> Mapping:
    if not isinstance(value, Mapping):
        _fail(reason, f"{label} must be a mapping; got {type(value).__name__}")
    return value


def _exact_fields(value: Mapping, expected: frozenset, label: str, reason: str) -> None:
    keys = set(value)
    missing = sorted(expected - keys)
    unknown = sorted(keys - expected, key=str)
    if missing:
        _fail(REASON_MISSING_FIELD, f"{label} is missing field(s): {', '.join(missing)}")
    if unknown:
        _fail(REASON_UNKNOWN_FIELD, f"{label} has unknown field(s): {unknown!r}")
    if len(keys) != len(value):
        _fail(reason, f"{label} contains duplicate keys")


def _hash_except(value: Mapping, hash_field: str, reason: str) -> str:
    payload = {key: item for key, item in value.items() if key != hash_field}
    try:
        return digest(canonical(payload).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        _fail(reason, f"value is not canonical JSON: {exc}")
    raise AssertionError("unreachable")


class _DuplicateKey(ValueError):
    pass


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number {value!r} is forbidden")


def _decode_json(value: Any, *, missing_reason: str, truncated_reason: str, label: str) -> Any:
    if value is None:
        _fail(missing_reason, f"{label} is absent")
    if isinstance(value, Mapping):
        return _clone(dict(value))
    if isinstance(value, (bytes, bytearray)):
        try:
            value = bytes(value).decode("utf-8")
        except UnicodeDecodeError as exc:
            _fail(truncated_reason, f"{label} is not complete UTF-8: {exc}")
    if not isinstance(value, str) or not value.strip():
        _fail(truncated_reason, f"{label} is empty or not JSON text")
    try:
        return json.loads(
            value,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, _DuplicateKey, ValueError) as exc:
        _fail(truncated_reason, f"{label} is malformed, partial, or truncated: {exc}")
    raise AssertionError("unreachable")


def validate_inventory(inventory: Any) -> dict:
    """Rebuild the real inventory and reject unknown or unbound derived data."""
    candidate = _mapping(inventory, REASON_INVALID_INVENTORY, "inventory")
    try:
        rebuilt = ri.build_inventory(
            {
                "source_version": candidate.get("source_version"),
                "files": _clone(candidate.get("files")),
            }
        )
        claimed = candidate.get("inventory_sha256")
        if claimed != rebuilt["inventory_sha256"]:
            _fail(
                REASON_INVENTORY_MISMATCH,
                "inventory_sha256 does not match the real release_inventory projection",
            )
        if dict(candidate) != rebuilt:
            _fail(
                REASON_INVALID_INVENTORY,
                "inventory derived fields, ordering, or exact field set differ from build_inventory output",
            )
        canonical(candidate)
    except ri.InventoryError as exc:
        _fail(REASON_INVALID_INVENTORY, f"release_inventory refused the inventory: {exc}")
    except (TypeError, ValueError) as exc:
        if isinstance(exc, SchemaBoundaryError):
            raise
        _fail(REASON_INVALID_INVENTORY, f"inventory is not canonical JSON: {exc}")
    return _clone(rebuilt)


def seal_rollback_receipt(receipt: Mapping) -> dict:
    """Return a copy with its deterministic content seal replaced."""
    sealed = _clone(dict(receipt))
    sealed["receipt_sha256"] = _hash_except(
        sealed, "receipt_sha256", REASON_INVALID_RECEIPT
    )
    return sealed


def make_rollback_receipt(
    restart_id: str,
    release_id: str,
    inventory_sha256: str,
    previous_release_id: str | None = None,
    previous_inventory_sha256: str | None = None,
) -> dict:
    """Build the consumer-neutral receipt retained for one restart record."""
    _identifier(restart_id, "restart_id")
    _identifier(release_id, "release_id")
    _sha(inventory_sha256, "inventory_sha256", REASON_INVALID_RECEIPT)
    _identifier(previous_release_id, "previous_release_id", nullable=True)
    _sha(
        previous_inventory_sha256,
        "previous_inventory_sha256",
        REASON_INVALID_RECEIPT,
        nullable=True,
    )
    if (previous_release_id is None) != (previous_inventory_sha256 is None):
        _fail(
            REASON_INVALID_RECEIPT,
            "previous release id and inventory digest must either both be present or both be null",
        )
    return seal_rollback_receipt(
        {
            "schema": RECEIPT_SCHEMA,
            "restart_id": restart_id,
            "release_id": release_id,
            "inventory_sha256": inventory_sha256,
            "previous_release_id": previous_release_id,
            "previous_inventory_sha256": previous_inventory_sha256,
        }
    )


def validate_rollback_receipt(receipt: Any) -> dict:
    """Validate exact receipt schema, fields, previous-release shape and seal."""
    if receipt is None:
        _fail(REASON_MISSING_RECEIPT, "rollback_receipt is required")
    candidate = _mapping(receipt, REASON_INVALID_RECEIPT, "rollback_receipt")
    _exact_fields(candidate, RECEIPT_FIELDS, "rollback_receipt", REASON_INVALID_RECEIPT)
    if candidate["schema"] != RECEIPT_SCHEMA:
        _fail(REASON_SCHEMA_MISMATCH, f"unexpected rollback receipt schema {candidate['schema']!r}")
    normalized = make_rollback_receipt(
        candidate["restart_id"],
        candidate["release_id"],
        candidate["inventory_sha256"],
        candidate["previous_release_id"],
        candidate["previous_inventory_sha256"],
    )
    claimed = _sha(
        candidate["receipt_sha256"], "receipt_sha256", REASON_INVALID_RECEIPT
    )
    if claimed != normalized["receipt_sha256"]:
        _fail(REASON_RECEIPT_SEAL, "rollback receipt content does not match receipt_sha256")
    if dict(candidate) != normalized:
        _fail(REASON_INVALID_RECEIPT, "rollback receipt is not in canonical normalized form")
    return _clone(normalized)


def seal_restart_record(record: Mapping) -> dict:
    """Return a copy with its deterministic content seal replaced."""
    sealed = _clone(dict(record))
    sealed["record_sha256"] = _hash_except(sealed, "record_sha256", REASON_INVALID_RECORD)
    return sealed


def build_restart_record(
    inventory: Mapping,
    restart_id: str,
    release_id: str,
    previous_release_id: str | None = None,
    previous_inventory_sha256: str | None = None,
) -> dict:
    """Wrap one real inventory and its mandatory rollback receipt for restart."""
    checked = validate_inventory(inventory)
    _identifier(restart_id, "restart_id")
    _identifier(release_id, "release_id")
    receipt = make_rollback_receipt(
        restart_id,
        release_id,
        checked["inventory_sha256"],
        previous_release_id,
        previous_inventory_sha256,
    )
    return seal_restart_record(
        {
            "schema": RECORD_SCHEMA,
            "restart_id": restart_id,
            "release_id": release_id,
            "inventory": checked,
            "rollback_receipt": receipt,
        }
    )


def validate_restart_record(record: Any) -> dict:
    """Parse and fully validate a record before any consumer state is consulted."""
    decoded = _decode_json(
        record,
        missing_reason=REASON_MISSING_RECORD,
        truncated_reason=REASON_TRUNCATED_RECORD,
        label="restart record",
    )
    candidate = _mapping(decoded, REASON_INVALID_RECORD, "restart record")
    if "rollback_receipt" not in candidate or candidate["rollback_receipt"] is None:
        _fail(REASON_MISSING_RECEIPT, "restart record must carry one rollback_receipt")
    _exact_fields(candidate, RECORD_FIELDS, "restart record", REASON_INVALID_RECORD)
    if candidate["schema"] != RECORD_SCHEMA:
        _fail(REASON_SCHEMA_MISMATCH, f"unexpected restart record schema {candidate['schema']!r}")
    _identifier(candidate["restart_id"], "restart_id")
    _identifier(candidate["release_id"], "release_id")
    inventory = validate_inventory(candidate["inventory"])
    receipt = validate_rollback_receipt(candidate["rollback_receipt"])
    expected_receipt = make_rollback_receipt(
        candidate["restart_id"],
        candidate["release_id"],
        inventory["inventory_sha256"],
        receipt["previous_release_id"],
        receipt["previous_inventory_sha256"],
    )
    if receipt != expected_receipt:
        _fail(
            REASON_INVENTORY_MISMATCH,
            "rollback receipt restart/release/inventory bindings differ from the restart record",
        )
    claimed = _sha(candidate["record_sha256"], "record_sha256", REASON_INVALID_RECORD)
    derived = _hash_except(candidate, "record_sha256", REASON_INVALID_RECORD)
    if claimed != derived:
        _fail(REASON_RECORD_SEAL, "restart record content does not match record_sha256")
    return _clone(dict(candidate))


def initial_state() -> dict:
    """Return an empty state shared by independently initialized consumers."""
    return {
        "schema": STATE_SCHEMA,
        "release_seq": 0,
        "release_id": None,
        "inventory": None,
        "processed_restarts": {},
        "last_restart_id": None,
        "rollback_receipt": None,
    }


def validate_state(state: Any) -> dict:
    """Validate a complete durable consumer state without changing it."""
    candidate = _mapping(state, REASON_INVALID_STATE, "consumer state")
    _exact_fields(candidate, STATE_FIELDS, "consumer state", REASON_INVALID_STATE)
    if candidate["schema"] != STATE_SCHEMA:
        _fail(REASON_INVALID_STATE, f"unexpected consumer state schema {candidate['schema']!r}")
    seq = candidate["release_seq"]
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        _fail(REASON_INVALID_STATE, f"release_seq must be an integer >= 0; got {seq!r}")
    release_id = _identifier(candidate["release_id"], "state.release_id", nullable=True)
    _identifier(candidate["last_restart_id"], "last_restart_id", nullable=True)
    inventory = candidate["inventory"]
    if inventory is not None:
        inventory = validate_inventory(inventory)
    elif release_id is not None:
        _fail(REASON_INVALID_STATE, "a current release id requires a current inventory")

    processed = _mapping(
        candidate["processed_restarts"], REASON_INVALID_STATE, "processed_restarts"
    )
    seen_release_ids = set()
    for restart_id, entry in processed.items():
        _identifier(restart_id, "processed restart id")
        entry = _mapping(entry, REASON_INVALID_STATE, f"processed_restarts[{restart_id!r}]")
        _exact_fields(entry, PROCESSED_FIELDS, f"processed_restarts[{restart_id!r}]", REASON_INVALID_STATE)
        _sha(entry["record_sha256"], "processed record_sha256", REASON_INVALID_STATE)
        receipt = validate_rollback_receipt(entry["rollback_receipt"])
        if receipt["restart_id"] != restart_id:
            _fail(REASON_INVALID_STATE, f"processed restart key {restart_id!r} differs from its receipt")
        if receipt["release_id"] in seen_release_ids:
            _fail(REASON_INVALID_STATE, f"release {receipt['release_id']!r} was advanced more than once")
        seen_release_ids.add(receipt["release_id"])

    last_id = candidate["last_restart_id"]
    retained = candidate["rollback_receipt"]
    if seq == 0:
        if processed or last_id is not None or retained is not None or release_id is not None or inventory is not None:
            _fail(REASON_INVALID_STATE, "empty release state carries release or receipt data")
    else:
        if seq != len(processed) or last_id not in processed:
            _fail(REASON_INVALID_STATE, "release_seq/processed_restarts/last_restart_id are inconsistent")
        retained = validate_rollback_receipt(retained)
        if retained != processed[last_id]["rollback_receipt"]:
            _fail(REASON_INVALID_STATE, "retained receipt differs from the last processed restart")
        if release_id != retained["release_id"] or inventory is None:
            _fail(REASON_INVALID_STATE, "current release does not match the retained receipt")
        if inventory["inventory_sha256"] != retained["inventory_sha256"]:
            _fail(REASON_INVALID_STATE, "current inventory does not match the retained receipt")
    try:
        canonical(candidate)
    except (TypeError, ValueError) as exc:
        _fail(REASON_INVALID_STATE, f"consumer state is not canonical JSON: {exc}")
    return _clone(dict(candidate))


def parse_state(snapshot: Any) -> dict:
    """Restore a JSON or mapping snapshot, rejecting a partial state write."""
    decoded = _decode_json(
        snapshot,
        missing_reason=REASON_INVALID_STATE,
        truncated_reason=REASON_TRUNCATED_STATE,
        label="consumer state snapshot",
    )
    return validate_state(decoded)


def export_state(state: Mapping) -> str:
    """Return canonical durable JSON; the caller owns any actual persistence."""
    return canonical(validate_state(state))


def state_hash(state: Mapping) -> str:
    return digest(export_state(state).encode("utf-8"))


def prepare_restart_record(
    state: Mapping,
    inventory: Mapping,
    restart_id: str,
    release_id: str,
) -> dict:
    """Build a record whose rollback receipt binds the state's exact release."""
    checked = validate_state(state)
    previous_sha = checked["inventory"]["inventory_sha256"] if checked["inventory"] else None
    return build_restart_record(
        inventory,
        restart_id,
        release_id,
        checked["release_id"],
        previous_sha,
    )


def _result(status: str, state: Mapping, record: Mapping, receipt: Mapping) -> dict:
    replayed = status == STATUS_REPLAYED
    result = {
        "schema": RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "advanced": not replayed,
        "replayed": replayed,
        "restart_id": record["restart_id"],
        "release_id": receipt["release_id"],
        "current_release_id": state["release_id"],
        "release_seq": state["release_seq"],
        "record_sha256": record["record_sha256"],
        "rollback_receipt": _clone(receipt),
        "retained_receipt": _clone(state["rollback_receipt"]),
        "state": _clone(dict(state)),
        "state_sha256": state_hash(state),
    }
    return result


def apply_restart_record(state: Mapping, record: Any) -> dict:
    """Purely apply one record, returning ``state`` plus its rollback receipt.

    All validation completes before a new state is built.  Exceptions therefore
    leave the caller's state untouched.  An identical replay returns the stored
    receipt and exactly the prior state; it never increments ``release_seq``.
    """
    checked = validate_state(state)
    candidate = validate_restart_record(record)
    restart_id = candidate["restart_id"]
    existing = checked["processed_restarts"].get(restart_id)
    if existing is not None:
        if existing["record_sha256"] != candidate["record_sha256"]:
            _fail(
                REASON_REPLAY_CONFLICT,
                f"restart id {restart_id!r} was already bound to a different record",
            )
        return _result(
            STATUS_REPLAYED,
            checked,
            candidate,
            existing["rollback_receipt"],
        )

    receipt = candidate["rollback_receipt"]
    previous_sha = checked["inventory"]["inventory_sha256"] if checked["inventory"] else None
    if (
        receipt["previous_release_id"] != checked["release_id"]
        or receipt["previous_inventory_sha256"] != previous_sha
    ):
        _fail(
            REASON_PREVIOUS_STATE,
            "rollback receipt does not bind this consumer's exact previous release",
        )
    if any(
        entry["rollback_receipt"]["release_id"] == candidate["release_id"]
        for entry in checked["processed_restarts"].values()
    ):
        _fail(
            REASON_DUPLICATE_RELEASE,
            f"release {candidate['release_id']!r} already advanced under another restart id",
        )

    working = _clone(checked)
    working["release_seq"] += 1
    working["release_id"] = candidate["release_id"]
    working["inventory"] = _clone(candidate["inventory"])
    working["processed_restarts"][restart_id] = {
        "record_sha256": candidate["record_sha256"],
        "rollback_receipt": _clone(receipt),
    }
    working["last_restart_id"] = restart_id
    working["rollback_receipt"] = _clone(receipt)
    checked_working = validate_state(working)
    return _result(STATUS_ADVANCED, checked_working, candidate, receipt)


class ReleaseInventoryConsumer:
    """Small caller-owned state wrapper used identically by both consumers."""

    def __init__(self, state: Mapping | None = None, *, consumer_id: str | None = None):
        if consumer_id is not None:
            _identifier(consumer_id, "consumer_id")
        self.consumer_id = consumer_id
        self._state = initial_state() if state is None else validate_state(state)

    @property
    def state(self) -> dict:
        return _clone(self._state)

    @property
    def release_seq(self) -> int:
        return self._state["release_seq"]

    @property
    def rollback_receipt(self) -> dict | None:
        return _clone(self._state["rollback_receipt"])

    def consume(self, record: Any) -> dict:
        """Commit only after the pure application and all validations succeed."""
        result = apply_restart_record(self._state, record)
        self._state = _clone(result["state"])
        return result

    def export_state(self) -> str:
        return export_state(self._state)

    @classmethod
    def from_snapshot(
        cls, snapshot: Any, *, consumer_id: str | None = None
    ) -> "ReleaseInventoryConsumer":
        """Construct a restarted consumer from a complete durable snapshot."""
        return cls(parse_state(snapshot), consumer_id=consumer_id)

    restart = from_snapshot


def assert_consumer_parity(results: Any) -> bool:
    """Require identical final states and rollback receipts across consumers.

    ``ADVANCED`` versus ``REPLAYED`` is intentionally not a parity failure: a
    consumer that already saw the record may honestly report replay while both
    converge to exactly the same release state and retained receipt.
    """
    values = list(results.values()) if isinstance(results, Mapping) else list(results)
    if len(values) != 2:
        raise ConsumerParityError(f"exactly two consumer results are required; got {len(values)}")
    first, second = values
    try:
        projection = [
            {
                "release_seq": item["release_seq"],
                "current_release_id": item["current_release_id"],
                "rollback_receipt": item["rollback_receipt"],
                "retained_receipt": item["retained_receipt"],
                "state": item["state"],
                "state_sha256": item["state_sha256"],
            }
            for item in values
        ]
    except (KeyError, TypeError) as exc:
        raise ConsumerParityError(f"consumer result is incomplete: {exc}") from None
    if projection[0] != projection[1]:
        raise ConsumerParityError("consumer release state or rollback receipt parity diverged")
    return True


def consume_pair(record: Any, states: Any = None) -> dict:
    """Purely present the same record to both consumer state machines."""
    if states is None:
        states = (initial_state(), initial_state())
    if not isinstance(states, (list, tuple)) or len(states) != 2:
        _fail(REASON_INVALID_STATE, "states must be a two-item list or tuple")
    results = [apply_restart_record(state, record) for state in states]
    assert_consumer_parity(results)
    by_consumer = dict(zip(CONSUMER_IDS, results))
    return {
        "schema": PAIR_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "parity": True,
        "record_sha256": results[0]["record_sha256"],
        "release_seq": results[0]["release_seq"],
        "rollback_receipt": _clone(results[0]["rollback_receipt"]),
        "consumers": by_consumer,
    }


def emit_inventory_record(
    inventory: Mapping,
    restart_id: str,
    release_id: str,
    states: Any = None,
) -> dict:
    """Build one record from a real inventory and emit it to both consumers."""
    if states is None:
        states = (initial_state(), initial_state())
    if not isinstance(states, (list, tuple)) or len(states) != 2:
        _fail(REASON_INVALID_STATE, "states must be a two-item list or tuple")
    checked_states = [validate_state(state) for state in states]
    record = prepare_restart_record(checked_states[0], inventory, restart_id, release_id)
    pair = consume_pair(record, checked_states)
    return {
        "schema": EMISSION_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "record": record,
        "parity": True,
        "rollback_receipt": _clone(pair["rollback_receipt"]),
        "consumers": pair["consumers"],
    }


def recover_after_partial_write(
    last_durable_snapshot: Any,
    candidate_snapshot: Any = None,
) -> dict:
    """Restart from a valid new snapshot or retain the last durable receipt.

    An invalid candidate is explicitly reported as quarantined.  A structurally
    valid but divergent/non-descendant candidate is also refused.  No storage is
    rewritten: the caller receives the selected state and owns persistence.
    """
    durable = parse_state(last_durable_snapshot)
    if candidate_snapshot is None:
        selected = durable
        status = STATUS_RETAINED
        rejected = None
    else:
        try:
            candidate = parse_state(candidate_snapshot)
            for restart_id, entry in durable["processed_restarts"].items():
                if candidate["processed_restarts"].get(restart_id) != entry:
                    _fail(
                        REASON_STATE_DIVERGENCE,
                        f"candidate does not retain durable restart {restart_id!r}",
                    )
            if candidate["release_seq"] < durable["release_seq"]:
                _fail(REASON_STATE_DIVERGENCE, "candidate regresses release_seq")
            selected = candidate
            status = STATUS_RESTORED if state_hash(candidate) != state_hash(durable) else STATUS_RETAINED
            rejected = None
        except SchemaBoundaryError as exc:
            selected = durable
            status = STATUS_PARTIAL_QUARANTINED
            rejected = {"reason": exc.reason, "detail": exc.detail}
    return {
        "schema": RECOVERY_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "state": _clone(selected),
        "state_sha256": state_hash(selected),
        "release_seq": selected["release_seq"],
        "rollback_receipt": _clone(selected["rollback_receipt"]),
        "rejected": rejected,
    }


# Integration-friendly aliases; all refer to the same strict implementation.
make_restart_record = build_restart_record
make_inventory_record = build_restart_record
consume_record = apply_restart_record
consume_both = consume_pair
distribute_inventory = emit_inventory_record


__all__ = [
    "SCHEMA", "RECORD_SCHEMA", "RECEIPT_SCHEMA", "STATE_SCHEMA", "RESULT_SCHEMA",
    "PAIR_SCHEMA", "EMISSION_SCHEMA", "RECOVERY_SCHEMA", "SOURCE_REFS",
    "CONSUMER_IDS", "CONSUMER_PATHS", "STATUS_ADVANCED", "STATUS_REPLAYED",
    "STATUS_RESTORED", "STATUS_RETAINED", "STATUS_PARTIAL_QUARANTINED",
    "REASON_MISSING_RECORD", "REASON_TRUNCATED_RECORD", "REASON_INVALID_RECORD",
    "REASON_SCHEMA_MISMATCH", "REASON_MISSING_FIELD", "REASON_UNKNOWN_FIELD",
    "REASON_INVALID_IDENTIFIER", "REASON_INVALID_INVENTORY",
    "REASON_INVENTORY_MISMATCH", "REASON_MISSING_RECEIPT", "REASON_INVALID_RECEIPT",
    "REASON_RECEIPT_SEAL", "REASON_RECORD_SEAL", "REASON_PREVIOUS_STATE",
    "REASON_REPLAY_CONFLICT", "REASON_DUPLICATE_RELEASE", "REASON_INVALID_STATE",
    "REASON_TRUNCATED_STATE", "REASON_STATE_DIVERGENCE", "REASON_CONSUMER_PARITY",
    "SchemaBoundaryError", "ConsumerParityError", "canonical", "digest",
    "validate_inventory", "seal_rollback_receipt", "make_rollback_receipt",
    "validate_rollback_receipt", "seal_restart_record", "build_restart_record",
    "make_restart_record", "make_inventory_record", "validate_restart_record",
    "initial_state", "validate_state", "parse_state", "export_state", "state_hash",
    "prepare_restart_record", "apply_restart_record", "consume_record",
    "ReleaseInventoryConsumer", "assert_consumer_parity", "consume_pair", "consume_both",
    "emit_inventory_record", "distribute_inventory", "recover_after_partial_write",
]
