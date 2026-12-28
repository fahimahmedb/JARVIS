"""Bind the current M02 refusal-calibration receipt to M06 manifest acceptance.

The integration targets ``candidate_next/m02/refusal_calibration.py`` and
``candidate_next/m06/recette_manifest_acceptance.py`` are absent at the base
revision.  This module therefore defines the narrow caller contract rather
than inventing either component.  ``acceptance_caller`` can wrap the real M06
single-argument manifest acceptance callable when it is integrated.

The manifest carries ``m02_calibration_receipt_sha256`` and
``m02_calibration_epoch``.  Both must exactly match the current calibration
report (``receipt_sha256`` and ``epoch``).  Validation happens *before* M06 is
called: a missing, malformed, stale or different binding cannot be defaulted or
hidden by an otherwise valid manifest digest.  A successful acceptance receipt
records both the calibration-receipt and manifest SHA-256 digests.

``current_candidate_manifest_acceptance`` deliberately models the regression:
the current candidate checks only the manifest digest and ignores calibration.
It exists as a local counterexample, never as the fixed acceptance path.

Pure stdlib and deterministic: no I/O, network, wall clock, randomness, model,
production mutation or secrets.  Local DEV evidence only, not product
qualification (PRODUCT:F02).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import hashlib
import json
import re
from typing import Any

CALIBRATION_DIGEST_FIELD = "m02_calibration_receipt_sha256"
CALIBRATION_EPOCH_FIELD = "m02_calibration_epoch"
REPORT_DIGEST_FIELD = "receipt_sha256"
REPORT_EPOCH_FIELD = "epoch"
MANIFEST_DIGEST_FIELD = "manifest_sha256"

SCHEMA = "jarvis.m02-m06-calibration-manifest-acceptance.v1"

MISSING_CALIBRATION_RECEIPT_DIGEST = "MISSING_CALIBRATION_RECEIPT_DIGEST"
MISSING_CALIBRATION_EPOCH = "MISSING_CALIBRATION_EPOCH"
INVALID_CALIBRATION_RECEIPT_DIGEST = "INVALID_CALIBRATION_RECEIPT_DIGEST"
INVALID_CALIBRATION_EPOCH = "INVALID_CALIBRATION_EPOCH"
CALIBRATION_RECEIPT_DIGEST_MISMATCH = "CALIBRATION_RECEIPT_DIGEST_MISMATCH"
STALE_CALIBRATION_RECEIPT = "STALE_CALIBRATION_RECEIPT"
CALIBRATION_EPOCH_MISMATCH = "CALIBRATION_EPOCH_MISMATCH"
MISSING_CURRENT_CALIBRATION_DIGEST = "MISSING_CURRENT_CALIBRATION_DIGEST"
MISSING_CURRENT_CALIBRATION_EPOCH = "MISSING_CURRENT_CALIBRATION_EPOCH"
INVALID_CURRENT_CALIBRATION_DIGEST = "INVALID_CURRENT_CALIBRATION_DIGEST"
INVALID_CURRENT_CALIBRATION_EPOCH = "INVALID_CURRENT_CALIBRATION_EPOCH"

_HEX_64 = re.compile(r"[0-9a-f]{64}\Z")


class AcceptanceRefusal(ValueError):
    """Deterministic fail-closed error with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}")


def canonical(value: Any) -> str:
    """Return byte-stable JSON, rejecting non-standard NaN/Infinity values."""

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise AcceptanceRefusal("INVALID_INPUT", f"{name} must be a mapping")
    return value


def _digest(value: Any, invalid_reason: str, name: str) -> str:
    if type(value) is not str or _HEX_64.fullmatch(value) is None:
        raise AcceptanceRefusal(
            invalid_reason, f"{name} must be exactly 64 lowercase hexadecimal characters"
        )
    return value


def _epoch(value: Any, invalid_reason: str, name: str) -> int:
    if type(value) is not int or value < 0:
        raise AcceptanceRefusal(
            invalid_reason, f"{name} must be a non-negative integer"
        )
    return value


def manifest_digest(manifest: Mapping[str, Any]) -> str:
    """Hash every manifest field except its self-referential digest field.

    Calibration fields are consequently part of the M06 manifest integrity
    digest as well as being compared independently with the current report.
    """

    _mapping(manifest, "manifest")
    try:
        payload = {key: value for key, value in manifest.items() if key != MANIFEST_DIGEST_FIELD}
        if not payload:
            raise AcceptanceRefusal("EMPTY_MANIFEST", "manifest payload must not be empty")
        return sha256_text(canonical(payload))
    except AcceptanceRefusal:
        raise
    except (TypeError, ValueError) as exc:
        raise AcceptanceRefusal(
            "INVALID_MANIFEST", "manifest payload must be canonical JSON"
        ) from exc


def build_bound_manifest(
    current_report: Mapping[str, Any],
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a test/integration manifest bound to the supplied current report."""

    report = _mapping(current_report, "current_report")
    body = _mapping(payload, "payload")
    if MANIFEST_DIGEST_FIELD in body:
        raise AcceptanceRefusal(
            "INVALID_MANIFEST", "payload must not predeclare manifest_sha256"
        )
    if CALIBRATION_DIGEST_FIELD in body or CALIBRATION_EPOCH_FIELD in body:
        raise AcceptanceRefusal(
            "INVALID_MANIFEST", "payload must not predeclare calibration binding fields"
        )
    if REPORT_DIGEST_FIELD not in report:
        raise AcceptanceRefusal(
            MISSING_CURRENT_CALIBRATION_DIGEST, "current report has no receipt digest"
        )
    if REPORT_EPOCH_FIELD not in report:
        raise AcceptanceRefusal(
            MISSING_CURRENT_CALIBRATION_EPOCH, "current report has no epoch"
        )
    manifest = dict(body)
    manifest[CALIBRATION_DIGEST_FIELD] = _digest(
        report[REPORT_DIGEST_FIELD],
        INVALID_CURRENT_CALIBRATION_DIGEST,
        REPORT_DIGEST_FIELD,
    )
    manifest[CALIBRATION_EPOCH_FIELD] = _epoch(
        report[REPORT_EPOCH_FIELD], INVALID_CURRENT_CALIBRATION_EPOCH, REPORT_EPOCH_FIELD
    )
    manifest[MANIFEST_DIGEST_FIELD] = manifest_digest(manifest)
    return manifest


def validate_calibration_binding(
    manifest: Mapping[str, Any], current_report: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the exact binding, or refuse before any M06 acceptance effect."""

    manifest = _mapping(manifest, "manifest")
    report = _mapping(current_report, "current_report")

    # Manifest omissions are distinct and never replaced with report defaults.
    if CALIBRATION_DIGEST_FIELD not in manifest:
        raise AcceptanceRefusal(
            MISSING_CALIBRATION_RECEIPT_DIGEST,
            f"manifest must carry {CALIBRATION_DIGEST_FIELD}",
        )
    if CALIBRATION_EPOCH_FIELD not in manifest:
        raise AcceptanceRefusal(
            MISSING_CALIBRATION_EPOCH, f"manifest must carry {CALIBRATION_EPOCH_FIELD}"
        )
    supplied_digest = _digest(
        manifest[CALIBRATION_DIGEST_FIELD],
        INVALID_CALIBRATION_RECEIPT_DIGEST,
        CALIBRATION_DIGEST_FIELD,
    )
    supplied_epoch = _epoch(
        manifest[CALIBRATION_EPOCH_FIELD], INVALID_CALIBRATION_EPOCH, CALIBRATION_EPOCH_FIELD
    )

    if REPORT_DIGEST_FIELD not in report:
        raise AcceptanceRefusal(
            MISSING_CURRENT_CALIBRATION_DIGEST, "current report has no receipt digest"
        )
    if REPORT_EPOCH_FIELD not in report:
        raise AcceptanceRefusal(
            MISSING_CURRENT_CALIBRATION_EPOCH, "current report has no epoch"
        )
    current_digest = _digest(
        report[REPORT_DIGEST_FIELD],
        INVALID_CURRENT_CALIBRATION_DIGEST,
        REPORT_DIGEST_FIELD,
    )
    current_epoch = _epoch(
        report[REPORT_EPOCH_FIELD], INVALID_CURRENT_CALIBRATION_EPOCH, REPORT_EPOCH_FIELD
    )

    if supplied_digest != current_digest:
        raise AcceptanceRefusal(
            CALIBRATION_RECEIPT_DIGEST_MISMATCH,
            "manifest calibration receipt is not the current M02 receipt",
        )
    if supplied_epoch != current_epoch:
        reason = (
            STALE_CALIBRATION_RECEIPT
            if supplied_epoch < current_epoch
            else CALIBRATION_EPOCH_MISMATCH
        )
        raise AcceptanceRefusal(
            reason, "manifest calibration epoch does not match the current report"
        )
    return {
        CALIBRATION_DIGEST_FIELD: supplied_digest,
        CALIBRATION_EPOCH_FIELD: supplied_epoch,
    }


def accept_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Minimal M06 delegate: verify the declared digest, never its calibration."""

    manifest = _mapping(manifest, "manifest")
    if MANIFEST_DIGEST_FIELD not in manifest:
        raise AcceptanceRefusal(
            "MISSING_MANIFEST_DIGEST", f"manifest must carry {MANIFEST_DIGEST_FIELD}"
        )
    declared = _digest(
        manifest[MANIFEST_DIGEST_FIELD], "INVALID_MANIFEST_DIGEST", MANIFEST_DIGEST_FIELD
    )
    actual = manifest_digest(manifest)
    if declared != actual:
        raise AcceptanceRefusal(
            "MANIFEST_DIGEST_MISMATCH", "declared M06 manifest digest is incorrect"
        )
    return {"accepted": True, MANIFEST_DIGEST_FIELD: declared}


def current_candidate_manifest_acceptance(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Reproduce the pre-fix candidate: calibration binding is wholly ignored."""

    return accept_manifest(manifest)


def acceptance_caller(
    manifest: Mapping[str, Any],
    current_report: Mapping[str, Any],
    *,
    manifest_acceptance: Callable[[Mapping[str, Any]], Mapping[str, Any]] = accept_manifest,
) -> dict[str, Any]:
    """Validate current M02 calibration, then invoke M06 exactly once.

    ``manifest_acceptance`` is the integration seam for the future real M06
    callable.  It must return a mapping with ``accepted is True`` and the same
    manifest digest.  No success receipt is emitted otherwise.
    """

    if not callable(manifest_acceptance):
        raise AcceptanceRefusal("INVALID_DELEGATE", "manifest_acceptance must be callable")
    binding = validate_calibration_binding(manifest, current_report)
    verified = accept_manifest(manifest)
    m06_receipt = (
        verified
        if manifest_acceptance is accept_manifest
        else manifest_acceptance(manifest)
    )
    if not isinstance(m06_receipt, Mapping) or m06_receipt.get("accepted") is not True:
        raise AcceptanceRefusal(
            "MANIFEST_NOT_ACCEPTED", "M06 did not return an accepted manifest receipt"
        )
    if m06_receipt.get(MANIFEST_DIGEST_FIELD) != manifest.get(MANIFEST_DIGEST_FIELD):
        raise AcceptanceRefusal(
            "ACCEPTANCE_MANIFEST_DIGEST_MISMATCH",
            "M06 receipt does not carry the accepted manifest digest",
        )
    # The local verification above runs before a custom delegate too, so a
    # synthetic delegate cannot invent success over a tampered manifest.
    return {
        "schema": SCHEMA,
        "accepted": True,
        CALIBRATION_DIGEST_FIELD: binding[CALIBRATION_DIGEST_FIELD],
        CALIBRATION_EPOCH_FIELD: binding[CALIBRATION_EPOCH_FIELD],
        MANIFEST_DIGEST_FIELD: manifest[MANIFEST_DIGEST_FIELD],
        "m06_receipt": dict(m06_receipt),
    }


def run_acceptance_journey(
    manifest: Mapping[str, Any], current_report: Mapping[str, Any]
) -> dict[str, Any]:
    """One-call M02-report -> M06-caller journey used by integration tests."""

    receipt = acceptance_caller(manifest, current_report)
    return {
        "accepted": True,
        "calibration_receipt_sha256": receipt[CALIBRATION_DIGEST_FIELD],
        "manifest_sha256": receipt[MANIFEST_DIGEST_FIELD],
        "acceptance_receipt": receipt,
    }


__all__ = [
    "AcceptanceRefusal",
    "CALIBRATION_DIGEST_FIELD",
    "CALIBRATION_EPOCH_FIELD",
    "CALIBRATION_EPOCH_MISMATCH",
    "CALIBRATION_RECEIPT_DIGEST_MISMATCH",
    "INVALID_CALIBRATION_EPOCH",
    "INVALID_CALIBRATION_RECEIPT_DIGEST",
    "MANIFEST_DIGEST_FIELD",
    "MISSING_CALIBRATION_EPOCH",
    "MISSING_CALIBRATION_RECEIPT_DIGEST",
    "STALE_CALIBRATION_RECEIPT",
    "accept_manifest",
    "acceptance_caller",
    "build_bound_manifest",
    "canonical",
    "current_candidate_manifest_acceptance",
    "manifest_digest",
    "run_acceptance_journey",
    "sha256_text",
    "validate_calibration_binding",
]
