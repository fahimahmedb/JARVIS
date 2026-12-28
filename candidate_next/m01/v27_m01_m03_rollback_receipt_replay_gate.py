"""M03 abstention receipt replay gate for M01 rollback scenarios."""
from __future__ import annotations
import hashlib, json, re
from typing import Any, Mapping, Sequence

SCHEMA = "v27.m01.m03.rollback_receipt_replay_gate.v3"
REASON_MISSING_RECEIPT = "MISSING_RECEIPT"
REASON_STALE_EPOCH = "STALE_EPOCH"
REASON_DIGEST_MISMATCH = "DIGEST_MISMATCH"
REASON_INVENTORY_BIND = "INVENTORY_BIND_FAIL"
REASON_MISSING_BIND = "MISSING_BIND_SHA256"
REASON_MISSING_INVENTORY = "MISSING_INVENTORY_SHA256"
REASON_MALFORMED_EPOCH = "MALFORMED_EPOCH"
REASON_INVALID_INVENTORY_SHA = "INVALID_INVENTORY_SHA256"
REASON_INVALID_ROLLBACK_EPOCH = "INVALID_ROLLBACK_EPOCH"
VERDICT_ALLOW = "ALLOW"
VERDICT_DENY = "DENY"
SOURCE_REFS = ("PRODUCT:F02",)
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt_digest(receipt: Mapping) -> str:
    return _sha256(_canonical(dict(receipt)).encode("utf-8"))


def _content_digest(receipt: Mapping) -> str:
    content = {k: v for k, v in receipt.items() if k != "bind_sha256"}
    return _sha256(_canonical(content).encode("utf-8"))


def _validate_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool) or not isinstance(val, int):
        return None
    return val


def _validate_hex(val: Any) -> str | None:
    if not isinstance(val, str) or not _HEX64.match(val):
        return None
    return val


def _compute_bind(content_digest: str, inventory_sha256: str) -> str:
    return _sha256(f"{content_digest}:{inventory_sha256}".encode("utf-8"))


def make_receipt(epoch: int, inventory_sha256: str, **extra: Any) -> dict:
    r: dict[str, Any] = {"epoch": epoch, "inventory_sha256": inventory_sha256}
    r.update(extra)
    r["bind_sha256"] = _compute_bind(_content_digest(r), inventory_sha256)
    return r


def _validate_candidate(receipt: Mapping, inv_sha: str, epoch: int) -> list[str]:
    reasons: list[str] = []
    r_inv = receipt.get("inventory_sha256")
    if r_inv is None:
        reasons.append(REASON_MISSING_INVENTORY)
    elif r_inv != inv_sha:
        reasons.append(REASON_DIGEST_MISMATCH)
    r_ep = _validate_int(receipt.get("epoch"))
    if r_ep is None:
        reasons.append(REASON_MALFORMED_EPOCH)
    elif r_ep < epoch:
        reasons.append(REASON_STALE_EPOCH)
    r_bind = receipt.get("bind_sha256")
    if r_bind is None:
        reasons.append(REASON_MISSING_BIND)
    elif r_inv is not None:
        if r_bind != _compute_bind(_content_digest(receipt), r_inv):
            reasons.append(REASON_INVENTORY_BIND)
    return reasons


def bind_replay_gate(receipt: Mapping | None, inventory_sha256: str, rollback_epoch: int) -> dict:
    reasons: list[str] = []
    if _validate_hex(inventory_sha256) is None:
        reasons.append(REASON_INVALID_INVENTORY_SHA)
    if _validate_int(rollback_epoch) is None or rollback_epoch < 0:
        reasons.append(REASON_INVALID_ROLLBACK_EPOCH)
    if receipt is None:
        reasons.append(REASON_MISSING_RECEIPT)
        return _deny(reasons, inventory_sha256, None)
    reasons.extend(_validate_candidate(receipt, inventory_sha256, rollback_epoch))
    verdict = VERDICT_DENY if reasons else VERDICT_ALLOW
    result: dict[str, Any] = {"schema": SCHEMA, "verdict": verdict, "reasons": reasons,
        "cockpit_projection": verdict == VERDICT_ALLOW, "receipt_sha256": receipt_digest(receipt),
        "inventory_sha256": inventory_sha256, "source_refs": list(SOURCE_REFS)}
    if receipt.get("bind_sha256") is not None:
        result["bind_sha256"] = receipt["bind_sha256"]
    return result


def _deny(reasons: list[str], inv: str, rsha: str | None) -> dict:
    return {"schema": SCHEMA, "verdict": VERDICT_DENY, "reasons": reasons,
        "cockpit_projection": False, "receipt_sha256": rsha,
        "inventory_sha256": inv, "source_refs": list(SOURCE_REFS)}


def replay_after_rollback(receipts: Sequence[Mapping] | None, inventory_sha256: str, rollback_epoch: int) -> dict:
    inv_ok = _validate_hex(inventory_sha256) is not None
    ep_ok = _validate_int(rollback_epoch) is not None and rollback_epoch >= 0
    if not inv_ok or not ep_ok:
        base: list[str] = []
        if not inv_ok: base.append(REASON_INVALID_INVENTORY_SHA)
        if not ep_ok: base.append(REASON_INVALID_ROLLBACK_EPOCH)
        return _deny(base, inventory_sha256 if isinstance(inventory_sha256, str) else "", None)
    if not receipts:
        return _deny([REASON_MISSING_RECEIPT], inventory_sha256, None)
    best: tuple[int, Mapping] | None = None
    all_reasons: list[str] = []
    for r in receipts:
        rr = _validate_candidate(r, inventory_sha256, rollback_epoch)
        ep = _validate_int(r.get("epoch"))
        if not rr and ep is not None:
            if best is None or ep > best[0]: best = (ep, r)
        else:
            all_reasons.extend(rr)
    if best is not None:
        return bind_replay_gate(best[1], inventory_sha256, rollback_epoch)
    return _deny(list(dict.fromkeys(all_reasons)), inventory_sha256, None)


def project_after_rollback(inventory: Mapping, receipts: Sequence[Mapping] | None, rollback_epoch: int) -> dict:
    inv_sha = inventory.get("inventory_sha256", "")
    return replay_after_rollback(receipts, inv_sha, rollback_epoch)


def gate_hook(inventory: Mapping, receipts: Sequence[Mapping] | None, rollback_epoch: int) -> bool:
    """Boolean gate for release_inventory callers: True = projection allowed."""
    return project_after_rollback(inventory, receipts, rollback_epoch)["cockpit_projection"]
