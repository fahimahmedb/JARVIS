"""Idempotent replay boundary gate for the crash-safe release reconcile (M01).

This DEV candidate is a thin, stdlib-first gate over
``v27_crash_safe_release_reconcile``.  It performs no I/O, no network access
and no production mutation; a caller owns the state dictionary exactly as with
the underlying reconcile module.  The gate adds the four boundary checks of
criterion V27-AI-M01-M01 (PRODUCT:F01, PRODUCT:F02):

1. a caller replays reconcile after a simulated crash with an identical
   manifest, and the gate proves the replay produced no duplicate side effect;
2. restart recovery goes through the public reconcile entrypoint and preserves
   the release epoch together with the readiness receipt, idempotently;
3. a corrupt or partial manifest causes an explicit refusal before any commit;
4. a duplicate replay carrying a changed epoch is rejected without mutating
   the release state.

Manifest contract
=================
A replay manifest is a sealed canonical-JSON mapping::

    {
      "schema": "jarvis.m01.idempotent_replay_manifest/1",
      "release_id": "release-1",
      "epoch": 3,
      "entries": {"bin/a.py": {"sha256": "<hex64>", "size": 11}},
      "manifest_sha256": "<seal over every other field>"
    }

``seal_manifest`` computes the seal.  ``validate_manifest`` fails closed on a
missing seal or field (partial), on a stale seal (hash mismatch) and on a
malformed entry or non-canonical value (corrupt).  ``build_release`` binds
``manifest_sha256`` and ``epoch`` into the release payload, and both
``apply_manifest`` and ``recover_restart`` compare those bindings against the
stored release or the sealed journal before delegating anything to reconcile,
so an idempotent replay can never hide a changed manifest or a changed epoch.

Every refusal is typed and raised before any state mutation.  Refusals owned by
the reconcile module (readiness, frontier, journal, divergence, pending
transaction) are delegated unchanged.  This is local DEV logic only, not
product or production qualification.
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

import v27_crash_safe_release_reconcile as reconcile  # noqa: E402

SCHEMA = "jarvis.m01.crash_safe_reconcile_idempotent_replay_gate/1"
REPORT_SCHEMA = "jarvis.m01.idempotent_replay_report/1"
MANIFEST_SCHEMA = "jarvis.m01.idempotent_replay_manifest/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

EPOCH_FIELD = "release_epoch"
MANIFEST_FIELD = "manifest_sha256"

REASON_INVALID_MANIFEST = "INVALID_REPLAY_MANIFEST"
REASON_PARTIAL_MANIFEST = "PARTIAL_REPLAY_MANIFEST"
REASON_CORRUPT_MANIFEST = "CORRUPT_REPLAY_MANIFEST"
REASON_MANIFEST_HASH_MISMATCH = "REPLAY_MANIFEST_HASH_MISMATCH"
REASON_EPOCH_MISMATCH = "REPLAY_EPOCH_MISMATCH"
REASON_MANIFEST_MISMATCH = "REPLAY_MANIFEST_MISMATCH"
REASON_DUPLICATE_SIDE_EFFECT = "REPLAY_DUPLICATE_SIDE_EFFECT"

_REQUIRED_FIELDS = ("schema", "release_id", "epoch", "entries")
_RELEASE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_HEX64_RE = re.compile(r"[0-9a-fA-F]{64}\Z")


class ReplayGateError(reconcile.ReleaseReconcileError):
    """Typed fail-closed refusal raised by the idempotent replay gate.

    It subclasses the reconcile error so a caller can catch one type for every
    refusal raised before or during a replay.
    """


def _fail(reason: str, detail: str) -> None:
    raise ReplayGateError(reason, detail)


def _hash(value: Any, reason: str) -> str:
    try:
        return reconcile.digest(reconcile.canonical(value).encode("utf-8"))
    except (TypeError, ValueError) as err:
        _fail(reason, f"value is not canonically representable: {err}")
    raise AssertionError("unreachable")


def _manifest_seal(manifest: Mapping) -> str:
    return _hash(
        {key: value for key, value in manifest.items() if key != MANIFEST_FIELD},
        REASON_INVALID_MANIFEST,
    )


def _hash_except(record: Mapping, hash_key: str) -> str:
    return _hash(
        {key: value for key, value in record.items() if key != hash_key},
        reconcile.REASON_INVALID_STATE,
    )


def _structure(manifest: Any, *, require_seal: bool) -> dict:
    """Validate the manifest structure and, optionally, its seal.  Fail closed."""
    if not isinstance(manifest, Mapping):
        _fail(REASON_INVALID_MANIFEST, f"manifest must be a mapping; got {type(manifest).__name__}")
    checked = copy.deepcopy(dict(manifest))

    missing = [name for name in _REQUIRED_FIELDS if name not in checked]
    if require_seal and MANIFEST_FIELD not in checked:
        missing.append(MANIFEST_FIELD)
    if missing:
        _fail(
            REASON_PARTIAL_MANIFEST,
            f"manifest is partial; missing field(s): {', '.join(missing)}",
        )

    if checked.get("schema") != MANIFEST_SCHEMA:
        _fail(REASON_INVALID_MANIFEST, f"unexpected manifest schema: {checked.get('schema')!r}")

    release_id = checked.get("release_id")
    if not isinstance(release_id, str) or _RELEASE_ID_RE.fullmatch(release_id) is None:
        _fail(
            REASON_INVALID_MANIFEST,
            "release_id must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}",
        )

    epoch = checked.get("epoch")
    if type(epoch) is not int or epoch < 0:
        _fail(REASON_INVALID_MANIFEST, "epoch must be a non-negative integer")

    entries = checked.get("entries")
    if not isinstance(entries, Mapping):
        _fail(REASON_CORRUPT_MANIFEST, "manifest entries must be a mapping")
    if not entries:
        _fail(REASON_PARTIAL_MANIFEST, "manifest entries must not be empty")
    for path, entry in entries.items():
        if not isinstance(path, str) or not path:
            _fail(REASON_CORRUPT_MANIFEST, "manifest entry paths must be non-empty strings")
        if not isinstance(entry, Mapping):
            _fail(REASON_CORRUPT_MANIFEST, f"manifest entry {path!r} must be a mapping")
        sha = entry.get("sha256")
        if not isinstance(sha, str) or _HEX64_RE.fullmatch(sha) is None:
            _fail(REASON_CORRUPT_MANIFEST, f"manifest entry {path!r} has a corrupt sha256")
        size = entry.get("size")
        if type(size) is not int or size < 0:
            _fail(REASON_CORRUPT_MANIFEST, f"manifest entry {path!r} has a corrupt size")

    if require_seal:
        claimed = checked.get(MANIFEST_FIELD)
        if not isinstance(claimed, str) or _HEX64_RE.fullmatch(claimed) is None:
            _fail(
                REASON_CORRUPT_MANIFEST,
                f"{MANIFEST_FIELD} must be a 64-character SHA-256 hex digest",
            )
        computed = _manifest_seal(checked)
        if claimed.lower() != computed:
            _fail(REASON_MANIFEST_HASH_MISMATCH, f"{MANIFEST_FIELD} does not match manifest content")
    return checked


def seal_manifest(manifest: Any) -> dict:
    """Return a structure-valid manifest carrying a fresh canonical seal."""
    checked = _structure(manifest, require_seal=False)
    sealed = {key: value for key, value in checked.items() if key != MANIFEST_FIELD}
    sealed[MANIFEST_FIELD] = _manifest_seal(sealed)
    return sealed


def validate_manifest(manifest: Any) -> dict:
    """Return the verified deep copy of a sealed manifest or raise a typed refusal."""
    return _structure(manifest, require_seal=True)


def manifest_sha256(manifest: Any) -> str:
    """Return the verified seal of a sealed manifest."""
    return validate_manifest(manifest)[MANIFEST_FIELD]


def _nested(value: Mapping, path: tuple[str, ...]) -> Any:
    current: Any = value
    for key in path:
        if not isinstance(current, Mapping) or key not in current:
            raise reconcile.ReleaseReconcileError(
                reconcile.REASON_READINESS_INVALID,
                f"readiness receipt lacks {'.'.join(path)}",
            )
        current = current[key]
    return current


def _receipt_bindings(receipt: Any, frontier_report: Any) -> tuple[str, str, str | None]:
    """Extract (inventory, frontier, base) bindings or raise a typed reconcile refusal."""
    if receipt is None:
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_MISSING_READINESS, "a ready readiness receipt is mandatory"
        )
    if not isinstance(receipt, Mapping):
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_READINESS_INVALID,
            f"readiness receipt must be a mapping; got {type(receipt).__name__}",
        )
    schema = receipt.get("schema")
    base_readiness_sha = None
    if schema == reconcile.READINESS_SCHEMA:
        inventory_sha = _nested(receipt, ("inventory", "inventory_sha256"))
    elif schema == reconcile.INTEGRATED_READINESS_SCHEMA:
        inventory_sha = _nested(receipt, ("readiness", "inventory", "inventory_sha256"))
    elif schema == reconcile.GATE_READINESS_SCHEMA:
        # The compact gate omits the full frontier; its base readiness binding
        # must be carried explicitly in the release payload (checked by reconcile).
        inventory_sha = _nested(receipt, ("inventory_sha256",))
        base_readiness_sha = _nested(receipt, ("base_readiness_sha256",))
    else:
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_READINESS_INVALID, f"unsupported readiness schema: {schema!r}"
        )
    if not isinstance(inventory_sha, str):
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_READINESS_INVALID, "inventory binding must be a string"
        )

    if frontier_report is None:
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_MISSING_FRONTIER, "the current context frontier report is mandatory"
        )
    if not isinstance(frontier_report, Mapping):
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_INVALID_FRONTIER,
            f"frontier report must be a mapping; got {type(frontier_report).__name__}",
        )
    frontier_sha = frontier_report.get("frontier_sha256")
    if not isinstance(frontier_sha, str):
        raise reconcile.ReleaseReconcileError(
            reconcile.REASON_INVALID_FRONTIER, "frontier report lacks frontier_sha256"
        )
    return inventory_sha, frontier_sha, base_readiness_sha


def build_release(
    manifest: Any,
    readiness_receipt: Any,
    *,
    frontier_report: Any,
    artifact: str | None = None,
) -> dict:
    """Build the reconcile release whose payload binds the sealed manifest and epoch."""
    verified = validate_manifest(manifest)
    inventory_sha, frontier_sha, base_sha = _receipt_bindings(readiness_receipt, frontier_report)
    payload = {
        "artifact": artifact or f"replay/{verified['release_id']}",
        MANIFEST_FIELD: verified[MANIFEST_FIELD],
        EPOCH_FIELD: verified["epoch"],
        "inventory_sha256": inventory_sha,
        "frontier_sha256": frontier_sha,
    }
    if base_sha is not None:
        payload["base_readiness_sha256"] = base_sha
    return {"release_id": verified["release_id"], "payload": payload}


def _stored_payload(entry: Any) -> dict:
    if isinstance(entry, Mapping):
        release = entry.get("release")
        if isinstance(release, Mapping) and isinstance(release.get("payload"), Mapping):
            return release["payload"]
    return {}


def _assert_replay_bindings(entry: Any, verified: Mapping, *, where: str) -> None:
    payload = _stored_payload(entry)
    stored_epoch = payload.get(EPOCH_FIELD)
    if stored_epoch != verified["epoch"]:
        _fail(
            REASON_EPOCH_MISMATCH,
            f"{where} carries epoch {stored_epoch!r}, replay manifest has {verified['epoch']!r}",
        )
    stored_manifest = payload.get(MANIFEST_FIELD)
    if stored_manifest != verified[MANIFEST_FIELD]:
        _fail(
            REASON_MANIFEST_MISMATCH,
            f"{where} was integrated from a different manifest seal",
        )


def _verify_no_duplicate_side_effects(result: Mapping, inspection: Mapping, release_id: str) -> None:
    pre_ids = set(inspection["release_ids"])
    post_ids = set(reconcile.inspect_state(result["state"])["release_ids"])
    status = result["status"]
    if status == reconcile.STATUS_IDEMPOTENT:
        if (
            result["state_sha256"] != inspection["state_sha256"]
            or post_ids != pre_ids
        ):
            _fail(
                REASON_DUPLICATE_SIDE_EFFECT,
                "idempotent replay mutated the release state",
            )
    elif status == reconcile.STATUS_COMMITTED:
        if post_ids != pre_ids | {release_id}:
            _fail(
                REASON_DUPLICATE_SIDE_EFFECT,
                "commit added release registry keys beyond the single replayed release",
            )
    elif status == reconcile.STATUS_CRASHED:
        if not pre_ids <= post_ids:
            _fail(REASON_DUPLICATE_SIDE_EFFECT, "crash state lost a previously integrated release")


def _report(
    result: Mapping,
    *,
    epoch: int | None,
    manifest_sha: str | None,
    receipt_sha256: str | None = None,
) -> dict:
    inspection = reconcile.inspect_state(result["state"])
    receipt = (
        receipt_sha256
        if receipt_sha256 is not None
        else result["readiness_receipt_sha256"]
    )
    report = {
        "schema": REPORT_SCHEMA,
        "gate": SCHEMA,
        "status": result["status"],
        "release_id": result["release_id"],
        "epoch": epoch,
        "manifest_sha256": manifest_sha,
        "readiness_receipt_sha256": receipt,
        "transaction_id": result["transaction_id"],
        "changed": result["changed"],
        "committed": result["committed"],
        "duplicate_side_effects": False,
        "release_ids": inspection["release_ids"],
        "detail": result["detail"],
        "state": result["state"],
        "state_sha256": result["state_sha256"],
    }
    report["report_sha256"] = _hash_except(report, "report_sha256")
    return report


def apply_manifest(
    state: Mapping,
    manifest: Any,
    readiness_receipt: Any,
    *,
    frontier_report: Any,
    crash_after: str | None = None,
) -> dict:
    """Validate, apply or replay one sealed manifest through the reconcile module.

    The manifest is validated first (a corrupt or partial manifest is refused
    before the state is even read), then a duplicate replay is checked against
    the stored epoch and manifest seal, and only then is the transaction
    delegated to :func:`v27_crash_safe_release_reconcile.integrate_release`.
    On an idempotent replay the gate proves no duplicate side effect occurred;
    any divergence raises :class:`ReplayGateError` without mutating the state.
    """
    verified = validate_manifest(manifest)
    inspection = reconcile.inspect_state(state)
    release_id = verified["release_id"]

    existing = state["inventory"]["releases"].get(release_id)
    if existing is not None:
        _assert_replay_bindings(existing, verified, where=f"stored release {release_id!r}")

    release = build_release(
        verified, readiness_receipt, frontier_report=frontier_report
    )
    result = reconcile.integrate_release(
        state,
        release,
        readiness_receipt,
        frontier_report=frontier_report,
        crash_after=crash_after,
    )
    _verify_no_duplicate_side_effects(result, inspection, release_id)
    return _report(
        result, epoch=verified["epoch"], manifest_sha=verified[MANIFEST_FIELD]
    )


def recover_restart(
    state: Mapping,
    *,
    release_id: str | None = None,
    manifest: Any = None,
) -> dict:
    """Recover a crashed transaction through the public reconcile entrypoint.

    When a sealed ``manifest`` is supplied, the open journal entry (or the
    already-committed entry) must carry the same epoch and manifest seal before
    recovery starts, and the same bindings must still hold in the recovered
    state afterwards.  Recovery itself is delegated unchanged to
    :func:`v27_crash_safe_release_reconcile.recover_release`, so journal
    validation, phase classification and typed refusals stay with reconcile.
    """
    verified = validate_manifest(manifest) if manifest is not None else None
    reconcile.inspect_state(state)  # typed caller-state validation, non-mutating

    epoch: int | None = None
    manifest_sha: str | None = None
    receipt_sha256: str | None = None

    journal = state["journal"]
    if journal is not None:
        entry = journal["release_entry"]
    elif verified is not None:
        entry = state["inventory"]["releases"].get(verified["release_id"])
    else:
        entry = None

    if entry is not None:
        payload = _stored_payload(entry)
        epoch = payload.get(EPOCH_FIELD)
        manifest_sha = payload.get(MANIFEST_FIELD)
        receipt_sha256 = entry.get("readiness_receipt_sha256")
        if verified is not None:
            _assert_replay_bindings(entry, verified, where="open transaction")

    result = reconcile.recover_release(state, release_id=release_id)

    if verified is not None:
        recovered_entry = result["state"]["inventory"]["releases"].get(
            verified["release_id"]
        )
        if recovered_entry is not None:
            _assert_replay_bindings(
                recovered_entry, verified, where="recovered release"
            )
            epoch = verified["epoch"]
            manifest_sha = verified[MANIFEST_FIELD]
            if receipt_sha256 is None:
                receipt_sha256 = recovered_entry.get("readiness_receipt_sha256")

    return _report(
        result,
        epoch=epoch,
        manifest_sha=manifest_sha,
        receipt_sha256=receipt_sha256,
    )


__all__ = [
    "SCHEMA",
    "REPORT_SCHEMA",
    "MANIFEST_SCHEMA",
    "SOURCE_REFS",
    "EPOCH_FIELD",
    "MANIFEST_FIELD",
    "REASON_INVALID_MANIFEST",
    "REASON_PARTIAL_MANIFEST",
    "REASON_CORRUPT_MANIFEST",
    "REASON_MANIFEST_HASH_MISMATCH",
    "REASON_EPOCH_MISMATCH",
    "REASON_MANIFEST_MISMATCH",
    "REASON_DUPLICATE_SIDE_EFFECT",
    "ReplayGateError",
    "seal_manifest",
    "validate_manifest",
    "manifest_sha256",
    "build_release",
    "apply_manifest",
    "recover_restart",
]
