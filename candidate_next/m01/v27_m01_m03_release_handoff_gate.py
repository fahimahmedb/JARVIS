"""V27 M01 x M03 release handoff gate -- bind a release inventory to the M03
operations-document broker (DEV candidate, PRODUCT:F01 / PRODUCT:F03).

The M01 release inventory alone cannot authorize an operator handoff: the
release path must call the M03 operations-document broker and record the
returned broker receipt as the *handoff receipt*. This module provides that
binding plus the pure verdict core that fails closed when it is incomplete:

* :func:`run_release` -- the release path. It builds the exact broker request
  from a caller-supplied inventory (built by the read-only sibling
  ``release_inventory.py``), performs the single M03 broker call and records
  the returned receipt in the emitted gate record as ``handoff_receipt``
  (together with its exact ``handoff_receipt_sha256``). A pre-patch release
  path that never calls the broker produces no receipt and therefore can
  never pass this gate.
* :func:`evaluate_release_gate` -- the pure verdict core. It re-checks that
  the declared inventory hash is exact, that the operator handoff carries the
  rollback runbook digest, and that the broker receipt answers the *current*
  request; it then emits a deterministic ``gate_sha256`` over a canonical
  JSON projection.

Fail-closed rules closing the two historical defects:

* "release passes when M03 broker receipt is missing" -- impossible: a missing
  receipt yields verdict ``FAIL`` with reason ``BROKER_RECEIPT_MISSING``.
* "stale broker digest is accepted by release gate" -- impossible: a receipt
  whose ``request_digest`` does not match the current broker request yields
  verdict ``FAIL`` with reason ``BROKER_DIGEST_STALE``.

Structural defects raise the typed :class:`ReleaseHandoffError` (stable
``reason``); semantic incompleteness returns a FAIL record with stable,
sorted reasons. Nothing here ever claims a GO or a qualification.

Boundaries: pure function of its inputs -- no network, no filesystem write, no
subprocess, no clock, no secrets; stdlib only, reusing ``release_inventory``'s
canonical JSON and SHA-256 helpers (REUSE over BUILD). DEV_CANDIDATE_ONLY:
local candidate evidence, not product/native/iPhone qualification.
"""
from __future__ import annotations

import re
from collections.abc import Mapping

import release_inventory as ri

SCHEMA = "jarvis.release_handoff_gate/1"
BROKER_NAME = "m03-ops-doc-broker"
DEFAULT_TASK_ID = "V27-M01-M03-RELEASE-HANDOFF"

VERDICT_PASS = "PASS"
VERDICT_FAIL = "FAIL"

# Structural refusals (typed ReleaseHandoffError).
REASON_INVALID_INVENTORY = "INVALID_INVENTORY"
REASON_INVALID_OPERATOR_HANDOFF = "INVALID_OPERATOR_HANDOFF"
REASON_INVALID_TASK_ID = "INVALID_TASK_ID"
REASON_INVALID_BROKER_REQUEST = "INVALID_BROKER_REQUEST"
REASON_BROKER_UNAVAILABLE = "BROKER_UNAVAILABLE"
REASON_BROKER_CALL_FAILED = "BROKER_CALL_FAILED"
REASON_BROKER_RESPONSE_INVALID = "BROKER_RESPONSE_INVALID"
REASON_BROKER_RECEIPT_INVALID = "BROKER_RECEIPT_INVALID"

# Verdict reasons (FAIL record, never raised).
REASON_INVENTORY_HASH_MISMATCH = "INVENTORY_HASH_MISMATCH"
REASON_ROLLBACK_RUNBOOK_MISSING = "ROLLBACK_RUNBOOK_MISSING"
REASON_ROLLBACK_RUNBOOK_INVALID = "ROLLBACK_RUNBOOK_INVALID"
REASON_BROKER_RECEIPT_MISSING = "BROKER_RECEIPT_MISSING"
REASON_BROKER_DIGEST_STALE = "BROKER_DIGEST_STALE"

_REQUIRED_INVENTORY_KEYS = ("schema", "source_version", "files", "inventory_sha256", "counts")
_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")


class ReleaseHandoffError(RuntimeError):
    """Typed refusal with a stable ``reason`` for a structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value) -> str:
    """Canonical JSON -- reused verbatim from the read-only release_inventory."""
    return ri.canonical(value)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- reused verbatim from the read-only release_inventory."""
    return ri.digest(data)


def _as_hex64(value) -> str | None:
    """Lowercased 64-hex digest for ``value``, or None when it is not one."""
    if isinstance(value, str) and _HEX64.match(value):
        return value.lower()
    return None


def _require_mapping(value, reason: str, detail: str):
    if not isinstance(value, Mapping):
        raise ReleaseHandoffError(reason, f"{detail}, got {type(value).__name__}")
    return value


def validate_inventory(inventory):
    """Structurally validate a release inventory (typed refusal otherwise).

    Requires the keys the read-only ``release_inventory`` builder emits and
    a well-formed declared ``inventory_sha256`` so the verdict core can
    recompute and compare the exact hash.
    """
    _require_mapping(inventory, REASON_INVALID_INVENTORY, "inventory must be a mapping")
    for key in _REQUIRED_INVENTORY_KEYS:
        if key not in inventory:
            raise ReleaseHandoffError(
                REASON_INVALID_INVENTORY, f"inventory is missing required key {key!r}"
            )
    if not isinstance(inventory["files"], (list, tuple)):
        raise ReleaseHandoffError(REASON_INVALID_INVENTORY, "inventory files must be a list")
    if not isinstance(inventory["counts"], Mapping):
        raise ReleaseHandoffError(REASON_INVALID_INVENTORY, "inventory counts must be a mapping")
    if _as_hex64(inventory["inventory_sha256"]) is None:
        raise ReleaseHandoffError(
            REASON_INVALID_INVENTORY, "inventory_sha256 must be a sha256 hex digest"
        )
    return inventory


def validate_operator_handoff(operator_handoff):
    """Structurally validate the operator handoff mapping."""
    _require_mapping(
        operator_handoff,
        REASON_INVALID_OPERATOR_HANDOFF,
        "operator handoff must be a mapping",
    )
    return operator_handoff


def validate_task_id(task_id) -> str:
    """Structurally validate the task id bound into the broker request."""
    if not isinstance(task_id, str) or not task_id.strip():
        raise ReleaseHandoffError(
            REASON_INVALID_TASK_ID, f"task_id must be a non-empty string, got {task_id!r}"
        )
    return task_id


def rollback_runbook_digest(operator_handoff):
    """The rollback runbook digest declared by ``operator_handoff`` (raw value).

    Accepts the flat ``rollback_runbook_digest`` key or the nested
    ``rollback_runbook: {"sha256": ...}`` shape; returns None when the handoff
    declares no rollback runbook at all.
    """
    validate_operator_handoff(operator_handoff)
    if "rollback_runbook_digest" in operator_handoff:
        return operator_handoff["rollback_runbook_digest"]
    runbook = operator_handoff.get("rollback_runbook")
    if isinstance(runbook, Mapping):
        return runbook.get("sha256")
    return None


def operator_handoff_sha256(operator_handoff) -> str:
    """Exact SHA-256 of the canonical JSON projection of the operator handoff."""
    validate_operator_handoff(operator_handoff)
    try:
        payload = canonical(operator_handoff)
    except (TypeError, ValueError) as exc:
        raise ReleaseHandoffError(
            REASON_INVALID_OPERATOR_HANDOFF,
            f"operator handoff is not canonical-JSON serializable: {exc}",
        ) from exc
    return digest(payload.encode("utf-8"))


def build_broker_request(inventory, operator_handoff, *, task_id: str = DEFAULT_TASK_ID) -> dict:
    """Build the exact M03 broker request for this release attempt.

    The request binds the inventory hash, the operator-handoff hash, the
    rollback runbook digest and the task id, so a receipt answering any older
    or different release attempt is detectably stale.
    """
    validate_inventory(inventory)
    validate_operator_handoff(operator_handoff)
    validate_task_id(task_id)
    return {
        "broker": BROKER_NAME,
        "task_id": task_id,
        "inventory_sha256": inventory["inventory_sha256"].lower(),
        "operator_handoff_sha256": operator_handoff_sha256(operator_handoff),
        "rollback_runbook_sha256": _as_hex64(rollback_runbook_digest(operator_handoff)),
    }


def broker_request_digest(request) -> str:
    """Exact digest a broker receipt must echo to count as fresh."""
    _require_mapping(request, REASON_INVALID_BROKER_REQUEST, "broker request must be a mapping")
    try:
        payload = canonical(request)
    except (TypeError, ValueError) as exc:
        raise ReleaseHandoffError(
            REASON_INVALID_BROKER_REQUEST,
            f"broker request is not canonical-JSON serializable: {exc}",
        ) from exc
    return digest(payload.encode("utf-8"))


def validate_broker_receipt(receipt, *, shape_reason: str = REASON_BROKER_RECEIPT_INVALID):
    """Structurally validate a broker receipt and return a plain-dict copy.

    ``shape_reason`` names the refusal used when the value is not a mapping
    at all (the broker *response* path reports ``BROKER_RESPONSE_INVALID``);
    field-level defects always report ``BROKER_RECEIPT_INVALID``.
    """
    _require_mapping(receipt, shape_reason, "broker receipt must be a mapping")
    if receipt.get("broker") != BROKER_NAME:
        raise ReleaseHandoffError(
            REASON_BROKER_RECEIPT_INVALID,
            f"receipt broker must be {BROKER_NAME!r}, got {receipt.get('broker')!r}",
        )
    receipt_id = receipt.get("receipt_id")
    if not isinstance(receipt_id, str) or not receipt_id.strip():
        raise ReleaseHandoffError(
            REASON_BROKER_RECEIPT_INVALID, "receipt_id must be a non-empty string"
        )
    if _as_hex64(receipt.get("request_digest")) is None:
        raise ReleaseHandoffError(
            REASON_BROKER_RECEIPT_INVALID, "request_digest must be a sha256 hex digest"
        )
    if "issued_at" in receipt:
        issued = receipt["issued_at"]
        if isinstance(issued, bool) or not isinstance(issued, (int, float)) or issued < 0:
            raise ReleaseHandoffError(
                REASON_BROKER_RECEIPT_INVALID, f"issued_at must be a non-negative number, got {issued!r}"
            )
    return dict(receipt)


def call_m03_broker(broker, request) -> dict:
    """Perform the single M03 broker call and validate its response.

    Raises a typed refusal when the broker is unavailable/unusable, when it
    raises, or when its response is not a structurally valid receipt.
    """
    if not callable(broker):
        raise ReleaseHandoffError(
            REASON_BROKER_UNAVAILABLE, f"M03 broker must be callable, got {type(broker).__name__}"
        )
    _require_mapping(request, REASON_INVALID_BROKER_REQUEST, "broker request must be a mapping")
    try:
        response = broker(dict(request))
    except ReleaseHandoffError:
        raise
    except Exception as exc:  # fail closed, never propagate a raw broker fault
        raise ReleaseHandoffError(
            REASON_BROKER_CALL_FAILED, f"M03 broker raised {type(exc).__name__}: {exc}"
        ) from exc
    return validate_broker_receipt(response, shape_reason=REASON_BROKER_RESPONSE_INVALID)


def gate_hash(record) -> str:
    """Exact deterministic hash over the canonical projection of a gate record."""
    projection = {key: value for key, value in record.items() if key != "gate_sha256"}
    return digest(canonical(projection).encode("utf-8"))


def evaluate_release_gate(inventory, operator_handoff, broker_receipt=None, *, task_id: str = DEFAULT_TASK_ID) -> dict:
    """Pure verdict core: bind inventory + operator handoff + broker receipt.

    Returns a deterministic record whose ``verdict`` is ``PASS`` only when the
    inventory hash is exact, the operator handoff declares a rollback runbook
    digest, and the broker receipt answers the *current* request. A missing
    receipt (``None``) fails closed with ``BROKER_RECEIPT_MISSING``; a receipt
    echoing an older or different request fails closed with
    ``BROKER_DIGEST_STALE``. Structurally invalid inputs raise the typed
    :class:`ReleaseHandoffError`.
    """
    validate_inventory(inventory)
    validate_operator_handoff(operator_handoff)
    validate_task_id(task_id)
    request = build_broker_request(inventory, operator_handoff, task_id=task_id)

    reasons: list[str] = []

    declared = inventory["inventory_sha256"].lower()
    recomputed = ri.inventory_hash(inventory)
    if recomputed != declared:
        reasons.append(REASON_INVENTORY_HASH_MISMATCH)

    raw_runbook = rollback_runbook_digest(operator_handoff)
    runbook = _as_hex64(raw_runbook)
    if raw_runbook is None:
        reasons.append(REASON_ROLLBACK_RUNBOOK_MISSING)
    elif runbook is None:
        reasons.append(REASON_ROLLBACK_RUNBOOK_INVALID)

    receipt = None
    if broker_receipt is None:
        reasons.append(REASON_BROKER_RECEIPT_MISSING)
    else:
        receipt = validate_broker_receipt(broker_receipt)
        if _as_hex64(receipt["request_digest"]) != broker_request_digest(request):
            reasons.append(REASON_BROKER_DIGEST_STALE)

    handoff = ri.build_handoff(inventory, task_id=task_id)

    reasons = sorted(set(reasons))
    record = {
        "schema": SCHEMA,
        "task_id": task_id,
        "role": "M01",
        "broker": BROKER_NAME,
        "request": request,
        "inventory_sha256": declared,
        "inventory_hash_recomputed": recomputed,
        "operator_handoff_sha256": request["operator_handoff_sha256"],
        "rollback_runbook_digest": runbook,
        "handoff": handoff,
        "handoff_receipt": receipt,
        "handoff_receipt_sha256": digest(canonical(receipt).encode("utf-8")) if receipt else None,
        "verdict": VERDICT_PASS if not reasons else VERDICT_FAIL,
        "passed": not reasons,
        "reasons": reasons,
        "grant_usd": 0,
        "product_qualified": False,
        "qualified": False,
        "go": False,
        "scope_state": "DEV_CANDIDATE_ONLY_NOT_QUALIFIED",
    }
    record["gate_sha256"] = gate_hash(record)
    return record


def run_release(inventory, operator_handoff, *, broker, task_id: str = DEFAULT_TASK_ID) -> dict:
    """Release path: call the M03 broker once and record the handoff receipt.

    This is the binding the pre-patch release path lacked: without a callable
    M03 broker no request is built, no receipt exists and the emitted record
    can only fail (:class:`ReleaseHandoffError` ``BROKER_UNAVAILABLE``).
    """
    request = build_broker_request(inventory, operator_handoff, task_id=task_id)
    receipt = call_m03_broker(broker, request)
    return evaluate_release_gate(inventory, operator_handoff, receipt, task_id=task_id)


__all__ = [
    "SCHEMA",
    "BROKER_NAME",
    "DEFAULT_TASK_ID",
    "VERDICT_PASS",
    "VERDICT_FAIL",
    "REASON_INVALID_INVENTORY",
    "REASON_INVALID_OPERATOR_HANDOFF",
    "REASON_INVALID_TASK_ID",
    "REASON_INVALID_BROKER_REQUEST",
    "REASON_BROKER_UNAVAILABLE",
    "REASON_BROKER_CALL_FAILED",
    "REASON_BROKER_RESPONSE_INVALID",
    "REASON_BROKER_RECEIPT_INVALID",
    "REASON_INVENTORY_HASH_MISMATCH",
    "REASON_ROLLBACK_RUNBOOK_MISSING",
    "REASON_ROLLBACK_RUNBOOK_INVALID",
    "REASON_BROKER_RECEIPT_MISSING",
    "REASON_BROKER_DIGEST_STALE",
    "ReleaseHandoffError",
    "canonical",
    "digest",
    "validate_inventory",
    "validate_operator_handoff",
    "validate_task_id",
    "rollback_runbook_digest",
    "operator_handoff_sha256",
    "build_broker_request",
    "broker_request_digest",
    "validate_broker_receipt",
    "call_m03_broker",
    "gate_hash",
    "evaluate_release_gate",
    "run_release",
]
