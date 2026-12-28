"""Crash-safe, deterministic release integration and reconciliation (M01).

This DEV candidate adds an in-memory transactional layer around the existing
V27 readiness receipts (PRODUCT:F11--F16).  It performs no I/O and never
mutates caller-owned objects.  A caller persists the returned ``state`` using
whatever durable store it owns; this module deliberately does not implement a
second storage runtime.

Transaction contract
====================
``integrate_release`` returns a new state.  Its optional ``crash_after``
argument models a process stop after the journal, inventory write, or guard
write.  The returned crashed state is the restart input.  ``recover_release``
uses the sealed journal to complete exactly that transaction, while
``rollback_release`` restores the exact pre-transaction inventory and guard
mappings.  Release registries are mappings keyed by release id, so completing
or replaying a transaction cannot append a duplicate entry.

A release has this minimal shape::

    {
      "release_id": "release-2026-12-27",
      "payload": {
        "inventory_sha256": "<readiness inventory binding>",
        "frontier_sha256": "<current context frontier binding>",
        ... caller-owned release data ...
      }
    }

The readiness receipt must be a ready, self-hash-valid output from
``assess_release_readiness`` or ``integrate_release_readiness``.  The compact
``evaluate_release_gate`` receipt is also accepted when the payload carries its
``base_readiness_sha256`` and ``frontier_sha256`` bindings explicitly.  A
changed payload, changed readiness receipt, or stale current frontier can
therefore never be hidden by an idempotent replay.

The journal and every release entry carry SHA-256 bindings over canonical JSON.
Unexpected state divergence, an orphaned guard-only rollback, a missing
readiness receipt, and tampered evidence are typed refusals; none fails open.
This is local DEV logic only, not product or production qualification.
"""
from __future__ import annotations

import copy
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # pragma: no cover - path present under discovery
    sys.path.insert(0, _HERE)

import release_inventory as ri  # noqa: E402
import v27_context_budget_frontier as frontier  # noqa: E402

SCHEMA = "jarvis.m01.crash_safe_release_reconcile/1"
STATE_SCHEMA = "jarvis.m01.crash_safe_release_state/1"
INVENTORY_STATE_SCHEMA = "jarvis.m01.crash_safe_inventory_state/1"
GUARD_STATE_SCHEMA = "jarvis.m01.crash_safe_guard_state/1"
ENTRY_SCHEMA = "jarvis.m01.crash_safe_release_entry/1"
JOURNAL_SCHEMA = "jarvis.m01.crash_safe_release_journal/1"
RESULT_SCHEMA = "jarvis.m01.crash_safe_release_result/1"
INSPECTION_SCHEMA = "jarvis.m01.crash_safe_release_inspection/1"
SOURCE_REFS = (
    "PRODUCT:F11",
    "PRODUCT:F12",
    "PRODUCT:F13",
    "PRODUCT:F14",
    "PRODUCT:F15",
    "PRODUCT:F16",
)

READINESS_SCHEMA = "jarvis.m01.context_health_release_readiness/1"
INTEGRATED_READINESS_SCHEMA = "jarvis.m01.integrate_context_health_release/1"
GATE_READINESS_SCHEMA = "jarvis.m01.integrate_context_health_release_guard_inventory/1"

STATUS_COMMITTED = "COMMITTED"
STATUS_IDEMPOTENT = "IDEMPOTENT"
STATUS_CRASHED = "CRASHED"
STATUS_RECOVERED = "RECOVERED"
STATUS_ROLLED_BACK = "ROLLED_BACK"
STATUS_NOOP = "NOOP"

PHASE_JOURNAL = "JOURNAL_WRITTEN"
PHASE_INVENTORY = "INVENTORY_UPDATED"
PHASE_GUARD = "GUARD_UPDATED"
CRASH_POINTS = (PHASE_JOURNAL, PHASE_INVENTORY, PHASE_GUARD)

REASON_MISSING_READINESS = "MISSING_READINESS_RECEIPT"
REASON_READINESS_NOT_READY = "READINESS_NOT_READY"
REASON_READINESS_INVALID = "INVALID_READINESS_RECEIPT"
REASON_READINESS_MISMATCH = "READINESS_RECEIPT_MISMATCH"
REASON_READINESS_RELEASE_MISMATCH = "READINESS_RELEASE_MISMATCH"
REASON_READINESS_REPLAY_CONFLICT = "READINESS_REPLAY_CONFLICT"
REASON_MISSING_FRONTIER = "MISSING_CONTEXT_FRONTIER"
REASON_INVALID_FRONTIER = "INVALID_CONTEXT_FRONTIER"
REASON_FRONTIER_MISMATCH = "CONTEXT_FRONTIER_RECEIPT_MISMATCH"
REASON_FRONTIER_NOT_ADMISSIBLE = "CONTEXT_FRONTIER_NOT_ADMISSIBLE"
REASON_STALE_FRONTIER = "STALE_CONTEXT_FRONTIER"
REASON_INVALID_RELEASE = "INVALID_RELEASE"
REASON_INVALID_STATE = "INVALID_RELEASE_STATE"
REASON_STATE_DIVERGENCE = "INVENTORY_GUARD_STATE_DIVERGENCE"
REASON_PENDING_TRANSACTION = "PENDING_RELEASE_TRANSACTION"
REASON_DUPLICATE_CONFLICT = "DUPLICATE_RELEASE_CONFLICT"
REASON_INVALID_CRASH_POINT = "INVALID_CRASH_POINT"
REASON_MISSING_JOURNAL = "MISSING_ROLLBACK_JOURNAL"
REASON_JOURNAL_MISMATCH = "JOURNAL_RECEIPT_MISMATCH"
REASON_JOURNAL_DIVERGENCE = "JOURNAL_STATE_DIVERGENCE"
REASON_PARTIAL_ROLLBACK = "PARTIAL_ROLLBACK_ORPHAN"
REASON_TRANSACTION_RELEASE_MISMATCH = "TRANSACTION_RELEASE_MISMATCH"

_RELEASE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX64_RE = re.compile(r"[0-9a-fA-F]{64}\Z")

canonical = ri.canonical
digest = ri.digest


class ReleaseReconcileError(ValueError):
    """Typed fail-closed refusal with stable machine-readable ``reason``."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _fail(reason: str, detail: str) -> None:
    raise ReleaseReconcileError(reason, detail)


def _clone(value: Any) -> Any:
    return copy.deepcopy(value)


def _hash(value: Any, reason: str = REASON_INVALID_STATE) -> str:
    try:
        return digest(canonical(value).encode("utf-8"))
    except (TypeError, ValueError) as err:
        _fail(reason, f"value is not canonically representable: {err}")
    raise AssertionError("unreachable")


def _hash_except(record: Mapping, hash_key: str, reason: str) -> str:
    return _hash({key: value for key, value in record.items() if key != hash_key}, reason)


def _require_mapping(value: Any, reason: str, detail: str) -> Mapping:
    if not isinstance(value, Mapping):
        _fail(reason, f"{detail}; got {type(value).__name__}")
    return value


def _require_sha(value: Any, reason: str, field: str) -> str:
    if not isinstance(value, str) or not _HEX64_RE.fullmatch(value):
        _fail(reason, f"{field} must be a 64-character SHA-256 hex digest")
    return value.lower()


def _valid_release_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_RELEASE_ID_RE.fullmatch(value))


def _release_id(release: Mapping) -> str:
    release_id = release.get("release_id")
    if not _valid_release_id(release_id):
        _fail(
            REASON_INVALID_RELEASE,
            "release_id must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}",
        )
    return release_id


def initial_state() -> dict:
    """Return an empty, JSON-serializable release/inventory/guard state."""
    return {
        "schema": STATE_SCHEMA,
        "inventory": {"schema": INVENTORY_STATE_SCHEMA, "releases": {}},
        "guard": {"schema": GUARD_STATE_SCHEMA, "releases": {}},
        "journal": None,
    }


def state_hash(state: Mapping) -> str:
    """Hash the complete state, including journal and readiness evidence."""
    return _hash(state)


def export_json(value: Mapping) -> str:
    """Return canonical reproducible JSON; perform no filesystem write."""
    _require_mapping(value, REASON_INVALID_STATE, "export value must be a mapping")
    try:
        return canonical(value)
    except (TypeError, ValueError) as err:
        _fail(REASON_INVALID_STATE, f"value is not canonically representable: {err}")
    raise AssertionError("unreachable")


def _validate_release(release: Any) -> tuple[Mapping, str, str, str, str, str]:
    release = _require_mapping(release, REASON_INVALID_RELEASE, "release must be a mapping")
    release_id = _release_id(release)
    payload = _require_mapping(
        release.get("payload"), REASON_INVALID_RELEASE, "release payload must be a mapping"
    )
    inventory_sha = _require_sha(
        payload.get("inventory_sha256"), REASON_INVALID_RELEASE, "payload.inventory_sha256"
    )
    frontier_sha = _require_sha(
        payload.get("frontier_sha256"), REASON_INVALID_RELEASE, "payload.frontier_sha256"
    )
    release_sha = _hash(release, REASON_INVALID_RELEASE)
    payload_sha = _hash(payload, REASON_INVALID_RELEASE)
    return release, release_id, release_sha, payload_sha, inventory_sha, frontier_sha


def _readiness_summary(receipt: Any) -> dict:
    """Verify a supported readiness receipt and extract its exact bindings."""
    if receipt is None:
        _fail(REASON_MISSING_READINESS, "a ready readiness receipt is mandatory")
    receipt = _require_mapping(
        receipt, REASON_READINESS_INVALID, "readiness receipt must be a mapping"
    )
    if receipt.get("ready") is not True:
        _fail(REASON_READINESS_NOT_READY, "readiness receipt does not prove ready=True")

    schema = receipt.get("schema")
    if schema == READINESS_SCHEMA:
        kind = "readiness"
        hash_key = "readiness_sha256"
    elif schema == INTEGRATED_READINESS_SCHEMA:
        kind = "integrated"
        hash_key = "integration_sha256"
    elif schema == GATE_READINESS_SCHEMA:
        kind = "gate"
        hash_key = "gate_sha256"
    else:
        _fail(REASON_READINESS_INVALID, f"unsupported readiness schema: {schema!r}")

    claimed = _require_sha(receipt.get(hash_key), REASON_READINESS_INVALID, hash_key)
    computed = _hash_except(receipt, hash_key, REASON_READINESS_INVALID)
    if claimed != computed:
        _fail(REASON_READINESS_MISMATCH, f"{hash_key} does not match receipt content")

    if kind == "readiness":
        try:
            inventory_sha = receipt["inventory"]["inventory_sha256"]
            frontier_sha = receipt["gates"]["context_budget"]["frontier_sha256"]
        except (KeyError, TypeError):
            _fail(REASON_READINESS_INVALID, "readiness receipt lacks inventory/frontier bindings")
        inventory_sha = _require_sha(
            inventory_sha, REASON_READINESS_INVALID, "inventory.inventory_sha256"
        )
        frontier_sha = _require_sha(
            frontier_sha, REASON_READINESS_INVALID, "gates.context_budget.frontier_sha256"
        )
        base_readiness_sha = claimed
    elif kind == "integrated":
        nested = _require_mapping(
            receipt.get("readiness"),
            REASON_READINESS_INVALID,
            "integrated receipt must carry its full base readiness receipt",
        )
        nested_summary = _readiness_summary(nested)
        try:
            inventory_sha = receipt["readiness"]["inventory"]["inventory_sha256"]
            frontier_sha = receipt["frontier"]["frontier_sha256"]
        except (KeyError, TypeError):
            _fail(REASON_READINESS_INVALID, "integrated receipt lacks inventory/frontier bindings")
        inventory_sha = _require_sha(
            inventory_sha, REASON_READINESS_INVALID, "readiness.inventory.inventory_sha256"
        )
        frontier_sha = _require_sha(
            frontier_sha, REASON_READINESS_INVALID, "frontier.frontier_sha256"
        )
        if (
            inventory_sha != nested_summary["inventory_sha256"]
            or frontier_sha != nested_summary["frontier_sha256"]
        ):
            _fail(
                REASON_READINESS_MISMATCH,
                "integrated summary diverges from its nested readiness evidence",
            )
        base_readiness_sha = nested_summary["receipt_sha256"]
    else:
        inventory_sha = _require_sha(
            receipt.get("inventory_sha256"), REASON_READINESS_INVALID, "inventory_sha256"
        )
        base_readiness_sha = _require_sha(
            receipt.get("base_readiness_sha256"),
            REASON_READINESS_INVALID,
            "base_readiness_sha256",
        )
        # The compact gate intentionally omits the full frontier.  Its caller
        # must bind that frontier in the release payload (checked below).
        frontier_sha = None

    return {
        "kind": kind,
        "receipt_sha256": claimed,
        "inventory_sha256": inventory_sha,
        "frontier_sha256": frontier_sha,
        "base_readiness_sha256": base_readiness_sha,
    }


def readiness_receipt_hash(receipt: Mapping) -> str:
    """Return the verified schema-specific hash of a ready receipt."""
    return _readiness_summary(receipt)["receipt_sha256"]


def _validate_frontier(report: Any) -> str:
    if report is None:
        _fail(REASON_MISSING_FRONTIER, "the current context frontier report is mandatory")
    report = _require_mapping(
        report, REASON_INVALID_FRONTIER, "frontier report must be a mapping"
    )
    if report.get("schema") != frontier.SCHEMA:
        _fail(REASON_INVALID_FRONTIER, f"unexpected frontier schema: {report.get('schema')!r}")
    claimed = _require_sha(
        report.get("frontier_sha256"), REASON_INVALID_FRONTIER, "frontier_sha256"
    )
    payload = {
        "schema": frontier.SCHEMA,
        "ceilings": report.get("ceilings"),
        "frontier": report.get("frontier"),
    }
    computed = _hash(payload, REASON_INVALID_FRONTIER)
    if claimed != computed:
        _fail(REASON_FRONTIER_MISMATCH, "frontier_sha256 does not match the supplied frontier")
    if report.get("status") != frontier.STATUS_ADMISSIBLE or not report.get("frontier"):
        _fail(
            REASON_FRONTIER_NOT_ADMISSIBLE,
            "the current frontier has no admissible context-budget point",
        )
    return claimed


def _bind_release(
    release: Mapping,
    release_id: str,
    readiness_receipt: Mapping,
    current_frontier_sha: str,
) -> dict:
    """Validate all release/receipt/current-frontier bindings before any write."""
    _release, _, release_sha, payload_sha, inventory_sha, frontier_sha = _validate_release(release)
    summary = _readiness_summary(readiness_receipt)
    payload = release["payload"]

    if inventory_sha != summary["inventory_sha256"]:
        _fail(
            REASON_READINESS_RELEASE_MISMATCH,
            f"release {release_id!r} inventory binding differs from readiness evidence",
        )
    if summary["kind"] == "gate":
        declared_base = _require_sha(
            payload.get("base_readiness_sha256"),
            REASON_READINESS_RELEASE_MISMATCH,
            "payload.base_readiness_sha256",
        )
        if declared_base != summary["base_readiness_sha256"]:
            _fail(
                REASON_READINESS_RELEASE_MISMATCH,
                "compact gate base_readiness_sha256 differs from the release binding",
            )
    elif frontier_sha != summary["frontier_sha256"]:
        _fail(
            REASON_STALE_FRONTIER,
            "release and readiness receipt were built for different context frontiers",
        )
    if frontier_sha != current_frontier_sha:
        _fail(
            REASON_STALE_FRONTIER,
            f"release frontier {frontier_sha} is not current frontier {current_frontier_sha}",
        )

    entry = {
        "schema": ENTRY_SCHEMA,
        "release_id": release_id,
        "release": _clone(release),
        "release_sha256": release_sha,
        "payload_sha256": payload_sha,
        "readiness_receipt": _clone(readiness_receipt),
        "readiness_receipt_sha256": summary["receipt_sha256"],
        "inventory_sha256": inventory_sha,
        "frontier_sha256": current_frontier_sha,
    }
    entry["entry_sha256"] = _hash_except(entry, "entry_sha256", REASON_INVALID_RELEASE)
    return entry


def _validate_entry(entry: Any, expected_release_id: str | None = None) -> None:
    entry = _require_mapping(entry, REASON_INVALID_STATE, "release entry must be a mapping")
    if entry.get("schema") != ENTRY_SCHEMA:
        _fail(REASON_INVALID_STATE, f"unexpected release entry schema: {entry.get('schema')!r}")
    release_id = _release_id(entry)
    if expected_release_id is not None and release_id != expected_release_id:
        _fail(REASON_INVALID_STATE, "registry key and entry release_id disagree")
    claimed = _require_sha(entry.get("entry_sha256"), REASON_INVALID_STATE, "entry_sha256")
    if claimed != _hash_except(entry, "entry_sha256", REASON_INVALID_STATE):
        _fail(REASON_INVALID_STATE, f"release entry {release_id!r} hash is stale")

    release = entry.get("release")
    _release, _, release_sha, payload_sha, inventory_sha, frontier_sha = _validate_release(release)
    summary = _readiness_summary(entry.get("readiness_receipt"))
    checks = (
        entry.get("release_sha256") == release_sha,
        entry.get("payload_sha256") == payload_sha,
        entry.get("readiness_receipt_sha256") == summary["receipt_sha256"],
        entry.get("inventory_sha256") == inventory_sha == summary["inventory_sha256"],
        entry.get("frontier_sha256") == frontier_sha,
    )
    if not all(checks):
        _fail(REASON_INVALID_STATE, f"release entry {release_id!r} bindings are inconsistent")
    if summary["kind"] == "gate":
        declared_base = _require_sha(
            release["payload"].get("base_readiness_sha256"),
            REASON_INVALID_STATE,
            "payload.base_readiness_sha256",
        )
        if declared_base != summary["base_readiness_sha256"]:
            _fail(REASON_INVALID_STATE, "stored compact-gate base readiness binding diverges")
    elif frontier_sha != summary["frontier_sha256"]:
        _fail(REASON_INVALID_STATE, "stored release/readiness frontier bindings diverge")


def _validate_component(component: Any, schema: str, name: str) -> Mapping:
    component = _require_mapping(component, REASON_INVALID_STATE, f"{name} must be a mapping")
    if component.get("schema") != schema:
        _fail(REASON_INVALID_STATE, f"unexpected {name} schema: {component.get('schema')!r}")
    releases = _require_mapping(
        component.get("releases"), REASON_INVALID_STATE, f"{name}.releases must be a mapping"
    )
    for release_id, entry in releases.items():
        if not _valid_release_id(release_id):
            _fail(REASON_INVALID_STATE, f"invalid {name} registry key: {release_id!r}")
        _validate_entry(entry, release_id)
    return component


def _transaction_id(entry: Mapping) -> str:
    return _hash({
        "release_id": entry["release_id"],
        "release_sha256": entry["release_sha256"],
        "readiness_receipt_sha256": entry["readiness_receipt_sha256"],
        "frontier_sha256": entry["frontier_sha256"],
    })


def _seal_journal(journal: dict) -> None:
    journal["journal_sha256"] = _hash_except(journal, "journal_sha256", REASON_INVALID_STATE)


def _validate_journal(journal: Any) -> None:
    journal = _require_mapping(journal, REASON_INVALID_STATE, "journal must be a mapping")
    if journal.get("schema") != JOURNAL_SCHEMA:
        _fail(REASON_INVALID_STATE, f"unexpected journal schema: {journal.get('schema')!r}")
    if journal.get("phase") not in CRASH_POINTS:
        _fail(REASON_INVALID_STATE, f"invalid journal phase: {journal.get('phase')!r}")
    claimed = _require_sha(journal.get("journal_sha256"), REASON_JOURNAL_MISMATCH, "journal_sha256")
    if claimed != _hash_except(journal, "journal_sha256", REASON_JOURNAL_MISMATCH):
        _fail(REASON_JOURNAL_MISMATCH, "journal content does not match journal_sha256")
    entry = journal.get("release_entry")
    _validate_entry(entry)
    release_id = entry["release_id"]
    if journal.get("release_id") != release_id:
        _fail(REASON_INVALID_STATE, "journal release_id differs from its release entry")
    if journal.get("transaction_id") != _transaction_id(entry):
        _fail(REASON_INVALID_STATE, "journal transaction_id differs from its bound release")
    before_inventory = _validate_component(
        journal.get("before_inventory"), INVENTORY_STATE_SCHEMA, "before_inventory"
    )
    before_guard = _validate_component(
        journal.get("before_guard"), GUARD_STATE_SCHEMA, "before_guard"
    )
    if before_inventory["releases"] != before_guard["releases"]:
        _fail(REASON_JOURNAL_DIVERGENCE, "journal pre-transaction states were not reconciled")
    if release_id in before_inventory["releases"] or release_id in before_guard["releases"]:
        _fail(REASON_JOURNAL_DIVERGENCE, "new-release journal unexpectedly replaces an old entry")


def _validate_state(state: Any) -> dict:
    state = _clone(_require_mapping(state, REASON_INVALID_STATE, "state must be a mapping"))
    if state.get("schema") != STATE_SCHEMA:
        _fail(REASON_INVALID_STATE, f"unexpected state schema: {state.get('schema')!r}")
    if set(state) != {"schema", "inventory", "guard", "journal"}:
        _fail(REASON_INVALID_STATE, "state must contain exactly schema/inventory/guard/journal")
    _validate_component(state.get("inventory"), INVENTORY_STATE_SCHEMA, "inventory")
    _validate_component(state.get("guard"), GUARD_STATE_SCHEMA, "guard")
    if state["journal"] is not None:
        _validate_journal(state["journal"])
    _hash(state)  # fail closed on non-JSON values in caller-owned metadata
    return state


def _divergence(state: Mapping) -> dict:
    inventory = state["inventory"]["releases"]
    guard = state["guard"]["releases"]
    inventory_ids = set(inventory)
    guard_ids = set(guard)
    return {
        "inventory_only": sorted(inventory_ids - guard_ids),
        "guard_only": sorted(guard_ids - inventory_ids),
        "changed_entries": sorted(
            release_id for release_id in inventory_ids & guard_ids
            if inventory[release_id] != guard[release_id]
        ),
    }


def _assert_reconciled(state: Mapping) -> None:
    if state["journal"] is not None:
        _fail(REASON_PENDING_TRANSACTION, "recover or roll back the open transaction first")
    divergence = _divergence(state)
    if any(divergence.values()):
        _fail(REASON_STATE_DIVERGENCE, canonical(divergence))


def inspect_state(state: Mapping) -> dict:
    """Return a non-mutating reconciliation report, including crash states."""
    checked = _validate_state(state)
    divergence = _divergence(checked)
    report = {
        "schema": INSPECTION_SCHEMA,
        "consistent": not any(divergence.values()),
        "pending_transaction": checked["journal"] is not None,
        "transaction_id": (
            checked["journal"]["transaction_id"] if checked["journal"] is not None else None
        ),
        "release_ids": sorted(
            set(checked["inventory"]["releases"]) | set(checked["guard"]["releases"])
        ),
        **divergence,
        "state_sha256": state_hash(checked),
    }
    return report


def _result(
    status: str,
    state: dict,
    *,
    release_id: str | None,
    changed: bool,
    transaction_id: str | None,
    readiness_receipt_sha256: str | None,
    detail: str,
) -> dict:
    result = {
        "schema": RESULT_SCHEMA,
        "status": status,
        "release_id": release_id,
        "changed": changed,
        "committed": status in (STATUS_COMMITTED, STATUS_IDEMPOTENT, STATUS_RECOVERED),
        "transaction_id": transaction_id,
        "readiness_receipt_sha256": readiness_receipt_sha256,
        "detail": detail,
        "state": state,
        "state_sha256": state_hash(state),
    }
    result["result_sha256"] = _hash_except(result, "result_sha256", REASON_INVALID_STATE)
    return result


def integrate_release(
    state: Mapping,
    release: Mapping,
    readiness_receipt: Mapping,
    *,
    frontier_report: Mapping,
    crash_after: str | None = None,
) -> dict:
    """Integrate one release or return an exactly unchanged idempotent state.

    ``crash_after`` may be ``JOURNAL_WRITTEN``, ``INVENTORY_UPDATED`` or
    ``GUARD_UPDATED``.  It returns ``status=CRASHED`` with the corresponding
    restart state rather than raising an exception.  Every validation and
    replay conflict raises :class:`ReleaseReconcileError` before any state
    change, and caller-owned inputs are never mutated.
    """
    checked = _validate_state(state)
    _assert_reconciled(checked)
    if crash_after is not None and crash_after not in CRASH_POINTS:
        _fail(REASON_INVALID_CRASH_POINT, f"crash_after must be one of {CRASH_POINTS}")

    release_id = _release_id(
        _require_mapping(release, REASON_INVALID_RELEASE, "release must be a mapping")
    )
    current_frontier_sha = _validate_frontier(frontier_report)
    entry = _bind_release(release, release_id, readiness_receipt, current_frontier_sha)

    existing = checked["inventory"]["releases"].get(release_id)
    if existing is not None:
        if existing["release_sha256"] != entry["release_sha256"]:
            _fail(
                REASON_DUPLICATE_CONFLICT,
                f"release {release_id!r} was already integrated with a different payload",
            )
        if existing["frontier_sha256"] != current_frontier_sha:
            _fail(REASON_STALE_FRONTIER, "stored release frontier is stale")
        if existing["readiness_receipt_sha256"] != entry["readiness_receipt_sha256"]:
            _fail(
                REASON_READINESS_REPLAY_CONFLICT,
                "idempotent replay cannot replace or waive the original readiness evidence",
            )
        return _result(
            STATUS_IDEMPOTENT,
            checked,
            release_id=release_id,
            changed=False,
            transaction_id=None,
            readiness_receipt_sha256=existing["readiness_receipt_sha256"],
            detail="identical release replay; original readiness evidence preserved",
        )

    working = _clone(checked)
    transaction_id = _transaction_id(entry)
    journal = {
        "schema": JOURNAL_SCHEMA,
        "transaction_id": transaction_id,
        "release_id": release_id,
        "phase": PHASE_JOURNAL,
        "before_inventory": _clone(working["inventory"]),
        "before_guard": _clone(working["guard"]),
        "release_entry": _clone(entry),
    }
    _seal_journal(journal)
    working["journal"] = journal
    if crash_after == PHASE_JOURNAL:
        return _result(
            STATUS_CRASHED, working, release_id=release_id, changed=True,
            transaction_id=transaction_id,
            readiness_receipt_sha256=entry["readiness_receipt_sha256"],
            detail="simulated crash after durable journal write",
        )

    working["inventory"]["releases"][release_id] = _clone(entry)
    journal["phase"] = PHASE_INVENTORY
    _seal_journal(journal)
    if crash_after == PHASE_INVENTORY:
        return _result(
            STATUS_CRASHED, working, release_id=release_id, changed=True,
            transaction_id=transaction_id,
            readiness_receipt_sha256=entry["readiness_receipt_sha256"],
            detail="simulated crash between inventory and guard updates",
        )

    working["guard"]["releases"][release_id] = _clone(entry)
    journal["phase"] = PHASE_GUARD
    _seal_journal(journal)
    if crash_after == PHASE_GUARD:
        return _result(
            STATUS_CRASHED, working, release_id=release_id, changed=True,
            transaction_id=transaction_id,
            readiness_receipt_sha256=entry["readiness_receipt_sha256"],
            detail="simulated crash after guard update and before journal cleanup",
        )

    working["journal"] = None
    _assert_reconciled(working)
    return _result(
        STATUS_COMMITTED, working, release_id=release_id, changed=True,
        transaction_id=transaction_id,
        readiness_receipt_sha256=entry["readiness_receipt_sha256"],
        detail="inventory and guard committed as one journaled release",
    )


def _transaction_shapes(state: Mapping) -> tuple[dict, dict, dict, dict]:
    journal = state["journal"]
    entry = journal["release_entry"]
    release_id = journal["release_id"]
    before_inventory = _clone(journal["before_inventory"])
    before_guard = _clone(journal["before_guard"])
    after_inventory = _clone(before_inventory)
    after_guard = _clone(before_guard)
    after_inventory["releases"][release_id] = _clone(entry)
    after_guard["releases"][release_id] = _clone(entry)
    return before_inventory, before_guard, after_inventory, after_guard


def _classify_transaction(state: Mapping) -> str:
    before_i, before_g, after_i, after_g = _transaction_shapes(state)
    current_i = state["inventory"]
    current_g = state["guard"]
    if current_i == before_i and current_g == after_g:
        _fail(
            REASON_PARTIAL_ROLLBACK,
            "inventory rollback with a guard-only release would orphan the guard entry",
        )
    if current_i == before_i and current_g == before_g:
        return PHASE_JOURNAL
    if current_i == after_i and current_g == before_g:
        return PHASE_INVENTORY
    if current_i == after_i and current_g == after_g:
        return PHASE_GUARD
    _fail(
        REASON_JOURNAL_DIVERGENCE,
        "current inventory/guard state matches no legal phase of the sealed transaction",
    )
    raise AssertionError("unreachable")


def _check_requested_release(journal: Mapping, release_id: str | None) -> None:
    if release_id is not None and journal["release_id"] != release_id:
        _fail(
            REASON_TRANSACTION_RELEASE_MISMATCH,
            f"open transaction is for {journal['release_id']!r}, not {release_id!r}",
        )


def recover_release(state: Mapping, *, release_id: str | None = None) -> dict:
    """Restart and complete the sealed transaction without duplicate entries."""
    working = _validate_state(state)
    journal = working["journal"]
    if journal is None:
        divergence = _divergence(working)
        if any(divergence.values()):
            _fail(
                REASON_STATE_DIVERGENCE,
                "inventory and guard disagree without a journal proving how to reconcile them",
            )
        return _result(
            STATUS_NOOP, working, release_id=release_id, changed=False,
            transaction_id=None, readiness_receipt_sha256=None,
            detail="state is already reconciled; no open transaction",
        )

    _check_requested_release(journal, release_id)
    phase = _classify_transaction(working)
    _bi, _bg, after_i, after_g = _transaction_shapes(working)
    entry = journal["release_entry"]
    working["inventory"] = after_i
    working["guard"] = after_g
    working["journal"] = None
    _assert_reconciled(working)
    return _result(
        STATUS_RECOVERED, working, release_id=entry["release_id"], changed=True,
        transaction_id=journal["transaction_id"],
        readiness_receipt_sha256=entry["readiness_receipt_sha256"],
        detail=f"recovered sealed transaction from observed phase {phase}",
    )


def rollback_release(state: Mapping, *, release_id: str | None = None) -> dict:
    """Restore the exact pre-transaction inventory and guard state atomically."""
    working = _validate_state(state)
    journal = working["journal"]
    if journal is None:
        _fail(REASON_MISSING_JOURNAL, "rollback requires a sealed open transaction")
    _check_requested_release(journal, release_id)
    _classify_transaction(working)  # rejects partial/orphaning and foreign states
    before_i, before_g, _ai, _ag = _transaction_shapes(working)
    entry = journal["release_entry"]
    working["inventory"] = before_i
    working["guard"] = before_g
    working["journal"] = None
    _assert_reconciled(working)
    return _result(
        STATUS_ROLLED_BACK, working, release_id=entry["release_id"], changed=True,
        transaction_id=journal["transaction_id"],
        readiness_receipt_sha256=entry["readiness_receipt_sha256"],
        detail="exact pre-transaction inventory and guard mappings restored",
    )


__all__ = [
    "SCHEMA", "STATE_SCHEMA", "ENTRY_SCHEMA", "JOURNAL_SCHEMA", "SOURCE_REFS",
    "STATUS_COMMITTED", "STATUS_IDEMPOTENT", "STATUS_CRASHED",
    "STATUS_RECOVERED", "STATUS_ROLLED_BACK", "STATUS_NOOP",
    "PHASE_JOURNAL", "PHASE_INVENTORY", "PHASE_GUARD", "CRASH_POINTS",
    "REASON_MISSING_READINESS", "REASON_READINESS_NOT_READY",
    "REASON_READINESS_INVALID", "REASON_READINESS_MISMATCH",
    "REASON_READINESS_RELEASE_MISMATCH", "REASON_READINESS_REPLAY_CONFLICT",
    "REASON_MISSING_FRONTIER", "REASON_INVALID_FRONTIER",
    "REASON_FRONTIER_MISMATCH", "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_STALE_FRONTIER", "REASON_INVALID_RELEASE", "REASON_INVALID_STATE",
    "REASON_STATE_DIVERGENCE", "REASON_PENDING_TRANSACTION",
    "REASON_DUPLICATE_CONFLICT", "REASON_INVALID_CRASH_POINT",
    "REASON_MISSING_JOURNAL", "REASON_JOURNAL_MISMATCH",
    "REASON_JOURNAL_DIVERGENCE", "REASON_PARTIAL_ROLLBACK",
    "REASON_TRANSACTION_RELEASE_MISMATCH", "ReleaseReconcileError",
    "initial_state", "state_hash", "readiness_receipt_hash", "export_json",
    "inspect_state", "integrate_release", "recover_release", "rollback_release",
    "canonical", "digest",
]
