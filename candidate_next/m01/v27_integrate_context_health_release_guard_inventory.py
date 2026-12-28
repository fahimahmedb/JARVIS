"""V27-M01 integration gate: context health + drop-in guard + release inventory.

One entry point (:func:`evaluate_release_gate`) aggregates the three existing
M01 candidates into a single fail-closed release gate (PRODUCT:F05,
PRODUCT:F06):

* :mod:`v27_m01_context_health_release_readiness` -- REUSED as the base
  composer (frontier + host-health + guard verdict + evidence-annotated
  inventory); its typed ``ReadinessInputError`` / ``InventoryError`` refusals
  propagate unchanged,
* :mod:`v27_systemd_dropin_guard` -- the caller supplies a real
  ``Report.to_payload()``; this gate does not merely trust the claimed
  ``verdict``: it *re-derives* the verdict and counts from the payload
  findings/rejections, so a tampered or downgraded guard report can never emit
  a ready status,
* :mod:`release_inventory` -- REUSED for manifest validation, digest binding
  and hashing; on top of it an independent ``inventory_verification`` gate
  cross-checks the built inventory against a caller-declared expected-file
  set (path + digest).

Acceptance mapping (SFD V27-AI-M01-INTEGRATE-CONTEXT-HEALTH-R):

* "Release readiness aggregates context health, dropin guard, and inventory
  into one gate" -- :func:`evaluate_release_gate` returns one report whose
  ``ready`` is true only when all five gates pass together
  (``context_budget``, ``host_health``, ``dropin_guard``,
  ``guard_integrity``, ``inventory_verification``).
* "Cross-module test proves missing dropin guard blocks readiness with
  inventory trace" -- ``guard_report=None`` fails both ``dropin_guard`` and
  ``guard_integrity`` closed, while ``inventory_trace`` (path + sha256 +
  containment per artifact) is still emitted for audit.
* "Inventory mismatch cannot be waived by healthy context telemetry" -- a
  manifest whose content contradicts its declared digest raises the reused
  ``InventoryError`` (no report at all, whatever the telemetry says), and a
  divergence between the inventory and the expected-file set fails
  ``inventory_verification`` even with OK/NOMINAL health and a PASS guard.
* "Dropin guard failure must fail closed and not emit ready status" -- any
  non-PASS real guard verdict blocks through the reused guard gate, and a
  guard payload *claiming* PASS while its findings/rejections say otherwise
  (or with tampered counts, a wrong schema, or ``systemctl_executed`` true)
  fails ``guard_integrity``: readiness is never ``True``.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, deterministic,
no network, no subprocess, no filesystem access, no production mutation, no
secrets; ``release_inventory.emit_scratch`` is never called. Hashing uses the
same canonical/SHA-256 semantics as ``jarvis.core`` (reused from
``release_inventory``).

References: PRODUCT:F05 (release-gate integration), PRODUCT:F06 (inventory /
supply-chain binding). DEV candidate only: not product-qualified.
"""
from __future__ import annotations

import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
    import v27_m01_context_health_release_readiness as chrr
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri
    import v27_m01_context_health_release_readiness as chrr

SCHEMA = "jarvis.m01.integrate_context_health_release_guard_inventory/1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06")

canonical = ri.canonical
digest = ri.digest

# Full gate set: the three reused composer gates + the two integration gates.
GATE_GUARD_INTEGRITY = "guard_integrity"
GATE_INVENTORY_VERIFICATION = "inventory_verification"
INTEGRATED_GATES = tuple(chrr.GATES) + (GATE_GUARD_INTEGRITY, GATE_INVENTORY_VERIFICATION)

# Mirrored from v27_systemd_dropin_guard (payload consumer, not an importer of
# its analysis code, so the guard stays an independent evidence source).
GUARD_SCHEMA = "jarvis.v27_systemd_dropin_guard/1"
GUARD_VERDICT_PASS = "PASS"
GUARD_VERDICT_WARN = "WARN"
GUARD_VERDICT_BLOCK = "BLOCK"
GUARD_VERDICT_REJECT = "REJECT"
GUARD_VERDICTS = (GUARD_VERDICT_PASS, GUARD_VERDICT_WARN, GUARD_VERDICT_BLOCK, GUARD_VERDICT_REJECT)
SEVERITY_BLOCK = "block"
SEVERITY_WARN = "warn"
GUARD_SYSTEMCTL_EXECUTED = False
GUARD_COUNT_KEYS = ("units", "findings", "blocks", "warnings", "rejections")

# Stable gate-failure reasons (this module's part of the shared namespace).
REASON_MISSING_EVIDENCE = chrr.REASON_MISSING_EVIDENCE  # "MISSING_EVIDENCE"
REASON_GUARD_INTEGRITY = "GUARD_INTEGRITY"
REASON_INVENTORY_MISMATCH = "INVENTORY_MISMATCH"
ERROR_INVALID_EXPECTED = "INVALID_EXPECTED_FILES"

# Inventory-verification issue kinds (recorded in the gate for the audit trail).
ISSUE_MISSING_ENTRY = "MISSING_INVENTORY_ENTRY"
ISSUE_DIGEST_MISMATCH = "DIGEST_MISMATCH"
ISSUE_UNEXPECTED_ENTRY = "UNEXPECTED_INVENTORY_ENTRY"


class IntegrationInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Guard integrity: independently re-derive what the drop-in guard really found.
# ---------------------------------------------------------------------------

def derive_guard_state(payload: Mapping) -> tuple[str, dict, list[str]]:
    """Re-derive ``(verdict, counts, issues)`` from a guard payload's content.

    The derived verdict follows the guard's own ``Report.verdict`` rules: any
    structural rejection is ``REJECT``, any block-severity finding is
    ``BLOCK``, any other finding is ``WARN``, nothing is ``PASS``. Issues list
    every way the payload's claims (verdict, counts, schema,
    ``systemctl_executed``) diverge from its content; an empty list means the
    payload is self-consistent.
    """
    issues: list[str] = []
    if payload.get("schema") != GUARD_SCHEMA:
        issues.append(f"GUARD_SCHEMA_MISMATCH: expected {GUARD_SCHEMA!r}")
    if payload.get("systemctl_executed") is not GUARD_SYSTEMCTL_EXECUTED:
        issues.append("GUARD_SYSTEMCTL_EXECUTED: guard must never run systemctl")

    findings = payload.get("findings")
    rejections = payload.get("rejections")
    units = payload.get("units")
    if findings is None:
        findings = []
    if rejections is None:
        rejections = []
    if units is None:
        units = []
    if not isinstance(findings, list) or not isinstance(rejections, list) or not isinstance(units, list):
        issues.append("GUARD_PAYLOAD_MALFORMED: findings/rejections/units must be lists")
        findings = [f for f in findings if isinstance(f, Mapping)] if isinstance(findings, list) else []
        rejections = [r for r in rejections if isinstance(r, Mapping)] if isinstance(rejections, list) else []
        units = units if isinstance(units, list) else []
    findings = [f for f in findings if isinstance(f, Mapping)]
    rejections = [r for r in rejections if isinstance(r, Mapping)]

    if rejections:
        derived = GUARD_VERDICT_REJECT
    elif any(f.get("severity") == SEVERITY_BLOCK for f in findings):
        derived = GUARD_VERDICT_BLOCK
    elif findings:
        derived = GUARD_VERDICT_WARN
    else:
        derived = GUARD_VERDICT_PASS

    counts = {
        "units": len(units),
        "findings": len(findings),
        "blocks": sum(1 for f in findings if f.get("severity") == SEVERITY_BLOCK),
        "warnings": sum(1 for f in findings if f.get("severity") == SEVERITY_WARN),
        "rejections": len(rejections),
    }

    claimed_verdict = payload.get("verdict")
    if not isinstance(claimed_verdict, str) or claimed_verdict not in GUARD_VERDICTS:
        issues.append(f"GUARD_CLAIMED_VERDICT_UNKNOWN: {claimed_verdict!r}")
    elif claimed_verdict != derived:
        issues.append(
            f"GUARD_VERDICT_MISMATCH: claimed {claimed_verdict!r}, content derives {derived!r}"
        )

    claimed_counts = payload.get("counts")
    if not isinstance(claimed_counts, Mapping):
        issues.append("GUARD_COUNTS_MISSING: payload does not carry counts to verify")
    else:
        for key in GUARD_COUNT_KEYS:
            value = claimed_counts.get(key)
            if isinstance(value, bool) or not isinstance(value, int):
                issues.append(f"GUARD_COUNTS_MISMATCH: {key} claimed {value!r}, derived {counts[key]!r}")
            elif value != counts[key]:
                issues.append(f"GUARD_COUNTS_MISMATCH: {key} claimed {value}, derived {counts[key]}")
    return derived, counts, issues


def _gate_guard_integrity(payload: Any) -> dict:
    """Fail closed unless the guard payload honestly reflects its own content."""
    if payload is None:
        return _failed(
            REASON_MISSING_EVIDENCE,
            "no systemd drop-in guard report supplied (guard cannot be trusted absent)",
        )
    if not isinstance(payload, Mapping):
        raise IntegrationInputError(
            chrr.ERROR_INVALID_GUARD, f"guard report must be a mapping, got {type(payload).__name__}"
        )
    derived, counts, issues = derive_guard_state(payload)
    if issues:
        return _failed(REASON_GUARD_INTEGRITY, "; ".join(issues))
    return _passed(
        f"guard payload is self-consistent (verdict {derived}, counts {canonical(counts)})"
    )


# ---------------------------------------------------------------------------
# Inventory verification: cross-check the built inventory against expectations.
# ---------------------------------------------------------------------------

def _normalize_expected(expected_files: Any) -> dict[str, str | None] | None:
    """Normalize a caller-declared expected-file set to ``{path: sha256|None}``.

    Accepts ``None`` (presence of a valid inventory is all that is checked), a
    mapping ``path -> sha256 | None``, or an iterable of path strings and/or
    ``{"path": ..., "sha256": ...}`` entries. Structurally invalid input is
    refused with :class:`IntegrationInputError`; invalid paths keep raising
    the reused ``InventoryError`` (REUSE > BUILD).
    """
    if expected_files is None:
        return None
    if isinstance(expected_files, Mapping):
        items: Iterable[Any] = expected_files.items()

        def _extract(item: Any) -> tuple[Any, Any]:
            path, sha = item
            return path, sha
    elif isinstance(expected_files, (list, tuple)):
        items = expected_files

        def _extract(item: Any) -> tuple[Any, Any]:
            if isinstance(item, str):
                return item, None
            if isinstance(item, Mapping):
                return item.get("path"), item.get("sha256", item.get("digest"))
            raise IntegrationInputError(
                ERROR_INVALID_EXPECTED, f"expected entry must be a string or mapping, got {type(item).__name__}"
            )
    else:
        raise IntegrationInputError(
            ERROR_INVALID_EXPECTED,
            f"expected_files must be a mapping or a list, got {type(expected_files).__name__}",
        )

    normalized: dict[str, str | None] = {}
    for index, item in enumerate(items):
        raw_path, raw_sha = _extract(item)
        if raw_path is None or not isinstance(raw_path, str) or raw_path.strip() == "":
            raise IntegrationInputError(
                ERROR_INVALID_EXPECTED, f"expected entry {index} has no usable path: {raw_path!r}"
            )
        path = ri.normalize_path(raw_path)
        if raw_sha is None:
            sha = None
        elif isinstance(raw_sha, str) and raw_sha.strip() == "":
            sha = None
        else:
            try:
                sha = ri._normalize_digest(raw_sha)
            except ri.InventoryError:
                raise IntegrationInputError(
                    ERROR_INVALID_EXPECTED, f"expected entry {path!r} carries a non-sha256 digest: {raw_sha!r}"
                ) from None
        if path in normalized:
            raise IntegrationInputError(ERROR_INVALID_EXPECTED, f"duplicate expected path {path!r}")
        normalized[path] = sha
    return normalized


def verify_inventory(inventory: Mapping, expected: Mapping[str, str | None]) -> list[dict]:
    """Return every divergence between ``inventory`` and the expected set.

    Issues are stable dicts ``{"kind", "path", ...}`` sorted by (kind, path):
    missing entries, digest mismatches and unexpected entries all count as
    mismatches -- a release artifact set is verified in both directions.
    """
    records = {record["path"]: record for record in inventory["files"]}
    issues: list[dict] = []
    for path in sorted(expected):
        expected_sha = expected[path]
        record = records.get(path)
        if record is None:
            issues.append({"kind": ISSUE_MISSING_ENTRY, "path": path, "expected_sha256": expected_sha})
        elif expected_sha is not None and record["sha256"] != expected_sha:
            issues.append(
                {"kind": ISSUE_DIGEST_MISMATCH, "path": path, "expected_sha256": expected_sha,
                 "actual_sha256": record["sha256"]}
            )
    for path in sorted(records):
        if path not in expected:
            issues.append(
                {"kind": ISSUE_UNEXPECTED_ENTRY, "path": path, "actual_sha256": records[path]["sha256"]}
            )
    issues.sort(key=lambda issue: (issue["kind"], issue["path"]))
    return issues


def _gate_inventory_verification(inventory: Mapping, expected: Mapping[str, str | None] | None) -> dict:
    """Cross-check gate: a mismatch is a mismatch, no telemetry can waive it."""
    if expected is None:
        gate = _passed(
            f"inventory is internally consistent ({inventory['counts']['total']} artifact(s)); "
            "no expected-file set declared"
        )
        gate["issues"] = []
        return gate
    issues = verify_inventory(inventory, expected)
    gate = _passed(f"inventory matches the declared expected set ({len(expected)} file(s))") \
        if not issues else _failed(
            REASON_INVENTORY_MISMATCH,
            "; ".join(f"{issue['kind']}:{issue['path']}" for issue in issues),
        )
    gate["issues"] = issues
    return gate


# ---------------------------------------------------------------------------
# Single integration gate.
# ---------------------------------------------------------------------------

def evaluate_release_gate(
    manifest: Any,
    *,
    health_snapshot: Any = None,
    guard_report: Any = None,
    frontier_report: Any = None,
    expected_files: Any = None,
) -> dict:
    """Aggregate context health, drop-in guard and inventory into one gate.

    ``manifest``, ``health_snapshot``, ``guard_report`` and
    ``frontier_report`` are consumed by the REUSED
    :func:`v27_m01_context_health_release_readiness.assess_release_readiness`
    (typed refusals propagate: a manifest whose content contradicts its
    declared digest raises ``release_inventory.InventoryError`` and yields no
    report at all -- there is nothing to waive). ``expected_files`` optionally
    declares the artifact set the inventory must match exactly.

    Returns one report with ``ready`` (true only when all five gates pass),
    ``blocking_gates``, the five per-gate records, an ``inventory_trace``
    (path + sha256 + containment per artifact, always emitted -- including
    when the gate blocks), the composed ``inventory_sha256`` bindings and an
    exact ``gate_sha256``.
    """
    expected = _normalize_expected(expected_files)

    # REUSE: the base composer validates the manifest (InventoryError),
    # evaluates the frontier / host-health / guard-verdict gates and binds
    # per-artifact evidence. It never fails open on missing evidence.
    base = chrr.assess_release_readiness(
        manifest,
        frontier_report=frontier_report,
        health_snapshot=health_snapshot,
        guard_report=guard_report,
    )
    inventory = base["inventory"]

    gates: dict[str, dict] = {name: dict(record) for name, record in base["gates"].items()}
    gates[GATE_GUARD_INTEGRITY] = _gate_guard_integrity(guard_report)
    gates[GATE_INVENTORY_VERIFICATION] = _gate_inventory_verification(inventory, expected)

    blocking = [name for name in INTEGRATED_GATES if not gates[name]["passed"]]
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking,
        "blocking_gates": blocking,
        "gates": gates,
        "base_ready": base["ready"],
        "base_blocking_gates": list(base["blocking_gates"]),
        "base_readiness_sha256": base["readiness_sha256"],
        "inventory_trace": [
            {
                "path": record["path"],
                "sha256": record["sha256"],
                "size": record["size"],
                "source_version": record["source_version"],
                "containment": record["containment"],
            }
            for record in inventory["files"]
        ],
        "inventory_sha256": inventory["inventory_sha256"],
        "base_inventory_sha256": inventory["base_inventory_sha256"],
        "inventory_counts": dict(inventory["counts"]),
    }
    report["gate_sha256"] = gate_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def gate_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the gate report (``gate_sha256`` excluded)."""
    payload = {key: value for key, value in report.items() if key != "gate_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_gate_ready(report: Mapping) -> bool:
    """True only when every integrated gate passed; never for degraded reports."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a gate report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "INTEGRATED_GATES",
    "GATE_GUARD_INTEGRITY",
    "GATE_INVENTORY_VERIFICATION",
    "GUARD_SCHEMA",
    "GUARD_VERDICTS",
    "REASON_MISSING_EVIDENCE",
    "REASON_GUARD_INTEGRITY",
    "REASON_INVENTORY_MISMATCH",
    "ERROR_INVALID_EXPECTED",
    "ISSUE_MISSING_ENTRY",
    "ISSUE_DIGEST_MISMATCH",
    "ISSUE_UNEXPECTED_ENTRY",
    "IntegrationInputError",
    "derive_guard_state",
    "verify_inventory",
    "evaluate_release_gate",
    "gate_hash",
    "is_gate_ready",
    "export_json",
    "canonical",
    "digest",
]
