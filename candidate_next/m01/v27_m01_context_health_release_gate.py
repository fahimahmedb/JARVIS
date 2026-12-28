"""V27-M01 context / host-health / release-inventory readiness gate (DEV candidate).

Integrates the three existing M01 candidates into one deterministic, fail-closed
release-readiness decision (PRODUCT:F01):

* :mod:`v27_context_budget_frontier` -- caller-supplied frontier report; the gate
  requires an ``ADMISSIBLE`` status, a non-empty frontier and its evidence hash.
* :mod:`v27_host_health_telemetry`    -- caller-supplied host-health snapshot;
  the gate requires ``OK`` + ``NOMINAL`` with a bound ``snapshot_sha256``. Any
  missing or stale probe (``UNKNOWN`` status) blocks readiness; an additional
  optional ``now`` re-checks snapshot freshness against ``max_telemetry_age_s``.
* :mod:`release_inventory`            -- REUSED to build/validate the release
  inventory from a caller-provided module manifest (source + hash + version).
  The manifest must carry the module records for each integrated module; the
  resulting inventory binds the module version and SHA-256 to each gate
  decision. A manifest error, absent module evidence or an expected hash
  mismatch fails the inventory gate closed with an explicit reason.

Acceptance mapping (SFD V27-AI-M01-M01-CONTEXT-HEALTH-RELEASE):

* "release readiness gate consumes context budget and host health telemetry and
  emits deterministic pass or fail with evidence" -- :func:`evaluate_gate`
  returns ``verdict`` ``PASS``/``FAIL``, ``ready``, per-gate records with
  evidence, ``gate_inventory`` and an exact ``gate_sha256``.
* "release inventory records module versions and hashes for each gate decision"
  -- every gate record carries ``module``, ``module_version``, ``module_sha256``
  and ``decision_sha256``; ``gate_inventory`` lists the same bindings.
* "missing or stale telemetry blocks readiness instead of defaulting to pass" --
  absent snapshots, ``UNKNOWN`` snapshots (including ``STALE_PROBE``) and
  snapshots older than the allowed age fail the host-health gate.
* "release inventory mismatch or absent evidence fails closed with explicit
  reason" -- absent manifest/modules (``MISSING_EVIDENCE`` /
  ``INVENTORY_ABSENT_MODULE``), a manifest refusal (inventory error reason) or
  an expectation mismatch (``INVENTORY_MISMATCH``) block readiness.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib-first Python, a deterministic
function of its arguments; no network, no subprocess, no filesystem write, no
production mutation, no secrets. No qualification claim (not product/native).

References: PRODUCT:F01 (release gate composition), PRODUCT:F25
(observability/recovery), PRODUCT:F26 (supply chain: checksums, pinned
versions), INT:INT03 (minimal sufficient deterministic method).
"""
from __future__ import annotations

import math
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
    import v27_context_budget_frontier as cbf
    import v27_host_health_telemetry as hh
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri
    import v27_context_budget_frontier as cbf
    import v27_host_health_telemetry as hh

SCHEMA = "jarvis.m01.context_health_release_gate/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F25", "PRODUCT:F26", "INT:INT03")

canonical = ri.canonical
digest = ri.digest

# Gates and the module file inventoried for each gate decision.
GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"
GATE_RELEASE_INVENTORY = "release_inventory"
GATES = (GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH, GATE_RELEASE_INVENTORY)

MODULE_CONTEXT_BUDGET = "v27_context_budget_frontier.py"
MODULE_HOST_HEALTH = "v27_host_health_telemetry.py"
MODULE_RELEASE_INVENTORY = "release_inventory.py"
REQUIRED_MODULES = {
    GATE_CONTEXT_BUDGET: MODULE_CONTEXT_BUDGET,
    GATE_HOST_HEALTH: MODULE_HOST_HEALTH,
    GATE_RELEASE_INVENTORY: MODULE_RELEASE_INVENTORY,
}

MODULE_SCHEMAS = {
    GATE_CONTEXT_BUDGET: cbf.SCHEMA,
    GATE_HOST_HEALTH: hh.SCHEMA,
    GATE_RELEASE_INVENTORY: ri.SCHEMA,
}

DEFAULT_MAX_TELEMETRY_AGE_S = hh.DEFAULT_STALE_AFTER_S

# Stable gate-failure reasons.
REASON_MISSING_EVIDENCE = "MISSING_EVIDENCE"
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_TELEMETRY_UNKNOWN = "TELEMETRY_UNKNOWN"
REASON_TELEMETRY_STALE = "TELEMETRY_STALE"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_INVENTORY_ABSENT_MODULE = "INVENTORY_ABSENT_MODULE"
REASON_INVENTORY_MISMATCH = "INVENTORY_MISMATCH"

# Stable structural-refusal reasons.
ERROR_INVALID_MANIFEST = "INVALID_MANIFEST"
ERROR_INVALID_FRONTIER = "INVALID_FRONTIER"
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_INVALID_EXPECTATIONS = "INVALID_EXPECTATIONS"
ERROR_INVALID_CLOCK = "INVALID_CLOCK"

_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")


class GateInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX64.match(value))


def _validate_gate_args(
    now: Any, max_telemetry_age_s: Any, expected_inventory_sha256: Any, expected_modules: Any
) -> tuple[float | None, float, str | None, Mapping | None]:
    if now is not None:
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            raise GateInputError(ERROR_INVALID_CLOCK, "now must be a finite number when supplied")
        now = float(now)
    if (
        isinstance(max_telemetry_age_s, bool)
        or not isinstance(max_telemetry_age_s, (int, float))
        or not math.isfinite(max_telemetry_age_s)
        or max_telemetry_age_s < 0
    ):
        raise GateInputError(ERROR_INVALID_CLOCK, "max_telemetry_age_s must be a finite non-negative number")
    max_telemetry_age_s = float(max_telemetry_age_s)

    if expected_inventory_sha256 is not None:
        if not _is_hex64(expected_inventory_sha256):
            raise GateInputError(ERROR_INVALID_EXPECTATIONS, "expected_inventory_sha256 must be a 64-hex sha256")
        expected_inventory_sha256 = expected_inventory_sha256.lower()

    if expected_modules is not None:
        if not isinstance(expected_modules, Mapping):
            raise GateInputError(ERROR_INVALID_EXPECTATIONS, "expected_modules must be a mapping")
        for name, expectation in expected_modules.items():
            if not isinstance(name, str) or not name:
                raise GateInputError(ERROR_INVALID_EXPECTATIONS, "expected_modules keys must be non-empty strings")
            if isinstance(expectation, str):
                if not _is_hex64(expectation):
                    raise GateInputError(ERROR_INVALID_EXPECTATIONS, f"expected sha256 for {name} is not 64-hex")
            elif isinstance(expectation, Mapping):
                sha = expectation.get("sha256", expectation.get("module_sha256"))
                if sha is not None and not _is_hex64(sha):
                    raise GateInputError(ERROR_INVALID_EXPECTATIONS, f"expected sha256 for {name} is not 64-hex")
                version = expectation.get("source_version", expectation.get("version"))
                if version is not None and (not isinstance(version, str) or not version.strip()):
                    raise GateInputError(ERROR_INVALID_EXPECTATIONS, f"expected version for {name} must be a non-empty string")
                if sha is None and version is None:
                    raise GateInputError(ERROR_INVALID_EXPECTATIONS, f"expectation for {name} carries neither sha256 nor version")
            else:
                raise GateInputError(ERROR_INVALID_EXPECTATIONS, f"expectation for {name} must be a sha256 string or mapping")
        expected_modules = dict(expected_modules)

    return now, max_telemetry_age_s, expected_inventory_sha256, expected_modules


# ---------------------------------------------------------------------------
# Context budget frontier gate.
# ---------------------------------------------------------------------------
def _gate_context_budget(frontier_report: Any) -> tuple[dict, dict]:
    if frontier_report is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no context budget frontier report supplied"),
            {"status": None, "frontier_size": None, "frontier_sha256": None},
        )
    if not isinstance(frontier_report, Mapping):
        raise GateInputError(ERROR_INVALID_FRONTIER, f"frontier report must be a mapping, got {type(frontier_report).__name__}")
    status = frontier_report.get("status")
    if not isinstance(status, str):
        raise GateInputError(ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = frontier_report.get("frontier")
    if not isinstance(frontier, list):
        raise GateInputError(ERROR_INVALID_FRONTIER, "frontier report must carry a list frontier")
    sha = frontier_report.get("frontier_sha256")
    if sha is not None and not isinstance(sha, str):
        raise GateInputError(ERROR_INVALID_FRONTIER, "frontier_sha256 must be a string")
    specific = {"status": status, "frontier_size": len(frontier), "frontier_sha256": sha}
    if status != cbf.STATUS_ADMISSIBLE:
        return (
            _failed(
                REASON_FRONTIER_NOT_ADMISSIBLE,
                f"frontier status {status!r} has no admissible point under the configured ceilings",
            ),
            specific,
        )
    if not frontier:
        return (
            _failed(REASON_FRONTIER_EMPTY, "frontier report is admissible-status but carries an empty frontier"),
            specific,
        )
    if not _is_hex64(sha):
        return (
            _failed(REASON_MISSING_EVIDENCE, "frontier report carries no valid frontier_sha256 evidence hash"),
            specific,
        )
    return (_passed(f"frontier carries {len(frontier)} admissible point(s)"), specific)


# ---------------------------------------------------------------------------
# Host health telemetry gate.
# ---------------------------------------------------------------------------
def _unknown_reasons(snapshot: Mapping) -> list[dict]:
    raw = snapshot.get("unknown_reasons")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise GateInputError(ERROR_INVALID_HEALTH, "health unknown_reasons must be a list")
    reasons: list[dict] = []
    for item in raw:
        if not isinstance(item, Mapping):
            raise GateInputError(ERROR_INVALID_HEALTH, "each health unknown reason must be a mapping")
        probe = item.get("probe")
        reason = item.get("reason")
        if not isinstance(reason, str):
            raise GateInputError(ERROR_INVALID_HEALTH, "health unknown reason code must be a string")
        reasons.append({"probe": probe, "reason": reason})
    reasons.sort(key=lambda item: (str(item.get("probe")), str(item.get("reason"))))
    return reasons


def _health_breaches(snapshot: Mapping) -> list[dict]:
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if not isinstance(factors, list):
        return breaches
    for factor in factors:
        if not isinstance(factor, Mapping):
            continue
        if factor.get("tier") not in (hh.TIER_ELEVATED, hh.TIER_CRITICAL):
            continue
        breaches.append({
            "dimension": factor.get("dimension"),
            "value": factor.get("value"),
            "tier": factor.get("tier"),
            "elevated_at": factor.get("elevated_at"),
            "critical_at": factor.get("critical_at"),
        })
    breaches.sort(key=lambda item: str(item.get("dimension")))
    return breaches


def _gate_host_health(
    health_snapshot: Any, now: float | None, max_telemetry_age_s: float
) -> tuple[dict, dict]:
    if health_snapshot is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no host health telemetry snapshot supplied"),
            {
                "status": None,
                "tier": None,
                "snapshot_sha256": None,
                "observed_at": None,
                "age_s": None,
                "unknown_reasons": [],
                "breaches": [],
            },
        )
    if not isinstance(health_snapshot, Mapping):
        raise GateInputError(ERROR_INVALID_HEALTH, f"health snapshot must be a mapping, got {type(health_snapshot).__name__}")
    status = health_snapshot.get("status")
    if not isinstance(status, str):
        raise GateInputError(ERROR_INVALID_HEALTH, "health status must be a string")
    tier = health_snapshot.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise GateInputError(ERROR_INVALID_HEALTH, "health tier must be a string or None")
    sha = health_snapshot.get("snapshot_sha256")
    if sha is not None and not isinstance(sha, str):
        raise GateInputError(ERROR_INVALID_HEALTH, "snapshot_sha256 must be a string")
    observed_at = health_snapshot.get("observed_at")
    if observed_at is not None and (
        isinstance(observed_at, bool) or not isinstance(observed_at, (int, float)) or not math.isfinite(observed_at)
    ):
        raise GateInputError(ERROR_INVALID_HEALTH, "health observed_at must be a finite number or None")

    unknown = _unknown_reasons(health_snapshot)
    breaches = _health_breaches(health_snapshot)
    age_s = None
    if now is not None and isinstance(observed_at, (int, float)) and not isinstance(observed_at, bool):
        age_s = now - float(observed_at)
    specific = {
        "status": status,
        "tier": tier,
        "snapshot_sha256": sha,
        "observed_at": observed_at,
        "age_s": age_s,
        "unknown_reasons": unknown,
        "breaches": breaches,
    }
    if status != hh.STATUS_OK:
        stale = any(item["reason"] == hh.REASON_STALE_PROBE or "STALE" in item["reason"] for item in unknown)
        if stale:
            return (
                _failed(
                    REASON_TELEMETRY_STALE,
                    "host health telemetry is stale (UNKNOWN snapshot with stale probe reason(s))",
                ),
                specific,
            )
        return (
            _failed(
                REASON_TELEMETRY_UNKNOWN,
                f"host health telemetry status {status!r}: missing or invalid probes cannot pass readiness",
            ),
            specific,
        )
    if unknown:
        return (
            _failed(REASON_TELEMETRY_UNKNOWN, "health status OK contradicts non-empty unknown_reasons"),
            specific,
        )
    if not _is_hex64(sha):
        return (
            _failed(REASON_MISSING_EVIDENCE, "health snapshot carries no valid snapshot_sha256 evidence hash"),
            specific,
        )
    if now is not None:
        if observed_at is None:
            return (
                _failed(REASON_TELEMETRY_UNKNOWN, "health snapshot has no observed_at to prove freshness"),
                specific,
            )
        if float(observed_at) > now:
            return (
                _failed(REASON_TELEMETRY_UNKNOWN, "health snapshot observed_at is in the future relative to gate clock"),
                specific,
            )
        if age_s is not None and age_s > max_telemetry_age_s:
            return (
                _failed(
                    REASON_TELEMETRY_STALE,
                    f"health snapshot age {age_s:.3f}s exceeds max_telemetry_age_s {max_telemetry_age_s:.3f}s",
                ),
                specific,
            )
    if tier in (hh.TIER_ELEVATED, hh.TIER_CRITICAL):
        dimensions = ", ".join(str(b.get("dimension")) for b in breaches) or str(tier)
        return (
            _failed(
                REASON_HEALTH_THRESHOLD_BREACH,
                f"host health tier {tier} breaches the frozen threshold(s): {dimensions}",
            ),
            specific,
        )
    if tier != hh.TIER_NOMINAL:
        return (
            _failed(REASON_TELEMETRY_UNKNOWN, f"host health tier {tier!r} does not demonstrate a NOMINAL heartbeat"),
            specific,
        )
    return (_passed("host health is OK at NOMINAL pressure"), specific)


# ---------------------------------------------------------------------------
# Release inventory gate.
# ---------------------------------------------------------------------------
def _find_module_record(files: list, module_name: str) -> tuple[dict | None, bool]:
    """Return (record, ambiguous) for a required module basename."""
    matches = [
        record for record in files
        if record.get("path") == module_name or str(record.get("path", "")).endswith("/" + module_name)
    ]
    if len(matches) > 1:
        return None, True
    if len(matches) == 1:
        return matches[0], False
    return None, False


def _module_basename(key: str) -> str:
    return key.replace("\\", "/").rsplit("/", 1)[-1]


def _evaluate_inventory_gate(
    manifest: Any,
    expected_inventory_sha256: str | None,
    expected_modules: Mapping | None,
) -> tuple[dict, dict, dict | None, dict]:
    """Evaluate the release-inventory gate.

    Returns ``(gate_record, evidence, inventory, module_bindings)``.
    """
    if manifest is None:
        return (
            _failed(REASON_MISSING_EVIDENCE, "no release inventory manifest supplied"),
            {
                "source_version": None,
                "inventory_sha256": None,
                "counts": None,
                "total_bytes": None,
                "missing_modules": list(REQUIRED_MODULES.values()),
                "module_records": {},
            },
            None,
            {},
        )
    if not isinstance(manifest, Mapping):
        raise GateInputError(ERROR_INVALID_MANIFEST, f"manifest must be a mapping, got {type(manifest).__name__}")

    try:
        inventory = ri.build_inventory(manifest)
    except ri.InventoryError as exc:
        return (
            _failed(exc.reason, f"release inventory refused manifest: {exc.detail}"),
            {
                "source_version": manifest.get("source_version") if isinstance(manifest.get("source_version"), str) else None,
                "inventory_sha256": None,
                "counts": None,
                "total_bytes": None,
                "missing_modules": list(REQUIRED_MODULES.values()),
                "module_records": {},
            },
            None,
            {},
        )

    files = inventory["files"]
    evidence = {
        "source_version": inventory["source_version"],
        "inventory_sha256": inventory["inventory_sha256"],
        "counts": dict(inventory["counts"]),
        "total_bytes": inventory["total_bytes"],
        "missing_modules": [],
        "module_records": {},
    }

    if not files:
        evidence["missing_modules"] = list(REQUIRED_MODULES.values())
        return (
            _failed(REASON_MISSING_EVIDENCE, "release inventory manifest lists no module evidence"),
            evidence,
            inventory,
            {},
        )

    bindings: dict[str, dict] = {}
    missing: list[str] = []
    ambiguous: list[str] = []
    for gate, module_name in REQUIRED_MODULES.items():
        record, is_ambiguous = _find_module_record(files, module_name)
        if is_ambiguous:
            ambiguous.append(module_name)
            continue
        if record is None:
            missing.append(module_name)
            continue
        bindings[gate] = {
            "module": module_name,
            "path": record["path"],
            "module_version": record["source_version"],
            "module_sha256": record["sha256"],
        }
        evidence["module_records"][module_name] = {
            "path": record["path"],
            "source_version": record["source_version"],
            "sha256": record["sha256"],
        }

    missing = sorted(missing)
    ambiguous = sorted(ambiguous)
    evidence["missing_modules"] = missing
    if missing:
        return (
            _failed(
                REASON_INVENTORY_ABSENT_MODULE,
                f"release inventory lacks required module evidence: {', '.join(missing)}",
            ),
            evidence,
            inventory,
            bindings,
        )
    if ambiguous:
        return (
            _failed(
                REASON_INVENTORY_MISMATCH,
                f"release inventory has ambiguous module records: {', '.join(ambiguous)}",
            ),
            evidence,
            inventory,
            bindings,
        )

    if expected_inventory_sha256 is not None and inventory["inventory_sha256"] != expected_inventory_sha256:
        return (
            _failed(
                REASON_INVENTORY_MISMATCH,
                f"inventory_sha256 {inventory['inventory_sha256']} != expected {expected_inventory_sha256}",
            ),
            evidence,
            inventory,
            bindings,
        )

    if expected_modules is not None:
        by_basename = {
            _module_basename(record["path"]): record for record in files
        }
        for key in sorted(expected_modules):
            name = _module_basename(key)
            record = by_basename.get(name)
            if record is None:
                return (
                    _failed(
                        REASON_INVENTORY_MISMATCH,
                        f"expected module {name!r} is absent from release inventory",
                    ),
                    evidence,
                    inventory,
                    bindings,
                )
            expectation = expected_modules[key]
            if isinstance(expectation, str):
                exp_sha, exp_version = expectation.lower(), None
            else:
                exp_sha = expectation.get("sha256", expectation.get("module_sha256"))
                exp_sha = exp_sha.lower() if isinstance(exp_sha, str) else None
                exp_version = expectation.get("source_version", expectation.get("version"))
            if exp_sha is not None and record["sha256"] != exp_sha:
                return (
                    _failed(
                        REASON_INVENTORY_MISMATCH,
                        f"module {name} sha256 {record['sha256']} != expected {exp_sha}",
                    ),
                    evidence,
                    inventory,
                    bindings,
                )
            if exp_version is not None and record["source_version"] != exp_version:
                return (
                    _failed(
                        REASON_INVENTORY_MISMATCH,
                        f"module {name} version {record['source_version']!r} != expected {exp_version!r}",
                    ),
                    evidence,
                    inventory,
                    bindings,
                )

    return (
        _passed("release inventory binds module versions and hashes for every gate"),
        evidence,
        inventory,
        bindings,
    )


# ---------------------------------------------------------------------------
# Decision hashing / composition entry point.
# ---------------------------------------------------------------------------
def _decision_hash(record: Mapping) -> str:
    payload = {k: v for k, v in record.items() if k != "decision_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def gate_hash(report: Mapping) -> str:
    """Exact deterministic hash over the gate report (``gate_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "gate_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def evaluate_gate(
    manifest: Any,
    *,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    now: Any = None,
    max_telemetry_age_s: Any = DEFAULT_MAX_TELEMETRY_AGE_S,
    expected_inventory_sha256: Any = None,
    expected_modules: Any = None,
) -> dict:
    """Evaluate the context-health-release readiness gate.

    ``manifest`` is the release-inventory manifest (mapping with
    ``source_version`` and ``files`` carrying the integrated module records).
    ``frontier_report`` is a ``v27_context_budget_frontier`` report and
    ``health_snapshot`` a ``v27_host_health_telemetry`` snapshot. Missing
    evidence fails its gate closed; structurally invalid evidence raises the
    typed :class:`GateInputError`.
    """
    now, max_telemetry_age_s, expected_inventory_sha256, expected_modules = _validate_gate_args(
        now, max_telemetry_age_s, expected_inventory_sha256, expected_modules
    )

    context_record, context_evidence = _gate_context_budget(frontier_report)
    health_record, health_evidence = _gate_host_health(health_snapshot, now, max_telemetry_age_s)
    inventory_record, inventory_evidence, inventory, bindings = _evaluate_inventory_gate(
        manifest, expected_inventory_sha256, expected_modules
    )

    raw_gates = {
        GATE_CONTEXT_BUDGET: (context_record, context_evidence),
        GATE_HOST_HEALTH: (health_record, health_evidence),
        GATE_RELEASE_INVENTORY: (inventory_record, inventory_evidence),
    }

    gates: dict[str, dict] = {}
    gate_inventory: list[dict] = []
    for gate in GATES:
        record, evidence = raw_gates[gate]
        binding = bindings.get(gate)
        gate_record = {
            "gate": gate,
            **record,
            "evidence": evidence,
            "evidence_sha256": digest(canonical(evidence).encode("utf-8")),
            "module": REQUIRED_MODULES[gate],
            "module_schema": MODULE_SCHEMAS[gate],
            "module_version": binding["module_version"] if binding else None,
            "module_sha256": binding["module_sha256"] if binding else None,
            "module_path": binding["path"] if binding else None,
        }
        gate_record["decision_sha256"] = _decision_hash(gate_record)
        gates[gate] = gate_record
        gate_inventory.append({
            "gate": gate,
            "passed": gate_record["passed"],
            "reason": gate_record["reason"],
            "module": gate_record["module"],
            "module_path": gate_record["module_path"],
            "module_version": gate_record["module_version"],
            "module_sha256": gate_record["module_sha256"],
            "decision_sha256": gate_record["decision_sha256"],
        })

    blocking = [gate for gate in GATES if not gates[gate]["passed"]]
    ready = not blocking
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "verdict": "PASS" if ready else "FAIL",
        "ready": ready,
        "blocking_gates": blocking,
        "gates": gates,
        "gate_inventory": gate_inventory,
        "inventory": inventory,
    }
    report["gate_sha256"] = gate_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def is_gate_pass(report: Mapping) -> bool:
    """True only when every gate passed; ``False`` for any degraded report."""
    return report.get("ready") is True and report.get("verdict") == "PASS"


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a gate report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATE_RELEASE_INVENTORY",
    "GATES",
    "MODULE_CONTEXT_BUDGET",
    "MODULE_HOST_HEALTH",
    "MODULE_RELEASE_INVENTORY",
    "REQUIRED_MODULES",
    "MODULE_SCHEMAS",
    "DEFAULT_MAX_TELEMETRY_AGE_S",
    "REASON_MISSING_EVIDENCE",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_TELEMETRY_UNKNOWN",
    "REASON_TELEMETRY_STALE",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_INVENTORY_ABSENT_MODULE",
    "REASON_INVENTORY_MISMATCH",
    "ERROR_INVALID_MANIFEST",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_EXPECTATIONS",
    "ERROR_INVALID_CLOCK",
    "GateInputError",
    "evaluate_gate",
    "gate_hash",
    "is_gate_pass",
    "export_json",
    "canonical",
    "digest",
]
