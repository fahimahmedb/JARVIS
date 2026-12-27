"""M03 Partial Tool Failure Abstention Gate (v27).

Detects partial tool dispatch failures, emits abstention receipts, quarantines
unrecovered effects, and provides cockpit projection. Idempotent on replay.
"""
import hashlib
import json
from typing import Any, Mapping, Optional


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class GateRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


SCHEMA = "m03/abstention-gate-v27"
REASON_SCHEMA_INVALID = "SCHEMA_INVALID"
REASON_PARTIAL_FAILURE = "PARTIAL_TOOL_FAILURE"
REASON_UNROLLBACK = "UNROLLBACK_PARTIAL_EFFECT"
REASON_REPLAY_CONFLICT = "REPLAY_PAYLOAD_CONFLICT"
REASON_TRUNCATED = "TRUNCATED_RECEIPT"
REASON_INCONSISTENT = "TOOL_CALLS_RESULTS_INCONSISTENT"
REASON_ROLLBACK_MISMATCH = "ROLLBACK_MISMATCH"

REQUIRED_TURN_FIELDS = frozenset({"turn_id", "tool_calls", "tool_results"})
SUCCESS_STATUS = frozenset({"ok"})


def _validate_turn(turn: Mapping) -> str:
    if not isinstance(turn, Mapping):
        raise GateRefusal(REASON_SCHEMA_INVALID, "turn must be a mapping")
    missing = REQUIRED_TURN_FIELDS - set(turn.keys())
    if missing:
        raise GateRefusal(REASON_SCHEMA_INVALID, f"missing fields: {sorted(missing)}")
    if not isinstance(turn["turn_id"], str) or not turn["turn_id"]:
        raise GateRefusal(REASON_SCHEMA_INVALID, "turn_id must be non-empty string")
    if not isinstance(turn["tool_calls"], list) or not isinstance(turn["tool_results"], list):
        raise GateRefusal(REASON_SCHEMA_INVALID, "tool_calls and tool_results must be lists")
    if len(turn["tool_results"]) == 0 and len(turn["tool_calls"]) > 0:
        raise GateRefusal(REASON_TRUNCATED, "tool_results empty but tool_calls present")
    if len(turn["tool_results"]) != len(turn["tool_calls"]):
        raise GateRefusal(REASON_INCONSISTENT,
                          f"tool_calls({len(turn['tool_calls'])}) != tool_results({len(turn['tool_results'])})")
    called_ids = set()
    for c in turn["tool_calls"]:
        if isinstance(c, Mapping):
            called_ids.add(c.get("tool_id"))
        elif isinstance(c, str):
            called_ids.add(c)
    for r in turn["tool_results"]:
        if isinstance(r, Mapping):
            rid = r.get("tool_id")
            if rid not in called_ids:
                raise GateRefusal(REASON_INCONSISTENT, f"result tool_id {rid!r} not in called set")
    return turn["turn_id"]


def _classify_tools(tool_results: list) -> tuple:
    succeeded = [r for r in tool_results if isinstance(r, Mapping) and r.get("status") in SUCCESS_STATUS]
    failed = [r for r in tool_results if not (isinstance(r, Mapping) and r.get("status") in SUCCESS_STATUS)]
    return succeeded, failed


def gate(turn: Mapping, *, rollback_receipts: Optional[Mapping] = None,
         replay_ledger: Optional[dict] = None) -> dict:
    ledger = replay_ledger if replay_ledger is not None else {}
    turn_id = _validate_turn(turn)
    payload_digest = _sha256(_canonical(dict(turn)))

    if turn_id in ledger:
        prior_digest = ledger[turn_id]["payload_digest"]
        if prior_digest != payload_digest:
            refusal = {"turn_id": turn_id, "status": "REFUSED",
                       "receipt_sha256": _sha256("refused:" + turn_id + ":" + payload_digest),
                       "quarantined": True,
                       "detail": f"{REASON_REPLAY_CONFLICT}: payload differs for turn_id={turn_id}"}
            return refusal
        return ledger[turn_id]["receipt"]

    succeeded, failed = _classify_tools(turn["tool_results"])
    rollback = rollback_receipts or {}
    rolled_back_ids = set(rollback.get(turn_id, []))

    failed_tool_ids = set()
    for r in failed:
        if isinstance(r, Mapping):
            failed_tool_ids.add(r.get("tool_id"))
        elif isinstance(r, str):
            failed_tool_ids.add(r)
    invalid_rollbacks = rolled_back_ids - failed_tool_ids
    if invalid_rollbacks:
        raise GateRefusal(REASON_ROLLBACK_MISMATCH,
                          f"rollback references non-failed tool_ids: {sorted(invalid_rollbacks)}")

    unrecovered = [r for r in failed if (isinstance(r, Mapping) and r.get("tool_id") not in rolled_back_ids)
                   or (isinstance(r, str) and r not in rolled_back_ids)]
    quarantined = len(unrecovered) > 0
    status = "ABSTAIN" if failed else "PASS"
    detail = f"{REASON_PARTIAL_FAILURE}: {len(failed)} of {len(turn['tool_results'])} tools failed"
    if quarantined:
        detail += f"; {len(unrecovered)} without rollback -> QUARANTINED"
    elif failed:
        detail += "; all recovered via rollback"

    prefix = "pass" if status == "PASS" else "abstain"
    receipt = {"turn_id": turn_id, "status": status,
               "receipt_sha256": _sha256(f"{prefix}:{payload_digest}"),
               "quarantined": quarantined, "detail": detail}
    ledger[turn_id] = {"payload_digest": payload_digest, "receipt": receipt}
    return receipt


def project_to_cockpit(receipt: dict) -> dict:
    """Project a gate receipt into cockpit-compatible format."""
    return {"turn_id": receipt["turn_id"], "status": receipt["status"],
            "quarantined": receipt["quarantined"], "receipt_sha256": receipt["receipt_sha256"],
            "detail": receipt["detail"], "schema": SCHEMA}


def can_project_to_inventory(receipt: dict) -> bool:
    """Return True only if receipt qualifies for inventory projection (PASS, not quarantined)."""
    return receipt["status"] == "PASS" and not receipt["quarantined"]
