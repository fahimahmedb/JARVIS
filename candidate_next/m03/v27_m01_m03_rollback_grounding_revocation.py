"""M01 rollback must revoke M02 grounding before an M03 scoped tool resume.

Modelled caller sequence (mirrors what ``deploy/conversation/chat.py`` does at
its resume/reconcile boundary once wired to the candidate modules):

1. The caller runs the scoped tool release manifest through
   ``candidate_next/m01/release_inventory.py`` and obtains an exact
   ``inventory_sha256`` binding (source + hash + version, canonical JSON +
   SHA-256, :func:`inventory_binding_sha256` recomputes the very same
   projection that ``release_inventory.inventory_payload`` / ``inventory_hash``
   compute).
2. The caller hands the scoped tool result, the M01 rollback receipt (when a
   rollback happened) and that inventory binding to
   :func:`resume_scoped_tool_result` / :func:`resume_from_inventory`.
3. Only ``verdict == ALLOW`` authorises the replay of the scoped tool call.
   Every denial happens *before* replay: the ``execute`` callable is never
   invoked, and no receipt claiming success is ever emitted.

Revocation semantics:

* ``rollback_epoch == 0`` with no receipt is the pre-rollback state: valid M02
  grounding resumes (the regression preserves pre-rollback resume).
* ``rollback_epoch > 0`` requires a matching M01 rollback receipt. A receipt
  is accepted only when its ``kind``/``role`` are the M01 rollback receipt,
  its ``epoch`` equals the caller's ``rollback_epoch``, its ``scope_id``
  equals the scoped tool result's scope, its ``inventory_sha256`` equals the
  caller's inventory binding and its ``bind_sha256`` recomputes exactly --
  the same canonical bind scheme as
  ``candidate_next/m01/v27_m01_m03_rollback_receipt_replay_gate.py``
  (``sha256(f"{content_digest}:{inventory_sha256}")``). A missing, malformed,
  mismatched or post-hoc tampered receipt **fails closed**.
* Grounding provenance whose ``epoch`` is ``<= receipt's
  revoked_grounding_epoch`` was produced before (or up to) the rollback: it
  is stale and can never be reused by M03. The gate emits a *revocation
  receipt* (``success: False``) and blocks replay. Grounding at
  ``revoked_grounding_epoch + 1`` and above is fresh and may resume.
* Malformed scoped results, missing/invalid M02 grounding, missing
  ``source_refs`` and invalid inventory bindings all fail closed as well.

DEV candidate only: pure stdlib, no network, no filesystem, no process
effects, no production mutation, no secret, no product/native qualification.
Refs: PRODUCT:F02 (conversation/scoped tool integrity), PRODUCT:F03.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any, Callable

SCHEMA = "v27.m01.m03.rollback_grounding_revocation.v1"
ROLLBACK_RECEIPT_SCHEMA = "jarvis.m01.rollback_receipt/1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F03")

VERDICT_ALLOW = "ALLOW"
VERDICT_DENY = "DENY"

SIDE_EFFECT_PERMITTED = "PERMITTED"
SIDE_EFFECT_BLOCKED = "BLOCKED"

KIND_ROLLBACK_RECEIPT = "m01_rollback_receipt"
KIND_RESUME_AUTHORIZATION = "m03_resume_authorization"
KIND_GROUNDING_REVOCATION = "m03_grounding_revocation"
KIND_FAIL_CLOSED = "m03_resume_fail_closed"

STATUS_ACCEPTED = "ACCEPTED"
STATUS_REVOKED = "REVOKED"
STATUS_FAIL_CLOSED = "FAIL_CLOSED"

# Stable refusal reasons.
REASON_INVALID_INVENTORY_SHA256 = "INVALID_INVENTORY_SHA256"
REASON_INVENTORY_BINDING_MISMATCH = "INVENTORY_BINDING_MISMATCH"
REASON_INVALID_ROLLBACK_EPOCH = "INVALID_ROLLBACK_EPOCH"
REASON_INVALID_SCOPED_RESULT = "INVALID_SCOPED_RESULT"
REASON_MISSING_GROUNDING = "MISSING_GROUNDING"
REASON_INVALID_GROUNDING = "INVALID_GROUNDING"
REASON_MISSING_SOURCE_REFS = "MISSING_SOURCE_REFS"
REASON_MISSING_ROLLBACK_RECEIPT = "MISSING_ROLLBACK_RECEIPT"
REASON_UNEXPECTED_ROLLBACK_RECEIPT = "UNEXPECTED_ROLLBACK_RECEIPT"
REASON_INVALID_ROLLBACK_RECEIPT = "INVALID_ROLLBACK_RECEIPT"
REASON_ROLLBACK_EPOCH_MISMATCH = "ROLLBACK_EPOCH_MISMATCH"
REASON_SCOPE_MISMATCH = "SCOPE_MISMATCH"
REASON_INVENTORY_SHA_MISMATCH = "INVENTORY_SHA_MISMATCH"
REASON_MISSING_BIND = "MISSING_BIND"
REASON_BIND_MISMATCH = "BIND_MISMATCH"
REASON_STALE_GROUNDING_PROVENANCE = "STALE_GROUNDING_PROVENANCE"

REASON_VALUES = (
    REASON_INVALID_INVENTORY_SHA256,
    REASON_INVENTORY_BINDING_MISMATCH,
    REASON_INVALID_ROLLBACK_EPOCH,
    REASON_INVALID_SCOPED_RESULT,
    REASON_MISSING_GROUNDING,
    REASON_INVALID_GROUNDING,
    REASON_MISSING_SOURCE_REFS,
    REASON_MISSING_ROLLBACK_RECEIPT,
    REASON_UNEXPECTED_ROLLBACK_RECEIPT,
    REASON_INVALID_ROLLBACK_RECEIPT,
    REASON_ROLLBACK_EPOCH_MISMATCH,
    REASON_SCOPE_MISMATCH,
    REASON_INVENTORY_SHA_MISMATCH,
    REASON_MISSING_BIND,
    REASON_BIND_MISMATCH,
    REASON_STALE_GROUNDING_PROVENANCE,
)

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class GroundingRefusal(RuntimeError):
    """Typed refusal with a stable ``reason`` (raised by receipt construction)."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


# ------------------------------------------------------------- primitives --

def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def receipt_content_digest(receipt: Mapping) -> str:
    """Digest of everything but ``bind_sha256`` (the bound content)."""
    content = {k: v for k, v in receipt.items() if k != "bind_sha256"}
    return digest(canonical(content).encode("utf-8"))


def compute_bind(content_digest: str, inventory_sha256: str) -> str:
    """The M01 canonical bind: sha256(f"{content_digest}:{inventory_sha256}")."""
    return digest(f"{content_digest}:{inventory_sha256}".encode("utf-8"))


def inventory_binding_sha256(inventory: Mapping) -> str:
    """Recompute ``release_inventory.inventory_hash`` over its exact payload.

    Same projection as ``release_inventory.inventory_payload``:
    ``{"schema", "source_version", "files"}`` canonicalised then hashed.
    Raises ``KeyError``/``TypeError`` for an inventory missing those keys.
    """
    payload = {
        "schema": inventory["schema"],
        "source_version": inventory["source_version"],
        "files": list(inventory["files"]),
    }
    return digest(canonical(payload).encode("utf-8"))


def _hex64(value: Any) -> str | None:
    if isinstance(value, str) and _HEX64.match(value):
        return value
    return None


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _safe_digest(value: Any) -> str:
    try:
        return digest(canonical(value).encode("utf-8"))
    except (TypeError, ValueError):
        return ""


# ------------------------------------------------------- M01 rollback side --

def make_rollback_receipt(
    *,
    epoch: int,
    inventory_sha256: str,
    scope_id: str,
    revoked_grounding_epoch: int,
    task_id: str = "B29-M01-ROLLBACK-CANDIDATE",
) -> dict:
    """Build the M01 rollback receipt revoking M02 grounding up to an epoch.

    ``epoch >= 1`` is the rollback epoch the M03 caller must present,
    ``revoked_grounding_epoch`` is the highest M02 grounding epoch the rollback
    withdrew, and the receipt is bound to the exact ``inventory_sha256`` of
    the release inventory running through
    ``candidate_next/m01/release_inventory.py``.

    Raises :class:`GroundingRefusal` on any malformed argument (construction
    refuses to mint a receipt the gate could not verify).
    """
    if not _is_int(epoch) or epoch < 1:
        raise GroundingRefusal(
            REASON_INVALID_ROLLBACK_EPOCH, f"rollback epoch must be an int >= 1, got {epoch!r}"
        )
    if _hex64(inventory_sha256) is None:
        raise GroundingRefusal(
            REASON_INVALID_INVENTORY_SHA256,
            f"inventory_sha256 must be a lowercase sha256 hex digest, got {inventory_sha256!r}",
        )
    if not isinstance(scope_id, str) or scope_id == "":
        raise GroundingRefusal(
            REASON_SCOPE_MISMATCH, f"scope_id must be a non-empty string, got {scope_id!r}"
        )
    if not _is_int(revoked_grounding_epoch) or revoked_grounding_epoch < 0:
        raise GroundingRefusal(
            REASON_STALE_GROUNDING_PROVENANCE,
            f"revoked_grounding_epoch must be an int >= 0, got {revoked_grounding_epoch!r}",
        )
    if not isinstance(task_id, str) or task_id == "":
        raise GroundingRefusal(
            REASON_INVALID_ROLLBACK_RECEIPT, f"task_id must be a non-empty string, got {task_id!r}"
        )
    receipt: dict[str, Any] = {
        "schema": ROLLBACK_RECEIPT_SCHEMA,
        "kind": KIND_ROLLBACK_RECEIPT,
        "role": "M01",
        "task_id": task_id,
        "scope_id": scope_id,
        "epoch": epoch,
        "revoked_grounding_epoch": revoked_grounding_epoch,
        "inventory_sha256": inventory_sha256,
    }
    receipt["bind_sha256"] = compute_bind(
        receipt_content_digest(receipt), inventory_sha256
    )
    return receipt


def validate_rollback_receipt(
    receipt: Any,
    *,
    rollback_epoch: int,
    scope_id: Any,
    inventory_sha256: str,
) -> list[str]:
    """Validate a rollback receipt for this resume; empty list = admissible."""
    if not isinstance(receipt, Mapping):
        return [REASON_INVALID_ROLLBACK_RECEIPT]
    reasons: list[str] = []
    if receipt.get("kind") != KIND_ROLLBACK_RECEIPT or receipt.get("role") != "M01":
        reasons.append(REASON_INVALID_ROLLBACK_RECEIPT)
    epoch = receipt.get("epoch")
    if not _is_int(epoch) or epoch < 1:
        reasons.append(REASON_INVALID_ROLLBACK_RECEIPT)
    elif epoch != rollback_epoch:
        reasons.append(REASON_ROLLBACK_EPOCH_MISMATCH)
    if receipt.get("scope_id") != scope_id:
        reasons.append(REASON_SCOPE_MISMATCH)
    r_inv = receipt.get("inventory_sha256")
    if _hex64(r_inv) is None:
        reasons.append(REASON_INVALID_ROLLBACK_RECEIPT)
    elif r_inv != inventory_sha256:
        reasons.append(REASON_INVENTORY_SHA_MISMATCH)
    revoked = receipt.get("revoked_grounding_epoch")
    if not _is_int(revoked) or revoked < 0:
        reasons.append(REASON_INVALID_ROLLBACK_RECEIPT)
    bind = receipt.get("bind_sha256")
    if not isinstance(bind, str):
        reasons.append(REASON_MISSING_BIND)
    elif _hex64(bind) is None or bind != compute_bind(
        receipt_content_digest(receipt), inventory_sha256
    ):
        reasons.append(REASON_BIND_MISMATCH)
    return reasons


# ------------------------------------------------------- emitted receipts ---

def _fail_closed_receipt(
    reasons: list[str], scope_id: Any, inventory_sha256: Any, rollback_epoch: Any
) -> dict:
    """Denial receipt for a missing/mismatched rollback or malformed input.

    Never a success receipt: ``success`` is ``False`` and the status is
    ``FAIL_CLOSED``.
    """
    return {
        "kind": KIND_FAIL_CLOSED,
        "status": STATUS_FAIL_CLOSED,
        "success": False,
        "reasons": list(reasons),
        "scope_id": scope_id,
        "inventory_sha256": inventory_sha256,
        "rollback_epoch": rollback_epoch,
    }


def _revocation_receipt(
    scope_id: Any,
    inventory_sha256: Any,
    rollback_epoch: Any,
    grounding_epoch: int,
    revoked_grounding_epoch: int,
    grounding_sha256: str,
) -> dict:
    """Revocation receipt: the M01 rollback withdrew this M02 grounding."""
    return {
        "kind": KIND_GROUNDING_REVOCATION,
        "status": STATUS_REVOKED,
        "success": False,
        "reason": REASON_STALE_GROUNDING_PROVENANCE,
        "m02_grounding_revoked": True,
        "scope_id": scope_id,
        "inventory_sha256": inventory_sha256,
        "rollback_epoch": rollback_epoch,
        "grounding_epoch": grounding_epoch,
        "revoked_grounding_epoch": revoked_grounding_epoch,
        "grounding_sha256": grounding_sha256,
    }


def _authorization_receipt(
    scope_id: Any,
    inventory_sha256: str,
    rollback_epoch: int,
    grounding_epoch: int,
    grounding_sha256: str,
) -> dict:
    """The only receipt carrying ``success: True``; bound to the inventory."""
    receipt: dict[str, Any] = {
        "kind": KIND_RESUME_AUTHORIZATION,
        "status": STATUS_ACCEPTED,
        "success": True,
        "scope_id": scope_id,
        "inventory_sha256": inventory_sha256,
        "rollback_epoch": rollback_epoch,
        "grounding_epoch": grounding_epoch,
        "grounding_sha256": grounding_sha256,
    }
    receipt["bind_sha256"] = compute_bind(
        receipt_content_digest(receipt), inventory_sha256
    )
    return receipt


# -------------------------------------------------------------- M03 resume --

def _resume(
    scoped_result: Any,
    rollback_receipt: Any,
    *,
    rollback_epoch: Any,
    inventory_sha256: Any,
    execute: Callable[[Any], Any] | None = None,
    inventory_problem: str | None = None,
) -> dict:
    reasons: list[str] = []

    inv_is_valid = _hex64(inventory_sha256) is not None
    if inventory_problem is not None:
        reasons.append(inventory_problem)
    elif not inv_is_valid:
        reasons.append(REASON_INVALID_INVENTORY_SHA256)
    inv_admissible = inv_is_valid and inventory_problem is None

    epoch_ok = _is_int(rollback_epoch) and rollback_epoch >= 0
    if not epoch_ok:
        reasons.append(REASON_INVALID_ROLLBACK_EPOCH)

    scope_id: Any = None
    grounding: Any = None
    grounding_epoch: int | None = None
    grounding_sha = ""
    if not isinstance(scoped_result, Mapping):
        reasons.append(REASON_INVALID_SCOPED_RESULT)
    else:
        scope_id = scoped_result.get("scope_id")
        if not isinstance(scope_id, str) or scope_id == "":
            reasons.append(REASON_INVALID_SCOPED_RESULT)
        grounding = scoped_result.get("grounding")
        if grounding is None:
            reasons.append(REASON_MISSING_GROUNDING)
        elif not isinstance(grounding, Mapping):
            reasons.append(REASON_INVALID_GROUNDING)
        else:
            ge = grounding.get("epoch")
            if not _is_int(ge) or ge < 0:
                reasons.append(REASON_INVALID_GROUNDING)
            else:
                grounding_epoch = ge
            refs = grounding.get("source_refs")
            if not isinstance(refs, (list, tuple)) or len(refs) == 0:
                reasons.append(REASON_MISSING_SOURCE_REFS)
            grounding_sha = _safe_digest(dict(grounding))

    # --- rollback receipt handling (fail closed on absence/mismatch) ---
    receipt_reasons: list[str] = []
    revoked: Any = None
    if epoch_ok and rollback_epoch > 0:
        if rollback_receipt is None:
            receipt_reasons.append(REASON_MISSING_ROLLBACK_RECEIPT)
        elif not isinstance(rollback_receipt, Mapping):
            receipt_reasons.append(REASON_INVALID_ROLLBACK_RECEIPT)
        elif not inv_admissible:
            # The inventory binding is already refused; a bind check against an
            # inadmissible inventory cannot legitimise anything, so the receipt
            # is not trusted further (the gate is already failing closed).
            pass
        else:
            receipt_reasons.extend(
                validate_rollback_receipt(
                    rollback_receipt,
                    rollback_epoch=rollback_epoch,
                    scope_id=scope_id,
                    inventory_sha256=inventory_sha256,
                )
            )
    elif epoch_ok and rollback_epoch == 0 and rollback_receipt is not None:
        receipt_reasons.append(REASON_UNEXPECTED_ROLLBACK_RECEIPT)
    reasons.extend(receipt_reasons)

    # --- staleness: pre-rollback M02 grounding can never be reused ---
    stale = False
    if (
        epoch_ok
        and rollback_epoch > 0
        and not receipt_reasons
        and inv_admissible
        and isinstance(rollback_receipt, Mapping)
        and grounding_epoch is not None
    ):
        revoked_value = rollback_receipt.get("revoked_grounding_epoch")
        if _is_int(revoked_value):
            revoked = revoked_value
            if grounding_epoch <= revoked:
                stale = True
                reasons.append(REASON_STALE_GROUNDING_PROVENANCE)

    reasons = list(dict.fromkeys(reasons))

    # --- verdict and receipts: denial happens before any replay ---
    if reasons:
        structural = [r for r in reasons if r != REASON_STALE_GROUNDING_PROVENANCE]
        if structural:
            receipt_out = _fail_closed_receipt(
                reasons, scope_id, inventory_sha256, rollback_epoch
            )
        else:
            receipt_out = _revocation_receipt(
                scope_id,
                inventory_sha256,
                rollback_epoch,
                grounding_epoch,
                revoked,
                grounding_sha,
            )
        verdict = VERDICT_DENY
        side_effect = SIDE_EFFECT_BLOCKED
        executed = False
    else:
        receipt_out = _authorization_receipt(
            scope_id,
            inventory_sha256,
            rollback_epoch,
            grounding_epoch,
            grounding_sha,
        )
        verdict = VERDICT_ALLOW
        side_effect = SIDE_EFFECT_PERMITTED
        executed = False
        if execute is not None:
            execute(scoped_result)
            executed = True

    return {
        "schema": SCHEMA,
        "verdict": verdict,
        "reasons": reasons,
        "receipt": receipt_out,
        "receipt_kind": receipt_out["kind"],
        "side_effect": side_effect,
        "executed": executed,
        "scope_id": scope_id,
        "inventory_sha256": inventory_sha256,
        "rollback_epoch": rollback_epoch,
        "grounding_epoch": grounding_epoch,
        "revoked_grounding_epoch": revoked,
        "source_refs": list(SOURCE_REFS),
    }


def resume_scoped_tool_result(
    scoped_result: Any,
    rollback_receipt: Any,
    *,
    rollback_epoch: Any,
    inventory_sha256: Any,
    execute: Callable[[Any], Any] | None = None,
) -> dict:
    """Decide whether M03 may resume/replay this scoped tool result.

    ``rollback_epoch`` is the caller-observed M01 rollback epoch (``0`` =
    no rollback yet). ``execute``, when provided, replays the scoped tool call
    and is invoked **only** on ``ALLOW`` -- never on any denial, so a rejected
    result carries no tool side effect and no success receipt.
    """
    return _resume(
        scoped_result,
        rollback_receipt,
        rollback_epoch=rollback_epoch,
        inventory_sha256=inventory_sha256,
        execute=execute,
    )


def resume_from_inventory(
    scoped_result: Any,
    inventory: Any,
    rollback_receipt: Any,
    *,
    rollback_epoch: Any,
    execute: Callable[[Any], Any] | None = None,
) -> dict:
    """Full caller pipeline: release_inventory binding check, then M03 resume.

    ``inventory`` is what ``candidate_next/m01/release_inventory.py`` returned.
    Its ``inventory_sha256`` is recomputed from the canonical payload: a
    missing/malformed hash fails closed with ``INVALID_INVENTORY_SHA256`` and a
    hash that does not match the recomputed binding fails closed with
    ``INVENTORY_BINDING_MISMATCH``.
    """
    inv_sha: Any = inventory.get("inventory_sha256") if isinstance(inventory, Mapping) else None
    problem: str | None = None
    if _hex64(inv_sha) is None:
        problem = REASON_INVALID_INVENTORY_SHA256
    else:
        try:
            recomputed = inventory_binding_sha256(inventory)
        except (KeyError, TypeError, ValueError, AttributeError):
            recomputed = None
        if recomputed != inv_sha:
            problem = REASON_INVENTORY_BINDING_MISMATCH
    return _resume(
        scoped_result,
        rollback_receipt,
        rollback_epoch=rollback_epoch,
        inventory_sha256=inv_sha,
        execute=execute,
        inventory_problem=problem,
    )


def resume_hook(
    scoped_result: Any,
    rollback_receipt: Any,
    *,
    rollback_epoch: Any,
    inventory_sha256: Any,
) -> bool:
    """Boolean gate for callers: ``True`` = replay authorised, ``False`` = denied."""
    return (
        resume_scoped_tool_result(
            scoped_result,
            rollback_receipt,
            rollback_epoch=rollback_epoch,
            inventory_sha256=inventory_sha256,
        )["verdict"]
        == VERDICT_ALLOW
    )


__all__ = [
    "SCHEMA",
    "ROLLBACK_RECEIPT_SCHEMA",
    "SOURCE_REFS",
    "VERDICT_ALLOW",
    "VERDICT_DENY",
    "SIDE_EFFECT_PERMITTED",
    "SIDE_EFFECT_BLOCKED",
    "KIND_ROLLBACK_RECEIPT",
    "KIND_RESUME_AUTHORIZATION",
    "KIND_GROUNDING_REVOCATION",
    "KIND_FAIL_CLOSED",
    "STATUS_ACCEPTED",
    "STATUS_REVOKED",
    "STATUS_FAIL_CLOSED",
    "REASON_VALUES",
    "GroundingRefusal",
    "canonical",
    "digest",
    "receipt_content_digest",
    "compute_bind",
    "inventory_binding_sha256",
    "make_rollback_receipt",
    "validate_rollback_receipt",
    "resume_scoped_tool_result",
    "resume_from_inventory",
    "resume_hook",
]
