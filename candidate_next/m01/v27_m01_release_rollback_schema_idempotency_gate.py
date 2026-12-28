"""Release rollback manifest-diff schema boundary and idempotent receipt gate (M01).

Scope: DEV_CANDIDATE_ONLY, pure stdlib-first local code.  The gate sits in
front of a rollback replay so that:

* **Schema boundary first.**  A rollback manifest diff must match an exact
  key set -- missing *or* extra fields at top level, per file and per
  divergence -- before any rollback side effect runs.  A rejected diff never
  writes retained evidence and never mutates the release inventory.
* **Idempotent replay.**  Replaying the same manifest diff emits no second
  rollback receipt and no release inventory mutation: the ledger keeps
  exactly one evidence receipt and reports :data:`STATUS_IDEMPOTENT`.
* **Fail-closed duplicates.**  Replaying a *duplicate* (differing) rollback
  receipt against retained evidence raises :class:`DuplicateReceiptError`
  and leaves the release inventory byte-for-byte unchanged.

The gate genuinely connects both integration targets: divergences come from
:mod:`paired_build_manifest_diff` (validated against its
:class:`~paired_build_manifest_diff.DivergenceType` enum) and the release
inventory is built by :func:`release_inventory.build_inventory`, whose
canonical/SHA-256 semantics (:func:`release_inventory.canonical`,
:func:`release_inventory.digest`) this module reuses for receipt binding.

**Wiring into the existing rollback caller (M01).**  The schema and
idempotency gate is not an isolated brick: :func:`gated_rollback_release`
and :func:`gated_integrate_release` run the *real*
:mod:`v27_crash_safe_release_reconcile` flow (``rollback_release`` /
``integrate_release``) **behind** this gate, in a strict order:

1. the manifest-diff schema boundary is enforced first, so a malformed diff is
   refused before the existing flow performs any rollback side effect;
2. an already-retained identical diff is :data:`STATUS_IDEMPOTENT` and the
   existing flow is deliberately *not* invoked again -- no second rollback
   receipt and no release inventory mutation is emitted;
3. a conflicting (duplicate) replay fails closed with
   :class:`DuplicateReceiptError`, leaving both the ledger and the existing
   flow's release inventory byte-for-byte unchanged;
4. only a newly admitted replay runs the real rollback/integration and then
   retains **exactly one** evidence receipt.

References: PRODUCT:F02, PRODUCT:F03.  No filesystem writes, no network, no
secrets, no production state: the ledger is in-memory only (the Controller
owns receipt persistence).  This is a DEV candidate, not a qualification.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import paired_build_manifest_diff as pbmd
import v27_crash_safe_release_reconcile as reconcile
from release_inventory import (
    CONTAINMENT_VALUES,
    InventoryError,
    build_inventory,
    canonical,
    digest,
    normalize_path,
)

SCHEMA = "jarvis.release_rollback_manifest_diff/1"
RECEIPT_SCHEMA = "jarvis.release_rollback_receipt/1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F03")

STATUS_COMMITTED = "COMMITTED"
STATUS_IDEMPOTENT = "IDEMPOTENT"

REASON_NOT_MAPPING = "SCHEMA_NOT_MAPPING"
REASON_MISSING_FIELD = "SCHEMA_MISSING_FIELD"
REASON_EXTRA_FIELD = "SCHEMA_EXTRA_FIELD"
REASON_INVALID_FIELD = "SCHEMA_INVALID_FIELD"
REASON_MISSING_RECEIPT = "MISSING_ROLLBACK_RECEIPT"
REASON_INVALID_RECEIPT = "INVALID_ROLLBACK_RECEIPT"
REASON_DUPLICATE_RECEIPT = "DUPLICATE_ROLLBACK_RECEIPT"

TOP_KEYS = frozenset(("schema", "source_version", "base_sha", "files", "divergences"))
FILE_KEYS = frozenset(("path", "sha256", "size", "containment"))
DIVERGENCE_KEYS = frozenset(("seq", "kind", "path", "detail"))
RECEIPT_KEYS = frozenset(
    (
        "schema",
        "diff_sha256",
        "source_version",
        "base_sha",
        "inventory_sha256",
        "file_count",
        "divergence_count",
    )
)

MAX_PATH_LEN = 2048
MAX_FILES = 4096

_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_VALID_KINDS = frozenset(member.value for member in pbmd.DivergenceType)


class SchemaGateError(RuntimeError):
    """A manifest diff (or offered receipt) failed the exact schema boundary."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class DuplicateReceiptError(RuntimeError):
    """A second, differing rollback receipt was replayed; the ledger is kept."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and _HEX64.match(value) is not None


def _is_size(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _check_keys_exact(where: str, record: Mapping, expected: frozenset) -> None:
    keys = set(record.keys())
    missing = expected - keys
    if missing:
        raise SchemaGateError(REASON_MISSING_FIELD, f"{where} missing {sorted(missing)}")
    extra = keys - expected
    if extra:
        raise SchemaGateError(REASON_EXTRA_FIELD, f"{where} unexpected {sorted(extra)}")


def _check_path(where: str, value: Any) -> None:
    if not isinstance(value, str) or not value or len(value) > MAX_PATH_LEN:
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.path invalid")
    try:
        normalize_path(value)
    except InventoryError as exc:
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.path {exc.detail}") from exc


def _validate_file(index: int, entry: Any) -> None:
    where = f"files[{index}]"
    if not isinstance(entry, Mapping):
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where} must be a mapping")
    _check_keys_exact(where, entry, FILE_KEYS)
    _check_path(where, entry["path"])
    if not _is_hex64(entry["sha256"]):
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.sha256 must be 64 lowercase hex digits")
    if not _is_size(entry["size"]):
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.size must be an int >= 0")
    if entry["containment"] not in CONTAINMENT_VALUES:
        raise SchemaGateError(
            REASON_INVALID_FIELD,
            f"{where}.containment must be one of {CONTAINMENT_VALUES}",
        )


def _validate_divergence(index: int, entry: Any, previous_seq: int | None) -> int:
    where = f"divergences[{index}]"
    if not isinstance(entry, Mapping):
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where} must be a mapping")
    _check_keys_exact(where, entry, DIVERGENCE_KEYS)
    seq = entry["seq"]
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.seq must be an int >= 1")
    if previous_seq is not None and seq <= previous_seq:
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.seq must strictly increase")
    if entry["kind"] not in _VALID_KINDS:
        raise SchemaGateError(
            REASON_INVALID_FIELD,
            f"{where}.kind must be one of {sorted(_VALID_KINDS)}",
        )
    _check_path(where, entry["path"])
    if not isinstance(entry["detail"], str):
        raise SchemaGateError(REASON_INVALID_FIELD, f"{where}.detail must be a string")
    return seq


def validate_manifest_diff(diff: Any) -> None:
    """Enforce the exact manifest-diff schema.  Raises before any side effect.

    Top-level, per-file and per-divergence key sets must match exactly: a
    missing *or* an extra field is a refusal, not a tolerated extension.
    """
    if not isinstance(diff, Mapping):
        raise SchemaGateError(REASON_NOT_MAPPING, f"expected a mapping, got {type(diff).__name__}")
    _check_keys_exact("manifest diff", diff, TOP_KEYS)
    if diff["schema"] != SCHEMA:
        raise SchemaGateError(REASON_INVALID_FIELD, f"schema must be {SCHEMA!r}, got {diff['schema']!r}")
    source_version = diff["source_version"]
    if not isinstance(source_version, str) or not source_version.strip():
        raise SchemaGateError(REASON_INVALID_FIELD, "source_version must be a non-empty string")
    if not _is_hex64(diff["base_sha"]):
        raise SchemaGateError(REASON_INVALID_FIELD, "base_sha must be 64 lowercase hex digits")

    files = diff["files"]
    if not isinstance(files, (list, tuple)):
        raise SchemaGateError(REASON_INVALID_FIELD, "files must be a list")
    if len(files) > MAX_FILES:
        raise SchemaGateError(REASON_INVALID_FIELD, f"file count {len(files)} exceeds {MAX_FILES}")
    for index, entry in enumerate(files):
        _validate_file(index, entry)

    divergences = diff["divergences"]
    if not isinstance(divergences, (list, tuple)):
        raise SchemaGateError(REASON_INVALID_FIELD, "divergences must be a list")
    previous_seq: int | None = None
    for index, entry in enumerate(divergences):
        previous_seq = _validate_divergence(index, entry, previous_seq)


def diff_projection(diff: Mapping) -> dict:
    """The exact canonical projection the diff hash covers."""
    return {key: diff[key] for key in sorted(TOP_KEYS)}


def receipt_digest(receipt: Mapping) -> str:
    """SHA-256 of the canonical receipt projection (excluding its own digest)."""
    content = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return digest(canonical(content).encode("utf-8"))


def build_receipt(diff: Mapping, inventory_sha256: str) -> dict:
    """Build the single rollback evidence receipt bound to ``inventory_sha256``."""
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "diff_sha256": digest(canonical(diff_projection(diff)).encode("utf-8")),
        "source_version": diff["source_version"],
        "base_sha": diff["base_sha"],
        "inventory_sha256": inventory_sha256,
        "file_count": len(diff["files"]),
        "divergence_count": len(diff["divergences"]),
    }
    receipt["receipt_sha256"] = receipt_digest(receipt)
    return receipt


def _validate_offered_receipt(receipt: Any) -> Mapping:
    if not isinstance(receipt, Mapping):
        raise SchemaGateError(REASON_NOT_MAPPING, f"expected a mapping, got {type(receipt).__name__}")
    _check_keys_exact("receipt", receipt, RECEIPT_KEYS | {"receipt_sha256"})
    if receipt["schema"] != RECEIPT_SCHEMA:
        raise SchemaGateError(REASON_INVALID_FIELD, f"receipt schema must be {RECEIPT_SCHEMA!r}")
    if not _is_hex64(receipt["inventory_sha256"]):
        raise SchemaGateError(REASON_INVALID_FIELD, "receipt.inventory_sha256 must be 64 hex digits")
    if receipt_digest(receipt) != receipt["receipt_sha256"]:
        raise SchemaGateError(REASON_INVALID_RECEIPT, "receipt_sha256 does not match receipt content")
    return receipt


class RollbackLedger:
    """In-memory single-slot rollback evidence ledger.

    Holds at most one retained evidence receipt plus the release inventory it
    binds.  It performs no filesystem access: the Controller owns receipt
    persistence, so nothing here writes ``receipts/`` or any other file.
    """

    def __init__(self) -> None:
        self._receipts: list[dict] = []
        self._inventory: dict | None = None

    @property
    def receipts(self) -> tuple:
        return tuple(self._receipts)

    @property
    def receipt_count(self) -> int:
        return len(self._receipts)

    @property
    def inventory(self) -> dict | None:
        return self._inventory

    @property
    def inventory_sha256(self) -> str | None:
        if self._inventory is None:
            return None
        return self._inventory["inventory_sha256"]

    def snapshot(self) -> dict:
        """A deep copy of the retained state, for exact before/after checks."""
        import copy as _copy

        return {
            "receipts": _copy.deepcopy(self._receipts),
            "inventory": _copy.deepcopy(self._inventory),
        }

    def _record(self, receipt: dict, inventory: dict) -> None:
        self._receipts.append(receipt)
        self._inventory = inventory


def _refusal(status: str, ledger: RollbackLedger, receipt: dict | None, detail: str = "") -> dict:
    result = {
        "status": status,
        "receipts": ledger.receipt_count,
        "mutations": 0,
        "inventory_sha256": ledger.inventory_sha256,
        "source_refs": list(SOURCE_REFS),
    }
    if receipt is not None:
        result["receipt"] = receipt
    if detail:
        result["detail"] = detail
    return result


def _admit(ledger: RollbackLedger, manifest_diff: Any):
    """Schema boundary, release-inventory build and duplicate gate, in that order.

    Nothing has touched the ledger yet on either exit path, so every refusal
    leaves the release inventory and the retained evidence unchanged.

    Returns ``None`` when the *identical* manifest diff is already retained
    (an idempotent replay), or ``(receipt, inventory)`` when a new commit is
    admitted.  Raises :class:`SchemaGateError` for a schema/inventory
    rejection or :class:`DuplicateReceiptError` for conflicting evidence.
    """
    validate_manifest_diff(manifest_diff)
    try:
        inventory = build_inventory(
            {
                "source_version": manifest_diff["source_version"],
                "files": list(manifest_diff["files"]),
            }
        )
    except InventoryError as exc:
        raise SchemaGateError(REASON_INVALID_FIELD, f"files rejected by release inventory: {exc.detail}") from exc

    receipt = build_receipt(manifest_diff, inventory["inventory_sha256"])

    if ledger.receipt_count:
        existing = ledger.receipts[0]
        if receipt == existing:
            return None
        raise DuplicateReceiptError(
            REASON_DUPLICATE_RECEIPT,
            f"replayed receipt {receipt['receipt_sha256'][:12]} conflicts with "
            f"retained {existing['receipt_sha256'][:12]}; release inventory unchanged",
        )
    return receipt, inventory


def _commit_result(receipt: dict, inventory: dict) -> dict:
    return {
        "status": STATUS_COMMITTED,
        "receipts": 1,
        "mutations": 1,
        "receipt": receipt,
        "inventory_sha256": inventory["inventory_sha256"],
        "source_refs": list(SOURCE_REFS),
    }


def _idempotent_result(ledger: RollbackLedger, detail: str, *, flow) -> dict:
    result = _refusal(STATUS_IDEMPOTENT, ledger, ledger.receipts[0], detail)
    result["flow"] = flow
    return result


def apply_rollback(ledger: RollbackLedger, manifest_diff: Any) -> dict:
    """Replay one rollback manifest diff against ``ledger``.

    Order is strict: the schema boundary is enforced first, then the release
    inventory is built *locally*, and only a fully valid, non-duplicate replay
    touches the ledger.

    * first valid replay -> :data:`STATUS_COMMITTED`, ``mutations == 1``
    * identical replay   -> :data:`STATUS_IDEMPOTENT`, ``mutations == 0`,
      exactly one retained receipt, inventory untouched
    * differing replay of the same rollback slot -> :class:`DuplicateReceiptError`
      raised with the ledger and release inventory left byte-for-byte unchanged
    """
    admission = _admit(ledger, manifest_diff)
    if admission is None:
        return _refusal(STATUS_IDEMPOTENT, ledger, ledger.receipts[0])
    receipt, inventory = admission
    ledger._record(receipt, inventory)
    return _commit_result(receipt, inventory)


def gated_rollback_release(
    ledger: RollbackLedger,
    manifest_diff: Any,
    state: Any,
    *,
    release_id: str | None = None,
) -> dict:
    """The existing crash-safe rollback caller, gated (M01 wiring).

    Runs the *real* :func:`v27_crash_safe_release_reconcile.rollback_release`
    behind this module's schema + idempotency gate, in the strict order
    documented in the module docstring:

    1. schema boundary first -- a malformed manifest diff is refused before
       ``rollback_release`` runs, so no rollback side effect happens and no
       retained evidence is written;
    2. an already-retained identical diff is :data:`STATUS_IDEMPOTENT` with
       ``flow is None``: the existing flow is not re-invoked, no second
       rollback receipt and no release inventory mutation is emitted;
    3. a conflicting duplicate replay raises :class:`DuplicateReceiptError`
       and leaves the ledger and the release inventory unchanged;
    4. only a newly admitted replay runs the real rollback (returned under
       ``flow``) and then retains exactly one evidence receipt.

    ``state`` is the caller-owned restart input; it is never mutated here.
    """
    admission = _admit(ledger, manifest_diff)
    if admission is None:
        return _idempotent_result(
            ledger,
            "manifest diff already evidenced; existing rollback not re-run",
            flow=None,
        )
    receipt, inventory = admission
    flow = reconcile.rollback_release(state, release_id=release_id)
    ledger._record(receipt, inventory)
    return _commit_result(receipt, inventory) | {"flow": flow}


def gated_integrate_release(
    ledger: RollbackLedger,
    manifest_diff: Any,
    state: Any,
    release: Any,
    readiness_receipt: Any,
    *,
    frontier_report: Any,
) -> dict:
    """The existing release-integration caller, gated (M01 wiring).

    Runs the *real*
    :func:`v27_crash_safe_release_reconcile.integrate_release` behind the
    schema + idempotency gate.  The ungated caller accepts a second replay of
    the same release (``IDEMPOTENT``) without consulting any retained
    evidence; here the manifest diff must first pass the schema boundary and
    the single retained rollback slot, so a conflicting duplicate fails closed
    with :class:`DuplicateReceiptError` before ``integrate_release`` runs.

    ``status`` reports the *receipt* outcome (``COMMITTED`` = one new evidence
    receipt was admitted); the nested existing flow keeps its own ``status``
    under ``flow``.  Caller-owned ``state`` / ``release`` /
    ``readiness_receipt`` are never mutated.
    """
    admission = _admit(ledger, manifest_diff)
    if admission is None:
        return _idempotent_result(
            ledger,
            "manifest diff already evidenced; existing integration not re-run",
            flow=None,
        )
    receipt, inventory = admission
    flow = reconcile.integrate_release(
        state,
        release,
        readiness_receipt,
        frontier_report=frontier_report,
    )
    ledger._record(receipt, inventory)
    return _commit_result(receipt, inventory) | {"flow": flow}


def replay_receipt(ledger: RollbackLedger, receipt: Any) -> dict:
    """Replay an offered rollback receipt against retained evidence.

    Never mutates the ledger or the release inventory.  An exact match is
    idempotent; a differing receipt is a duplicate replay and fails closed;
    an empty ledger or a tampered receipt is refused with a schema reason.
    """
    validated = _validate_offered_receipt(receipt)
    if ledger.receipt_count == 0:
        raise SchemaGateError(REASON_MISSING_RECEIPT, "no rollback receipt is retained")
    existing = ledger.receipts[0]
    if dict(validated) == existing:
        return _refusal(STATUS_IDEMPOTENT, ledger, existing)
    raise DuplicateReceiptError(
        REASON_DUPLICATE_RECEIPT,
        f"offered receipt {validated['receipt_sha256'][:12]} conflicts with "
        f"retained {existing['receipt_sha256'][:12]}; release inventory unchanged",
    )


__all__ = [
    "SCHEMA",
    "RECEIPT_SCHEMA",
    "SOURCE_REFS",
    "STATUS_COMMITTED",
    "STATUS_IDEMPOTENT",
    "REASON_NOT_MAPPING",
    "REASON_MISSING_FIELD",
    "REASON_EXTRA_FIELD",
    "REASON_INVALID_FIELD",
    "REASON_MISSING_RECEIPT",
    "REASON_INVALID_RECEIPT",
    "REASON_DUPLICATE_RECEIPT",
    "TOP_KEYS",
    "FILE_KEYS",
    "DIVERGENCE_KEYS",
    "RECEIPT_KEYS",
    "MAX_PATH_LEN",
    "MAX_FILES",
    "SchemaGateError",
    "DuplicateReceiptError",
    "RollbackLedger",
    "validate_manifest_diff",
    "diff_projection",
    "receipt_digest",
    "build_receipt",
    "apply_rollback",
    "gated_rollback_release",
    "gated_integrate_release",
    "replay_receipt",
]
