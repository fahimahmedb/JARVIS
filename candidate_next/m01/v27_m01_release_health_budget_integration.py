"""V27-M01 release readiness integrated with context budget + host health (DEV candidate).

Deterministically consumes the two existing M01 candidate outputs and emits one
release-readiness verdict (PRODUCT:F01, PRODUCT:F02):

* :mod:`v27_context_budget_frontier` report -- context/RAM/latency budget
  frontier (admissible point, ceilings, per-point disqualification reasons),
* :mod:`v27_host_health_telemetry` snapshot -- honest host-health heartbeat
  (``OK``/``UNKNOWN`` status, frozen pressure tier, per-factor breaches).

Acceptance mapping (SFD V27-AI-M01-M01-RELEASE-HEALTH-BUDGET):

* **"Release readiness report consumes both context budget frontier and host
  health telemetry outputs deterministically"** -- :func:`build_release_readiness`
  is a pure function of the two payloads: identical inputs (or the same frontier
  samples in a different order, which the frontier module already normalizes)
  always produce the identical report, bound to ``integration_sha256``.
* **"Readiness decision records explicit pass or block reason for each
  integrated signal"** -- ``signals`` carries exactly one record per integrated
  signal; every record has ``passed`` plus an explicit ``reason`` code (block)
  or an explicit human-readable pass ``detail``. ``blocking_signals`` lists the
  failed signal names in stable order.
* **"Missing host health telemetry causes readiness to fail closed rather than
  pass"** -- a ``None`` snapshot blocks the health signal with
  :data:`REASON_MISSING_HEALTH_EVIDENCE` and the report is ``ready=False``;
  an unbound snapshot (no ``snapshot_sha256``) blocks with
  :data:`REASON_HEALTH_UNBOUND`. Absence is never readiness.
* **"Context budget overrun blocks release readiness even when other signals
  are healthy"** -- when no frontier point fits the ceilings because of
  ``RAM_CEILING_EXCEEDED``/``INSUFFICIENT_HEADROOM``, or when an otherwise
  ``ADMISSIBLE`` report carries a frontier point that itself exceeds the RAM
  ceiling or the mandatory headroom margin, the budget signal blocks with
  :data:`REASON_CONTEXT_BUDGET_OVERRUN` even if host health is
  ``OK``/``NOMINAL``.

Effective wiring (release-flow integration point):

* :func:`run_readiness_pipeline` executes the real upstream evaluators
  (:func:`v27_context_budget_frontier.evaluate_frontier` and
  :func:`v27_host_health_telemetry.build_snapshot`) from caller inputs and
  feeds their exact outputs into :func:`build_release_readiness` -- the
  integration drives the live modules, not hand-fed payloads.
* :func:`assess_with_release_flow` wires this integration into the existing
  M01 release flow :func:`v27_m01_context_health_release_readiness.assess_release_readiness`
  (imported, reused unmodified): it runs the existing three-gate + inventory
  composition with the same frontier/health evidence, cross-checks the two
  shared views for agreement (a divergence blocks the composite readiness
  closed) and binds both hashes (``integration_sha256`` +
  ``readiness_sha256``) in one composite report.
* :func:`run_stream` / :func:`main` expose a deterministic stdio entry point
  (JSON request on stdin, canonical JSON report on stdout, exit codes
  ``0`` ready / ``1`` blocked / ``2`` refused) so release tooling can call the
  integrated flow without any existing module being modified (owned-path
  boundary: this file is the only writable surface of this mission).

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, no network, no subprocess, no filesystem write, no production
  mutation, no secrets. The module only reads caller-supplied payloads and the
  imported in-repo modules; the entry point only reads stdin / writes stdout.
* Two distinct failure behaviours, kept separate on purpose (mirroring the
  upstream modules): *soft* -> an explicit blocked signal record so the report
  still renders complete fail-closed evidence; *hard* -> structurally invalid
  payloads raise :class:`IntegrationInputError` with a stable ``reason``.
* Canonical JSON / SHA-256 semantics identical to ``jarvis.core`` and to both
  upstream modules (reused via import, not re-implemented).

References: PRODUCT:F01 (release gate composition), PRODUCT:F02. This is a DEV
candidate only: not product-qualified and NOT iPhone / native qualification.
"""
from __future__ import annotations

import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import v27_context_budget_frontier as budget
    import v27_host_health_telemetry as health
    import v27_m01_context_health_release_readiness as release_flow
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v27_context_budget_frontier as budget
    import v27_host_health_telemetry as health
    import v27_m01_context_health_release_readiness as release_flow

SCHEMA = "jarvis.m01.release_health_budget_integration/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

# REUSE: canonical/SHA-256 semantics come straight from the frontier module
# (identical to jarvis.core and to the telemetry module).
canonical = budget.canonical
digest = budget.digest

# ---------------------------------------------------------------------------
# Integrated signals (stable ordering) and the upstream literals they mirror.
# ---------------------------------------------------------------------------
SIGNAL_CONTEXT_BUDGET = "context_budget"
SIGNAL_HOST_HEALTH = "host_health"
SIGNALS = (SIGNAL_CONTEXT_BUDGET, SIGNAL_HOST_HEALTH)

FRONTIER_STATUS_ADMISSIBLE = budget.STATUS_ADMISSIBLE
OVERRUN_DISQUALIFICATION_REASONS = frozenset({
    budget.REASON_RAM_CEILING_EXCEEDED,
    budget.REASON_INSUFFICIENT_HEADROOM,
})
HEALTH_STATUS_OK = health.STATUS_OK
TIER_NOMINAL = health.TIER_NOMINAL
BREACH_TIERS = (health.TIER_ELEVATED, health.TIER_CRITICAL)

# Stable block reasons -- every blocked signal record carries exactly one.
REASON_MISSING_BUDGET_EVIDENCE = "MISSING_BUDGET_EVIDENCE"
REASON_CONTEXT_BUDGET_OVERRUN = "CONTEXT_BUDGET_OVERRUN"
REASON_BUDGET_NO_ADMISSIBLE_POINT = "BUDGET_NO_ADMISSIBLE_POINT"
REASON_BUDGET_FRONTIER_EMPTY = "BUDGET_FRONTIER_EMPTY"
REASON_BUDGET_UNBOUND = "BUDGET_UNBOUND"
REASON_MISSING_HEALTH_EVIDENCE = "MISSING_HEALTH_EVIDENCE"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_HEALTH_UNBOUND = "HEALTH_UNBOUND"

BLOCK_REASONS = (
    REASON_MISSING_BUDGET_EVIDENCE,
    REASON_CONTEXT_BUDGET_OVERRUN,
    REASON_BUDGET_NO_ADMISSIBLE_POINT,
    REASON_BUDGET_FRONTIER_EMPTY,
    REASON_BUDGET_UNBOUND,
    REASON_MISSING_HEALTH_EVIDENCE,
    REASON_HEALTH_UNKNOWN,
    REASON_HEALTH_THRESHOLD_BREACH,
    REASON_HEALTH_UNBOUND,
)

# Stable structural-refusal reasons (hard rejections).
ERROR_INVALID_BUDGET_REPORT = "INVALID_BUDGET_REPORT"
ERROR_INVALID_HEALTH_SNAPSHOT = "INVALID_HEALTH_SNAPSHOT"


class IntegrationInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Shared validation helpers.
# ---------------------------------------------------------------------------
def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise IntegrationInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _optional_str(value: Any, reason: str, detail: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise IntegrationInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _blocked(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


# ---------------------------------------------------------------------------
# Signal 1 -- context budget frontier.
# ---------------------------------------------------------------------------
def _budget_consistency(frontier: list, ceilings: Mapping) -> str | None:
    """Return an overrun detail when a frontier point violates its ceilings.

    An upstream-admissible frontier can never violate the ceilings; a payload
    that does is tampered or stale and must block the budget signal closed
    rather than pass.
    """
    ram_ceiling = ceilings.get("ram_ceiling_mib")
    min_headroom = ceilings.get("min_memory_headroom_mib")
    if ram_ceiling is not None:
        if not _is_number(ram_ceiling):
            raise IntegrationInputError(
                ERROR_INVALID_BUDGET_REPORT, "ceilings.ram_ceiling_mib must be a finite number")
    if min_headroom is not None:
        if not _is_number(min_headroom):
            raise IntegrationInputError(
                ERROR_INVALID_BUDGET_REPORT, "ceilings.min_memory_headroom_mib must be a finite number")
    for index, point in enumerate(frontier):
        if not isinstance(point, Mapping):
            raise IntegrationInputError(
                ERROR_INVALID_BUDGET_REPORT, f"frontier[{index}] must be a mapping")
        peak = point.get("peak_ram_mib")
        if peak is not None and not _is_number(peak):
            raise IntegrationInputError(
                ERROR_INVALID_BUDGET_REPORT, f"frontier[{index}].peak_ram_mib must be a finite number")
        headroom = point.get("memory_headroom_mib")
        if headroom is not None and not _is_number(headroom):
            raise IntegrationInputError(
                ERROR_INVALID_BUDGET_REPORT, f"frontier[{index}].memory_headroom_mib must be a finite number")
        config_id = point.get("config_id")
        if peak is not None and ram_ceiling is not None and peak > ram_ceiling:
            return (f"frontier point {config_id!r} peak RAM {peak} MiB exceeds "
                    f"RAM ceiling {ram_ceiling} MiB")
        if headroom is not None and min_headroom is not None and headroom < min_headroom:
            return (f"frontier point {config_id!r} memory headroom {headroom} MiB below "
                    f"mandatory margin {min_headroom} MiB")
    return None


def _overrun_point_count(evaluated: Any) -> int:
    """How many evaluated points were disqualified for a budget-ceiling reason."""
    if evaluated is None:
        return 0
    if not isinstance(evaluated, list):
        raise IntegrationInputError(
            ERROR_INVALID_BUDGET_REPORT, "frontier report 'evaluated' must be a list")
    count = 0
    for point in evaluated:
        if isinstance(point, Mapping) and point.get("reason") in OVERRUN_DISQUALIFICATION_REASONS:
            count += 1
    return count


def evaluate_context_budget(report: Any) -> dict:
    """Evaluate the context-budget signal from a frontier report payload.

    ``None`` fails the signal closed (missing evidence); a structurally broken
    report raises :class:`IntegrationInputError`. A budget overrun (no point
    fits the ceilings, or a frontier point violates them) blocks with
    :data:`REASON_CONTEXT_BUDGET_OVERRUN`.
    """
    if report is None:
        return {**_blocked(REASON_MISSING_BUDGET_EVIDENCE,
                           "no context budget frontier report supplied"),
                "status": None, "frontier_size": None, "frontier_sha256": None,
                "overrun_points": 0}
    if not isinstance(report, Mapping):
        raise IntegrationInputError(
            ERROR_INVALID_BUDGET_REPORT, f"frontier report must be a mapping, got {type(report).__name__}")

    status = _require_str(report.get("status"), ERROR_INVALID_BUDGET_REPORT,
                          "frontier status must be a string")
    frontier = report.get("frontier")
    if not isinstance(frontier, list):
        raise IntegrationInputError(
            ERROR_INVALID_BUDGET_REPORT, "frontier report must carry a list frontier")
    sha = _optional_str(report.get("frontier_sha256"), ERROR_INVALID_BUDGET_REPORT,
                        "frontier_sha256 must be a string or None")
    ceilings = report.get("ceilings")
    if ceilings is not None and not isinstance(ceilings, Mapping):
        raise IntegrationInputError(
            ERROR_INVALID_BUDGET_REPORT, "frontier ceilings must be a mapping")
    overrun_points = _overrun_point_count(report.get("evaluated"))

    record_specific = {
        "status": status,
        "frontier_size": len(frontier),
        "frontier_sha256": sha,
        "overrun_points": overrun_points,
    }

    if status != FRONTIER_STATUS_ADMISSIBLE:
        if overrun_points:
            return {**_blocked(
                REASON_CONTEXT_BUDGET_OVERRUN,
                f"no frontier point fits the configured budget: "
                f"{overrun_points} point(s) disqualified for RAM ceiling/headroom overrun",
            ), **record_specific}
        return {**_blocked(
            REASON_BUDGET_NO_ADMISSIBLE_POINT,
            f"frontier status {status!r} carries no admissible context budget point",
        ), **record_specific}

    if not frontier:
        return {**_blocked(
            REASON_BUDGET_FRONTIER_EMPTY,
            "frontier report is admissible-status but carries an empty frontier",
        ), **record_specific}

    violation = _budget_consistency(frontier, ceilings if isinstance(ceilings, Mapping) else {})
    if violation is not None:
        return {**_blocked(REASON_CONTEXT_BUDGET_OVERRUN, violation), **record_specific}

    if not sha or ceilings is None:
        return {**_blocked(
            REASON_BUDGET_UNBOUND,
            "admissible frontier report lacks its ceilings/frontier_sha256 evidence binding",
        ), **record_specific}

    return {**_passed(f"context budget frontier carries {len(frontier)} admissible point(s) "
                      "within the configured ceilings"), **record_specific}


# ---------------------------------------------------------------------------
# Signal 2 -- host health telemetry.
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Every pressure factor at/above the frozen ELEVATED threshold."""
    breaches: list[dict] = []
    factors = snapshot.get("factors")
    if factors is None:
        return breaches
    if not isinstance(factors, list):
        raise IntegrationInputError(
            ERROR_INVALID_HEALTH_SNAPSHOT, "health factors must be a list")
    for factor in factors:
        if not isinstance(factor, Mapping):
            continue
        if factor.get("tier") not in BREACH_TIERS:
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


def evaluate_host_health(snapshot: Any) -> dict:
    """Evaluate the host-health signal from a telemetry snapshot payload.

    A missing snapshot fails closed (:data:`REASON_MISSING_HEALTH_EVIDENCE`):
    readiness never passes on absent telemetry. An ``UNKNOWN`` status, a
    non-NOMINAL tier or an unbound snapshot each block with their own reason.
    """
    if snapshot is None:
        return {**_blocked(REASON_MISSING_HEALTH_EVIDENCE,
                           "no host health telemetry snapshot supplied: fail closed"),
                "status": None, "tier": None, "snapshot_sha256": None, "breaches": []}
    if not isinstance(snapshot, Mapping):
        raise IntegrationInputError(
            ERROR_INVALID_HEALTH_SNAPSHOT, f"health snapshot must be a mapping, got {type(snapshot).__name__}")

    status = _require_str(snapshot.get("status"), ERROR_INVALID_HEALTH_SNAPSHOT,
                          "health status must be a string")
    tier = _optional_str(snapshot.get("tier"), ERROR_INVALID_HEALTH_SNAPSHOT,
                         "health tier must be a string or None")
    sha = _optional_str(snapshot.get("snapshot_sha256"), ERROR_INVALID_HEALTH_SNAPSHOT,
                        "snapshot_sha256 must be a string or None")
    breaches = _health_breaches(snapshot)

    record_specific = {
        "status": status,
        "tier": tier,
        "snapshot_sha256": sha,
        "breaches": breaches,
    }

    if status != HEALTH_STATUS_OK:
        unknown = snapshot.get("unknown_reasons")
        probes = ""
        if isinstance(unknown, list) and unknown:
            probes = ": " + ", ".join(
                f"{item.get('probe')}={item.get('reason')}"
                for item in unknown if isinstance(item, Mapping))
        return {**_blocked(
            REASON_HEALTH_UNKNOWN,
            f"host health telemetry status {status!r} is not an honest heartbeat{probes}; "
            "readiness fails closed",
        ), **record_specific}

    if tier in BREACH_TIERS:
        dimensions = ", ".join(str(b.get("dimension")) for b in breaches) or str(tier)
        return {**_blocked(
            REASON_HEALTH_THRESHOLD_BREACH,
            f"host health tier {tier} breaches the frozen threshold(s): {dimensions}",
        ), **record_specific}

    if tier != TIER_NOMINAL:
        return {**_blocked(
            REASON_HEALTH_UNKNOWN,
            f"host health tier {tier!r} does not demonstrate a NOMINAL heartbeat",
        ), **record_specific}

    if not sha:
        return {**_blocked(
            REASON_HEALTH_UNBOUND,
            "OK/NOMINAL health snapshot carries no snapshot_sha256 evidence binding",
        ), **record_specific}

    return {**_passed("host health is OK at NOMINAL pressure"), **record_specific}


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def build_release_readiness(budget_report: Any = None,
                            health_snapshot: Any = None) -> dict:
    """Integrate the context-budget frontier and host-health telemetry outputs.

    Both arguments accept the exact payloads produced by
    ``v27_context_budget_frontier.evaluate_frontier`` and
    ``v27_host_health_telemetry.build_snapshot``. ``None`` on either side is a
    soft, explicit block (fail closed), never a pass. Structurally invalid
    payloads raise :class:`IntegrationInputError`.

    Returns a report with ``ready``, ``blocking_signals``, one explicit record
    per integrated signal and an exact ``integration_sha256`` binding.
    """
    signals = {
        SIGNAL_CONTEXT_BUDGET: evaluate_context_budget(budget_report),
        SIGNAL_HOST_HEALTH: evaluate_host_health(health_snapshot),
    }
    blocking = [name for name in SIGNALS if not signals[name]["passed"]]
    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": not blocking,
        "blocking_signals": blocking,
        "signals": signals,
        "bindings": {
            SIGNAL_CONTEXT_BUDGET: signals[SIGNAL_CONTEXT_BUDGET]["frontier_sha256"],
            SIGNAL_HOST_HEALTH: signals[SIGNAL_HOST_HEALTH]["snapshot_sha256"],
        },
    }
    report["integration_sha256"] = integration_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def integration_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``integration_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "integration_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only when every integrated signal passed; any degraded report is False."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness report."""
    return canonical(report)


# ---------------------------------------------------------------------------
# Effective wiring 1 -- live pipeline driver.
# ---------------------------------------------------------------------------
def run_upstream(samples: Any, readings: Any, *, now: Any, source: str,
                 ceilings: Any = None) -> tuple:
    """Execute the real upstream evaluators and return their exact payloads.

    ``samples``/``ceilings`` go to
    :func:`v27_context_budget_frontier.evaluate_frontier`; ``readings``,
    ``now`` and ``source`` go to :func:`v27_host_health_telemetry.build_snapshot`.
    Upstream typed refusals (:class:`budget.FrontierInputError`,
    :class:`health.TelemetryError`) propagate unchanged -- this driver adds no
    second opinion on validity, it only wires the modules together.
    """
    budget_report = budget.evaluate_frontier(samples, ceilings)
    health_snapshot = health.build_snapshot(readings, now=now, source=source)
    return budget_report, health_snapshot


def run_readiness_pipeline(samples: Any, readings: Any, *, now: Any, source: str,
                           ceilings: Any = None) -> dict:
    """Run frontier + telemetry for real, then integrate their outputs.

    Equivalent by construction to
    ``build_release_readiness(evaluate_frontier(samples, ceilings),
    build_snapshot(readings, now=now, source=source))`` -- proven by tests --
    but expressed as one callable flow so a release job can go from raw
    samples/readings to a bound readiness report in a single call.
    """
    budget_report, health_snapshot = run_upstream(
        samples, readings, now=now, source=source, ceilings=ceilings)
    return build_release_readiness(budget_report, health_snapshot)


# ---------------------------------------------------------------------------
# Effective wiring 2 -- existing release-flow composition (REUSE, no edit).
# ---------------------------------------------------------------------------
FLOW_SCHEMA = "jarvis.m01.release_health_budget_flow/1"

# Shared views: this integration's signals vs the existing flow's gates.
_SHARED_VIEWS = (
    (SIGNAL_CONTEXT_BUDGET, release_flow.GATE_CONTEXT_BUDGET),
    (SIGNAL_HOST_HEALTH, release_flow.GATE_HOST_HEALTH),
)
CONSISTENCY_MATCH = "MATCH"
CONSISTENCY_MISMATCH = "MISMATCH"


def assess_with_release_flow(manifest: Any, budget_report: Any = None,
                             health_snapshot: Any = None,
                             guard_report: Any = None) -> dict:
    """Compose this integration with the existing M01 release readiness flow.

    The existing flow (:func:`v27_m01_context_health_release_readiness.
    assess_release_readiness`) is imported and reused unmodified with the same
    frontier/health evidence plus the caller's ``manifest`` and ``guard_report``.
    The composite report records:

    * ``ready`` -- true only when the integrated signals pass **and** every
      existing-flow gate passes **and** the two shared views agree;
    * ``consistency`` -- per shared view ``MATCH``/``MISMATCH``: this
      integration is deliberately stricter (evidence binding, ceiling
      re-validation), so a view where the existing gate passes while the
      integrated signal blocks (or the reverse) is a divergence that fails
      the composite closed;
    * ``flow_bindings`` -- both ``integration_sha256`` and the existing
      ``readiness_sha256`` bound into ``flow_sha256``.

    Manifest refusals keep raising ``release_inventory.InventoryError``
    (REUSE), invalid evidence keeps raising the upstream typed errors.
    """
    integrated = build_release_readiness(budget_report, health_snapshot)
    flow = release_flow.assess_release_readiness(
        manifest,
        frontier_report=budget_report,
        health_snapshot=health_snapshot,
        guard_report=guard_report,
    )

    consistency: dict = {}
    for signal, gate in _SHARED_VIEWS:
        mine = integrated["signals"][signal]["passed"]
        theirs = flow["gates"][gate]["passed"]
        consistency[signal] = CONSISTENCY_MATCH if mine == theirs else CONSISTENCY_MISMATCH
    mismatches = [name for name in SIGNALS if consistency[name] == CONSISTENCY_MISMATCH]

    report = {
        "schema": FLOW_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "ready": bool(integrated["ready"] and flow["ready"] and not mismatches),
        "blocking_signals": list(integrated["blocking_signals"]),
        "blocking_gates": list(flow["blocking_gates"]),
        "consistency": consistency,
        "consistency_mismatches": mismatches,
        "flow_bindings": {
            "integration_sha256": integrated["integration_sha256"],
            "readiness_sha256": flow["readiness_sha256"],
        },
        "integrated": integrated,
        "release_flow": flow,
    }
    report["flow_sha256"] = flow_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def flow_hash(report: Mapping) -> str:
    """Exact, deterministic hash over a composite report (``flow_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "flow_sha256"}
    return digest(canonical(payload).encode("utf-8"))


# ---------------------------------------------------------------------------
# Effective wiring 3 -- deterministic stdio entry point.
# ---------------------------------------------------------------------------
REQUEST_SCHEMA = "jarvis.m01.release_health_budget_request/1"
REQUEST_REQUIRED_KEYS = ("samples", "readings", "now", "source")
REQUEST_OPTIONAL_KEYS = ("ceilings", "manifest", "guard_report")
REQUEST_KEYS = REQUEST_REQUIRED_KEYS + REQUEST_OPTIONAL_KEYS

EXIT_READY = 0
EXIT_BLOCKED = 1
EXIT_REFUSED = 2

# Entry-point structural refusal reasons (report-level, never raised).
ERROR_INVALID_JSON = "INVALID_JSON"
ERROR_INVALID_REQUEST = "INVALID_REQUEST"
ERROR_UNKNOWN_KEYS = "UNKNOWN_KEYS"
ERROR_MISSING_KEYS = "MISSING_KEYS"


def _request_error(reason: str, detail: str) -> str:
    return canonical({"schema": REQUEST_SCHEMA, "ok": False,
                      "error": reason, "detail": detail}) + "\n"


def run_stream(stdin_text: Any) -> tuple:
    """Serve one readiness request: return ``(exit_code, stdout_text)``.

    The request is a JSON object with required keys ``samples``, ``readings``,
    ``now``, ``source`` and optional ``ceilings``, ``manifest``,
    ``guard_report``. Without ``manifest`` the two-signal integration report is
    emitted; with ``manifest`` the existing release flow is additionally
    composed (see :func:`assess_with_release_flow`). Exit codes: ``0`` ready,
    ``1`` readiness blocked (fail-closed report still emitted), ``2`` request
    refused (malformed input, upstream typed refusal).
    """
    if not isinstance(stdin_text, str):
        return EXIT_REFUSED, _request_error(
            ERROR_INVALID_REQUEST, f"request must be text, got {type(stdin_text).__name__}")
    try:
        payload = json.loads(stdin_text)
    except ValueError as err:
        return EXIT_REFUSED, _request_error(ERROR_INVALID_JSON, str(err))
    if not isinstance(payload, Mapping):
        return EXIT_REFUSED, _request_error(
            ERROR_INVALID_REQUEST, f"request must be a JSON object, got {type(payload).__name__}")

    unknown = sorted(str(key) for key in set(payload) - set(REQUEST_KEYS))
    if unknown:
        return EXIT_REFUSED, _request_error(
            ERROR_UNKNOWN_KEYS, f"unknown request keys: {unknown}")
    missing = [key for key in REQUEST_REQUIRED_KEYS if key not in payload]
    if missing:
        return EXIT_REFUSED, _request_error(
            ERROR_MISSING_KEYS, f"missing request keys: {missing}")

    try:
        budget_report, health_snapshot = run_upstream(
            payload["samples"], payload["readings"],
            now=payload["now"], source=payload["source"],
            ceilings=payload.get("ceilings"))
        manifest = payload.get("manifest")
        if manifest is None:
            report = build_release_readiness(budget_report, health_snapshot)
        else:
            report = assess_with_release_flow(
                manifest, budget_report, health_snapshot, payload.get("guard_report"))
    except (ValueError, RuntimeError) as err:  # all typed refusals of the chain
        reason = getattr(err, "reason", type(err).__name__)
        return EXIT_REFUSED, _request_error(reason, getattr(err, "detail", str(err)))

    code = EXIT_READY if report.get("ready") is True else EXIT_BLOCKED
    return code, canonical(report) + "\n"


def main() -> int:
    """Console entry point: canonical readiness report on stdout, exit code."""
    code, output = run_stream(sys.stdin.read())
    sys.stdout.write(output)
    return code


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "SIGNAL_CONTEXT_BUDGET",
    "SIGNAL_HOST_HEALTH",
    "SIGNALS",
    "BLOCK_REASONS",
    "REASON_MISSING_BUDGET_EVIDENCE",
    "REASON_CONTEXT_BUDGET_OVERRUN",
    "REASON_BUDGET_NO_ADMISSIBLE_POINT",
    "REASON_BUDGET_FRONTIER_EMPTY",
    "REASON_BUDGET_UNBOUND",
    "REASON_MISSING_HEALTH_EVIDENCE",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_HEALTH_UNBOUND",
    "ERROR_INVALID_BUDGET_REPORT",
    "ERROR_INVALID_HEALTH_SNAPSHOT",
    "IntegrationInputError",
    "evaluate_context_budget",
    "evaluate_host_health",
    "build_release_readiness",
    "integration_hash",
    "is_release_ready",
    "export_json",
    "canonical",
    "digest",
    "run_upstream",
    "run_readiness_pipeline",
    "FLOW_SCHEMA",
    "CONSISTENCY_MATCH",
    "CONSISTENCY_MISMATCH",
    "assess_with_release_flow",
    "flow_hash",
    "REQUEST_SCHEMA",
    "REQUEST_REQUIRED_KEYS",
    "REQUEST_OPTIONAL_KEYS",
    "REQUEST_KEYS",
    "EXIT_READY",
    "EXIT_BLOCKED",
    "EXIT_REFUSED",
    "ERROR_INVALID_JSON",
    "ERROR_INVALID_REQUEST",
    "ERROR_UNKNOWN_KEYS",
    "ERROR_MISSING_KEYS",
    "run_stream",
    "main",
]


if __name__ == "__main__":  # pragma: no cover - exercised via run_stream in tests
    sys.exit(main())
