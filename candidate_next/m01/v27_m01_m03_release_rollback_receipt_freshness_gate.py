"""M01 release caller gating M03 rollback receipt replay on M02 context freshness."""
import hashlib
from typing import Any, Optional

SCHEMA = "v27_m01_m03_release_rollback_receipt_freshness_gate"
VERDICT_ALLOW = "allow"
VERDICT_DENY = "deny"
STATUS_SYNTHESIZED = "synthesized"
STATUS_BLOCKED = "blocked"
REASON_STALE_CONTEXT_FRESHNESS = "stale_context_freshness"
REASON_MISSING_FRESHNESS_REPORT = "missing_freshness_report"
REASON_MISSING_RECEIPT = "missing_receipt"
REASON_STALE_EPOCH = "stale_epoch"
REASON_DIGEST_MISMATCH = "digest_mismatch"
REASON_INVALID_INVENTORY_SHA = "invalid_inventory_sha"
REASON_INVALID_ROLLBACK_EPOCH = "invalid_rollback_epoch"
REASON_MALFORMED_EPOCH = "malformed_epoch"
REASON_INVENTORY_BIND = "inventory_bind_mismatch"


def _is_valid_sha(s: Any) -> bool:
    return (
        isinstance(s, str)
        and len(s) == 64
        and all(c in "0123456789abcdef" for c in s)
    )


def _validate_epoch(e: Any) -> list:
    if isinstance(e, bool):
        return [REASON_INVALID_ROLLBACK_EPOCH]
    if not isinstance(e, int) or e < 0:
        return [REASON_INVALID_ROLLBACK_EPOCH]
    return []


def _validate_receipt(r: Any, inv: str) -> list:
    if r is None or not isinstance(r, dict):
        return [REASON_MISSING_RECEIPT]
    reasons = []
    ep = r.get("epoch")
    if isinstance(ep, bool) or not isinstance(ep, int) or ep < 0:
        reasons.append(REASON_MALFORMED_EPOCH)
    if r.get("inventory_sha256") != inv:
        reasons.append(REASON_DIGEST_MISMATCH)
    if r.get("bind_sha256") != hashlib.sha256(inv.encode()).hexdigest():
        reasons.append(REASON_INVENTORY_BIND)
    return reasons


def freshness_gate(freshness_report: Any) -> dict:
    if freshness_report is None or not isinstance(freshness_report, dict):
        return {"fresh": False, "reasons": [REASON_MISSING_FRESHNESS_REPORT]}
    if freshness_report.get("status") != STATUS_SYNTHESIZED:
        return {"fresh": False, "reasons": [REASON_STALE_CONTEXT_FRESHNESS]}
    if freshness_report.get("blocking_gates"):
        return {"fresh": False, "reasons": [REASON_STALE_CONTEXT_FRESHNESS]}
    return {"fresh": True, "reasons": []}


def compute_regression_delta(receipt_epoch: int, current_epoch: int) -> int:
    return receipt_epoch - current_epoch


def gate_release(
    receipts: Optional[list],
    inventory_sha: str,
    epoch: int,
    freshness_report: Any,
) -> dict:
    reasons = []
    fg = freshness_gate(freshness_report)
    if not fg["fresh"]:
        reasons.extend(fg["reasons"])
    reasons.extend(_validate_epoch(epoch))
    if not _is_valid_sha(inventory_sha):
        reasons.append(REASON_INVALID_INVENTORY_SHA)

    valid_receipts = []
    receipt_errors = set()
    if receipts is None or not isinstance(receipts, (list, tuple)):
        reasons.append(REASON_MISSING_RECEIPT)
    elif len(receipts) == 0:
        reasons.append(REASON_MISSING_RECEIPT)
    else:
        for r in receipts:
            errs = _validate_receipt(r, inventory_sha)
            if errs:
                receipt_errors.update(errs)
            else:
                valid_receipts.append(r)
        if not valid_receipts:
            reasons.extend(sorted(receipt_errors) or [REASON_MISSING_RECEIPT])
        else:
            passing = [r for r in valid_receipts if r["epoch"] >= epoch]
            if not passing:
                reasons.append(REASON_STALE_EPOCH)
            else:
                valid_receipts = passing

    if reasons:
        return {
            "verdict": VERDICT_DENY,
            "cockpit_projection": False,
            "reasons": sorted(set(reasons)),
            "regression_delta": None,
            "schema": SCHEMA,
        }

    best = max(valid_receipts, key=lambda r: r["epoch"])
    delta = compute_regression_delta(best["epoch"], epoch)
    return {
        "verdict": VERDICT_ALLOW,
        "cockpit_projection": True,
        "reasons": [],
        "regression_delta": delta,
        "schema": SCHEMA,
    }


def gate_hook(
    inventory: dict,
    receipts: Optional[list],
    epoch: int,
    freshness_report: Any,
) -> bool:
    if not isinstance(inventory, dict):
        return False
    inv_sha = inventory.get("inventory_sha256", "")
    result = gate_release(receipts, inv_sha, epoch, freshness_report)
    return result["verdict"] == VERDICT_ALLOW
