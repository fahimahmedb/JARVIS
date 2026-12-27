"""V27-M01 host-health + drop-in-guard release guard (DEV candidate, M01).

Aggregates the two M01 evidence producers into one explicit, fail-closed
release-readiness verdict (SFD V27-AI-M01-HOST-HEALTH-RELEASE-GUARD,
PRODUCT:F01 canonical release gate / PRODUCT:F03 verifiable primary evidence):

* :mod:`v27_host_health_telemetry` -- a caller-supplied host-health snapshot
  (``build_snapshot`` output, or any payload carrying the same fields),
* :mod:`v27_systemd_dropin_guard` -- a caller-supplied guard ``Report`` object
  or ``Report.to_payload()`` mapping,

into :func:`evaluate_release_guard`, whose verdict is exactly ``READY`` or
``BLOCKED`` -- there is no third state and no silent pass.

Acceptance mapping:

* "Release readiness aggregates host health telemetry and systemd dropin guard
  status" -- one report carries both gate records with their evidence bindings
  (``snapshot_sha256`` / ``guard_sha256``, tier, verdict, counts, drift codes).
* "Stale telemetry or dropin drift produces an explicit blocked readiness
  verdict" -- telemetry older than ``max_telemetry_age_s`` (or future-dated,
  or whose own probes went stale upstream) fails with ``TELEMETRY_STALE`` /
  ``TELEMETRY_UNKNOWN``; any non-``PASS`` guard verdict fails with
  ``GUARD_DRIFT``; either one forces ``verdict == "BLOCKED"``.
* "Missing telemetry receipt cannot be treated as healthy readiness" -- a
  ``None`` snapshot fails closed with ``TELEMETRY_MISSING``; a snapshot whose
  declared ``snapshot_sha256`` does not rebind its own canonical payload fails
  with ``TELEMETRY_UNBOUND`` (a hand-fabricated receipt never attests health).
* "Dropin guard mismatch cannot be waived by release readiness" -- every gate
  is hard: the optional ``waivers`` argument is recorded verbatim in
  ``waivers_ignored`` with :data:`REASON_NOT_WAIVABLE` and never changes a
  gate outcome; a baseline mismatch adds ``GUARD_MISMATCH`` on top of any
  drift.

Wired entry point (integration direction): the sibling composer
:mod:`v27_m01_context_health_release_readiness` is read-only for this lot, so
this module is the consumer-side wiring point:
:func:`assess_host_health_release` imports that real module, drives its
``assess_release_readiness`` over the release manifest and frontier report
(REUSE, not rebuilt), then merges its verdict with this guard's stricter
telemetry and drop-in gates. The composer alone is clock-blind and
baseline-blind: a stale-but-well-formed telemetry receipt or a PASS guard that
drifted from its pinned baseline passes the composer and is still blocked by
the composed release verdict -- guard failures cannot be waived by readiness.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib, a deterministic function of
its arguments; no network, no subprocess, no filesystem access, no production
mutation, no secrets. Reference-module gate literals stay *mirrored* and the
gate logic consumes caller-supplied payloads, so ``evaluate_release_guard``
works standalone; only the wiring entry point imports the sibling composer,
and its tests pin both the mirrors and the real imported module. Output is
bound to ``release_guard_sha256`` (guard report) and
``composed_release_sha256`` (composed report) over canonical JSON projections
with the same canonical/SHA-256 semantics as ``jarvis.core``.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import v27_m01_context_health_release_readiness as readiness_composer
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v27_m01_context_health_release_readiness as readiness_composer

SCHEMA = "jarvis.v27_host_health_release_guard/1"
COMPOSED_SCHEMA = "jarvis.v27_host_health_release_composed/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F03")

# Mirrored literals of the integration targets (kept in sync by tests):
HEALTH_STATUS_OK = "OK"                 # v27_host_health_telemetry.STATUS_OK
TIER_NOMINAL = "NOMINAL"                # v27_host_health_telemetry.TIER_NOMINAL
TIER_ELEVATED = "ELEVATED"              # v27_host_health_telemetry.TIER_ELEVATED
TIER_CRITICAL = "CRITICAL"              # v27_host_health_telemetry.TIER_CRITICAL
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)
GUARD_VERDICT_PASS = "PASS"             # v27_systemd_dropin_guard.VERDICT_PASS
GUARD_SEVERITY_BLOCK = "block"          # v27_systemd_dropin_guard.SEVERITY_BLOCK

# Mirrored gate/reason vocabulary of the sibling readiness composer so its
# consumers can re-key this report without re-deriving meanings.
READY_GATE_HOST_HEALTH = "host_health"
READY_GATE_DROPIN_GUARD = "dropin_guard"
READY_REASON_MISSING_EVIDENCE = "MISSING_EVIDENCE"
READY_REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
READY_REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
READY_REASON_GUARD_DRIFT = "GUARD_DRIFT"

VERDICT_READY = "READY"
VERDICT_BLOCKED = "BLOCKED"

GATE_TELEMETRY = "host_health_telemetry"
GATE_DROPIN_GUARD = "systemd_dropin_guard"
GATES = (GATE_TELEMETRY, GATE_DROPIN_GUARD)

# Stable gate-failure reasons (telemetry).
REASON_TELEMETRY_MISSING = "TELEMETRY_MISSING"
REASON_TELEMETRY_UNBOUND = "TELEMETRY_UNBOUND"
REASON_TELEMETRY_STALE = "TELEMETRY_STALE"
REASON_TELEMETRY_UNKNOWN = "TELEMETRY_UNKNOWN"
REASON_TELEMETRY_THRESHOLD_BREACH = "TELEMETRY_THRESHOLD_BREACH"

# Stable gate-failure reasons (drop-in guard).
REASON_GUARD_MISSING = "GUARD_MISSING"
REASON_GUARD_DRIFT = "GUARD_DRIFT"
REASON_GUARD_MISMATCH = "GUARD_MISMATCH"

# Both gates are hard: waivers are logged, never applied.
REASON_NOT_WAIVABLE = "NOT_WAIVABLE"

# Stable structural-refusal reasons.
ERROR_INVALID_TELEMETRY = "INVALID_TELEMETRY"
ERROR_INVALID_GUARD = "INVALID_GUARD"
ERROR_INVALID_INPUT = "INVALID_INPUT"

DEFAULT_MAX_TELEMETRY_AGE_S = 600.0


class ReleaseGuardError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def _canonical_digest(value: Any) -> str:
    try:
        return digest(canonical(value).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        # Unrepresentable payloads fail closed as a structural refusal.
        raise ReleaseGuardError(ERROR_INVALID_INPUT, f"payload not canonically representable: {exc}") from exc


# ---------------------------------------------------------------------------
# Gate record helpers.
# ---------------------------------------------------------------------------
def _passed(detail: str, binding: dict) -> dict:
    return {"passed": True, "reason": None, "reasons": [], "detail": detail, "binding": binding}


def _failed(reasons: Iterable[str], detail: str, binding: dict) -> dict:
    ordered = sorted(set(reasons))
    return {"passed": False, "reason": ordered[0], "reasons": ordered, "detail": detail, "binding": binding}


def _require_finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ReleaseGuardError(ERROR_INVALID_INPUT, f"{label} must be a finite number")
    return float(value)


# ---------------------------------------------------------------------------
# Gate 1 -- host health telemetry receipt.
# ---------------------------------------------------------------------------
def _telemetry_binding(snapshot: Mapping) -> dict:
    """Evidence binding for one telemetry receipt (never raises here)."""
    status = snapshot.get("status")
    tier = snapshot.get("tier")
    observed_at = snapshot.get("observed_at")
    sha = snapshot.get("snapshot_sha256")
    unknown = snapshot.get("unknown_reasons")
    return {
        "status": status if isinstance(status, str) else None,
        "tier": tier if isinstance(tier, str) else None,
        "observed_at": float(observed_at) if isinstance(observed_at, (int, float)) and not isinstance(observed_at, bool) else None,
        "age_s": None,
        "snapshot_sha256": sha if isinstance(sha, str) else None,
        "unknown_count": len(unknown) if isinstance(unknown, list) else None,
    }


def _rebinds_self(snapshot: Mapping) -> bool:
    """True only when the declared ``snapshot_sha256`` matches its payload."""
    declared = snapshot.get("snapshot_sha256")
    if not isinstance(declared, str) or not declared:
        return False
    payload = {k: v for k, v in snapshot.items() if k != "snapshot_sha256"}
    return _canonical_digest(payload) == declared


def check_telemetry(snapshot: Any, *, now: float, max_age_s: float) -> dict:
    """Evaluate the telemetry gate; missing/stale/unbound never passes.

    ``snapshot`` is a :func:`v27_host_health_telemetry.build_snapshot` receipt
    (or an equivalent mapping). ``None`` fails closed with
    :data:`REASON_TELEMETRY_MISSING`; a mapping whose hash does not rebind its
    own payload fails with :data:`REASON_TELEMETRY_UNBOUND`; only a receipt
    that is bound, fresh against the release clock ``now``, ``OK`` and
    ``NOMINAL`` passes.
    """
    binding: dict = {"status": None, "tier": None, "observed_at": None, "age_s": None,
                     "snapshot_sha256": None, "unknown_count": None}
    if snapshot is None:
        return _failed([REASON_TELEMETRY_MISSING],
                       "no host health telemetry receipt supplied: absence is never readiness",
                       binding)
    if not isinstance(snapshot, Mapping):
        raise ReleaseGuardError(ERROR_INVALID_TELEMETRY,
                                f"telemetry receipt must be a mapping, got {type(snapshot).__name__}")
    binding = _telemetry_binding(snapshot)

    # Binding first: a receipt that does not attest its own content is worthless.
    if not _rebinds_self(snapshot):
        return _failed([REASON_TELEMETRY_UNBOUND],
                       "telemetry receipt is not bound to its content (missing or mismatched snapshot_sha256)",
                       binding)

    # Freshness against the release clock.
    observed_at = binding["observed_at"]
    if observed_at is None:
        return _failed([REASON_TELEMETRY_STALE],
                       "telemetry receipt carries no numeric observed_at: freshness cannot be demonstrated",
                       binding)
    age_s = now - observed_at
    binding["age_s"] = age_s
    if age_s < 0:
        return _failed([REASON_TELEMETRY_STALE],
                       f"telemetry receipt is future-dated ({age_s}s ahead of the release clock)",
                       binding)
    if age_s > max_age_s:
        return _failed([REASON_TELEMETRY_STALE],
                       f"telemetry receipt is {age_s:.3f}s old, beyond the {max_age_s:.3f}s release budget",
                       binding)

    status = snapshot.get("status")
    if not isinstance(status, str):
        raise ReleaseGuardError(ERROR_INVALID_TELEMETRY, "telemetry status must be a string")
    if status != HEALTH_STATUS_OK:
        unknown = snapshot.get("unknown_reasons")
        entries = []
        if isinstance(unknown, list):
            for item in unknown:
                if isinstance(item, Mapping):
                    entries.append(f"{item.get('probe')}:{item.get('reason')}")
        detail = f"telemetry status {status!r}: no honest heartbeat, readiness cannot pass"
        if entries:
            detail += " (unknown probes: " + ", ".join(sorted(entries)) + ")"
        return _failed([REASON_TELEMETRY_UNKNOWN], detail, binding)

    tier = snapshot.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise ReleaseGuardError(ERROR_INVALID_TELEMETRY, "telemetry tier must be a string or None")
    if tier in BREACH_TIERS:
        dimensions = sorted({
            str(factor.get("dimension"))
            for factor in (snapshot.get("factors") or [])
            if isinstance(factor, Mapping) and factor.get("tier") in BREACH_TIERS
        })
        return _failed([REASON_TELEMETRY_THRESHOLD_BREACH],
                       f"host health tier {tier} breaches the frozen threshold(s): "
                       + (", ".join(dimensions) or tier),
                       binding)
    if tier != TIER_NOMINAL:
        return _failed([REASON_TELEMETRY_UNKNOWN],
                       f"telemetry tier {tier!r} does not demonstrate a NOMINAL heartbeat",
                       binding)
    return _passed(f"host health receipt is bound, fresh ({age_s:.3f}s) and NOMINAL", binding)


# ---------------------------------------------------------------------------
# Gate 2 -- systemd drop-in guard.
# ---------------------------------------------------------------------------
def _guard_payload(report: Any) -> Mapping:
    """Normalize a guard ``Report`` object or payload mapping (raises on junk)."""
    if isinstance(report, Mapping):
        return report
    to_payload = getattr(report, "to_payload", None)
    if callable(to_payload):
        payload = to_payload()
        if not isinstance(payload, Mapping):
            raise ReleaseGuardError(ERROR_INVALID_GUARD,
                                    f"guard to_payload() must return a mapping, got {type(payload).__name__}")
        return payload
    raise ReleaseGuardError(ERROR_INVALID_GUARD,
                            f"guard report must be a mapping or expose to_payload(), got {type(report).__name__}")


def _guard_projection(payload: Mapping) -> dict:
    """Comparison projection: verdict + content + counts, nothing volatile."""
    return {
        "verdict": payload.get("verdict"),
        "units": payload.get("units"),
        "findings": payload.get("findings"),
        "rejections": payload.get("rejections"),
        "counts": payload.get("counts"),
    }


def guard_digest(payload: Mapping) -> str:
    """SHA-256 over a guard payload's comparison projection."""
    return _canonical_digest(_guard_projection(payload))


def _guard_drift_codes(payload: Mapping) -> tuple:
    """Unique drift codes (findings + REJECTION-prefixed rejections) + counts."""
    codes: set = set()
    counts = {"units": 0, "findings": 0, "blocks": 0, "warnings": 0, "rejections": 0}
    findings = payload.get("findings")
    rejections = payload.get("rejections")
    units = payload.get("units")
    if findings is not None and not isinstance(findings, list):
        raise ReleaseGuardError(ERROR_INVALID_GUARD, "guard findings must be a list")
    if rejections is not None and not isinstance(rejections, list):
        raise ReleaseGuardError(ERROR_INVALID_GUARD, "guard rejections must be a list")
    if units is not None and not isinstance(units, list):
        raise ReleaseGuardError(ERROR_INVALID_GUARD, "guard units must be a list")
    findings = findings or []
    rejections = rejections or []
    for finding in findings:
        if not isinstance(finding, Mapping):
            raise ReleaseGuardError(ERROR_INVALID_GUARD, "each guard finding must be a mapping")
        code = finding.get("code")
        if not isinstance(code, str):
            raise ReleaseGuardError(ERROR_INVALID_GUARD, "guard finding code must be a string")
        codes.add(code)
    for rejection in rejections:
        if not isinstance(rejection, Mapping):
            raise ReleaseGuardError(ERROR_INVALID_GUARD, "each guard rejection must be a mapping")
        code = rejection.get("code")
        if not isinstance(code, str):
            raise ReleaseGuardError(ERROR_INVALID_GUARD, "guard rejection code must be a string")
        codes.add(f"REJECTION:{code}")
    raw_counts = payload.get("counts")
    if isinstance(raw_counts, Mapping):
        for key in counts:
            value = raw_counts.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                counts[key] = value
    else:
        counts.update({
            "units": len(units),
            "findings": len(findings),
            "blocks": sum(1 for f in findings if f.get("severity") == GUARD_SEVERITY_BLOCK),
            "warnings": sum(1 for f in findings if f.get("severity") == "warn"),
            "rejections": len(rejections),
        })
    return sorted(codes), counts


def check_guard(report: Any, *, baseline: Any = None) -> dict:
    """Evaluate the drop-in guard gate; drift or mismatch never passes.

    ``report`` may be a :class:`v27_systemd_dropin_guard.Report` (its
    ``to_payload()`` is consumed) or the payload mapping itself. Any verdict
    other than ``PASS`` is drift (:data:`REASON_GUARD_DRIFT`). An optional
    ``baseline`` payload pins the previously accepted guard configuration: a
    differing projection adds :data:`REASON_GUARD_MISMATCH` even when the
    current verdict is ``PASS`` -- the guard cannot be waived by readiness.
    """
    binding = {"verdict": None, "systemctl_executed": None, "counts": {},
               "drift_codes": [], "baseline_configured": baseline is not None,
               "baseline_match": None, "guard_sha256": None, "baseline_sha256": None}
    baseline_digest = None
    if baseline is not None:
        baseline_digest = guard_digest(_guard_payload(baseline))
        binding["baseline_sha256"] = baseline_digest
    if report is None:
        return _failed([REASON_GUARD_MISSING],
                       "no systemd drop-in guard report supplied: absence is never readiness",
                       binding)
    payload = _guard_payload(report)
    verdict = payload.get("verdict")
    if not isinstance(verdict, str):
        raise ReleaseGuardError(ERROR_INVALID_GUARD, "guard verdict must be a string")
    systemctl_executed = payload.get("systemctl_executed")
    if systemctl_executed is not None and not isinstance(systemctl_executed, bool):
        raise ReleaseGuardError(ERROR_INVALID_GUARD, "systemctl_executed must be a boolean")
    drift_codes, counts = _guard_drift_codes(payload)
    guard_sha = guard_digest(payload)
    binding.update({"verdict": verdict, "systemctl_executed": systemctl_executed,
                    "counts": counts, "drift_codes": drift_codes, "guard_sha256": guard_sha})

    reasons: list = []
    details: list = []
    if verdict != GUARD_VERDICT_PASS:
        reasons.append(REASON_GUARD_DRIFT)
        details.append(f"systemd drop-in guard reports drift (verdict {verdict}): "
                       + (", ".join(drift_codes) or "no code"))
    if baseline_digest is not None:
        match = guard_sha == baseline_digest
        binding["baseline_match"] = match
        if not match:
            reasons.append(REASON_GUARD_MISMATCH)
            details.append(f"guard configuration drifted from the pinned baseline "
                           f"({guard_sha} != {baseline_digest})")
    if reasons:
        return _failed(reasons, "; ".join(details), binding)
    detail = "drop-in guard verdict PASS (no drift)"
    if binding["baseline_match"]:
        detail += ", matches the pinned baseline"
    return _passed(detail, binding)


# ---------------------------------------------------------------------------
# Waivers -- logged, never applied.
# ---------------------------------------------------------------------------
def _record_waivers(waivers: Any) -> list:
    if waivers is None:
        return []
    if isinstance(waivers, (str, bytes)) or not isinstance(waivers, Iterable):
        raise ReleaseGuardError(ERROR_INVALID_INPUT, "waivers must be an iterable of gate names")
    ignored = []
    for waiver in waivers:
        if not isinstance(waiver, str) or not waiver:
            raise ReleaseGuardError(ERROR_INVALID_INPUT, "each waiver must be a non-empty string")
        ignored.append({"waiver": waiver, "reason": REASON_NOT_WAIVABLE})
    return ignored


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def evaluate_release_guard(
    telemetry_snapshot: Any,
    guard_report: Any,
    *,
    now: float,
    max_telemetry_age_s: float = DEFAULT_MAX_TELEMETRY_AGE_S,
    guard_baseline: Any = None,
    waivers: Any = (),
) -> dict:
    """Aggregate host-health telemetry + drop-in guard into one release verdict.

    ``telemetry_snapshot`` is a host-health receipt, ``guard_report`` a guard
    ``Report`` or payload, ``now`` the injected release clock. Either piece of
    evidence may be ``None``: its gate then fails closed. ``guard_baseline``
    optionally pins the previously accepted guard payload. Every gate is hard:
    ``waivers`` are recorded in ``waivers_ignored`` and change nothing.

    Returns a report whose ``verdict`` is exactly ``READY`` or ``BLOCKED``,
    with per-gate records, aggregated ``blocking_gates`` /
    ``blocking_reasons`` ("``<gate>:<REASON>``" strings) and an exact
    ``release_guard_sha256``.
    """
    now = _require_finite_number(now, "now")
    max_age_s = _require_finite_number(max_telemetry_age_s, "max_telemetry_age_s")
    if max_age_s < 0:
        raise ReleaseGuardError(ERROR_INVALID_INPUT, "max_telemetry_age_s must be non-negative")
    waivers_ignored = _record_waivers(waivers)

    telemetry_gate = check_telemetry(telemetry_snapshot, now=now, max_age_s=max_age_s)
    guard_gate = check_guard(guard_report, baseline=guard_baseline)

    gates = {GATE_TELEMETRY: telemetry_gate, GATE_DROPIN_GUARD: guard_gate}
    blocking_gates = [name for name in GATES if not gates[name]["passed"]]
    blocking_reasons = sorted({
        f"{name}:{reason}"
        for name in blocking_gates
        for reason in gates[name]["reasons"]
    })

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "now": now,
        "max_telemetry_age_s": max_age_s,
        "ready": not blocking_gates,
        "verdict": VERDICT_READY if not blocking_gates else VERDICT_BLOCKED,
        "blocking_gates": blocking_gates,
        "blocking_reasons": blocking_reasons,
        "gates": gates,
        "waivers_ignored": waivers_ignored,
    }
    report["release_guard_sha256"] = release_guard_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def release_guard_hash(report: Mapping) -> str:
    """Exact, deterministic hash over the report (``release_guard_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "release_guard_sha256"}
    return _canonical_digest(payload)


def is_release_ready(report: Mapping) -> bool:
    """True only for a coherent ``READY`` verdict; anything else is False."""
    return report.get("ready") is True and report.get("verdict") == VERDICT_READY


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a release-guard report."""
    return canonical(report)


# ---------------------------------------------------------------------------
# Projection into the sibling readiness composer's gate vocabulary.
# ---------------------------------------------------------------------------
_TELEMETRY_TO_READY_REASON = {
    REASON_TELEMETRY_MISSING: READY_REASON_MISSING_EVIDENCE,
    REASON_TELEMETRY_UNBOUND: READY_REASON_HEALTH_UNKNOWN,
    REASON_TELEMETRY_STALE: READY_REASON_HEALTH_UNKNOWN,
    REASON_TELEMETRY_UNKNOWN: READY_REASON_HEALTH_UNKNOWN,
    REASON_TELEMETRY_THRESHOLD_BREACH: READY_REASON_HEALTH_THRESHOLD_BREACH,
}
_GUARD_TO_READY_REASON = {
    REASON_GUARD_MISSING: READY_REASON_MISSING_EVIDENCE,
    REASON_GUARD_DRIFT: READY_REASON_GUARD_DRIFT,
    REASON_GUARD_MISMATCH: READY_REASON_GUARD_DRIFT,
}


def project_to_readiness_gates(report: Mapping) -> dict:
    """Re-key this report into the sibling readiness composer's gate names.

    ``host_health`` / ``dropin_guard`` gate names and the
    ``MISSING_EVIDENCE`` / ``HEALTH_UNKNOWN`` / ``HEALTH_THRESHOLD_BREACH`` /
    ``GUARD_DRIFT`` reasons mirror ``v27_m01_context_health_release_readiness``
    (pinned by tests), so a downstream composer can consume either report.
    """
    gates = report.get("gates")
    if not isinstance(gates, Mapping):
        raise ReleaseGuardError(ERROR_INVALID_INPUT, "report must carry a gates mapping")
    projected = {}
    for gate, ready_gate, table in (
        (GATE_TELEMETRY, READY_GATE_HOST_HEALTH, _TELEMETRY_TO_READY_REASON),
        (GATE_DROPIN_GUARD, READY_GATE_DROPIN_GUARD, _GUARD_TO_READY_REASON),
    ):
        record = gates.get(gate)
        if not isinstance(record, Mapping):
            raise ReleaseGuardError(ERROR_INVALID_INPUT, f"report gates must carry {gate!r}")
        reasons = record.get("reasons")
        mapped = sorted({table[reason] for reason in reasons if reason in table}) if isinstance(reasons, list) else []
        projected[ready_gate] = {
            "passed": record.get("passed") is True,
            "reasons": mapped,
        }
    return projected


# ---------------------------------------------------------------------------
# Wired release entry point -- this guard + the real readiness composer.
# ---------------------------------------------------------------------------
def _composer_guard_input(report: Any) -> Any:
    """Normalize a guard ``Report`` to the payload mapping the composer wants.

    ``v27_m01_context_health_release_readiness`` only accepts mappings (or
    ``None``); a guard ``Report`` object is consumed through ``to_payload()``.
    """
    if report is None:
        return None
    payload = _guard_payload(report)
    return payload if isinstance(payload, dict) else dict(payload)


def assess_host_health_release(
    manifest: Any,
    *,
    frontier_report: Any = None,
    telemetry_snapshot: Any = None,
    guard_report: Any = None,
    now: float,
    max_telemetry_age_s: float = DEFAULT_MAX_TELEMETRY_AGE_S,
    guard_baseline: Any = None,
    waivers: Any = (),
) -> dict:
    """Compose this guard with the existing readiness composer into one verdict.

    REUSES :func:`v27_m01_context_health_release_readiness.assess_release_readiness`
    for the frontier gate and the evidence-annotated release inventory, and
    :func:`evaluate_release_guard` for the strict telemetry (binding + clock)
    and drop-in guard (drift + baseline) gates. Guard evidence is evaluated
    first, so structurally invalid evidence refuses before the composer is
    reached; the composer's ``ReadinessInputError`` and
    ``release_inventory.InventoryError`` propagate unchanged.

    The composed ``verdict`` is ``READY`` only when the composer is ready AND
    both guard gates pass. Merged ``blocking_gates`` / ``blocking_reasons`` use
    the composer's gate vocabulary (via :func:`project_to_readiness_gates`);
    the guard's own raw gate reasons stay visible under
    ``guard_blocking_reasons`` and in the embedded ``release_guard`` report.
    Waivers are never applied to either layer.
    """
    guard_report_doc = evaluate_release_guard(
        telemetry_snapshot,
        guard_report,
        now=now,
        max_telemetry_age_s=max_telemetry_age_s,
        guard_baseline=guard_baseline,
        waivers=waivers,
    )
    readiness_report = readiness_composer.assess_release_readiness(
        manifest,
        frontier_report=frontier_report,
        health_snapshot=telemetry_snapshot,
        guard_report=_composer_guard_input(guard_report),
    )
    projected = project_to_readiness_gates(guard_report_doc)

    gates: dict = {}
    blocking_gates: list = []
    blocking_reasons: set = set()
    for name in readiness_composer.GATES:
        record = readiness_report["gates"][name]
        passed = record["passed"] is True
        reasons: set = set()
        if not passed and record.get("reason"):
            reasons.add(record["reason"])
        extra = projected.get(name)
        if extra is not None and extra["passed"] is not True:
            passed = False
            reasons.update(extra["reasons"])
        gates[name] = {"passed": passed, "reasons": sorted(reasons)}
        if not passed:
            blocking_gates.append(name)
            blocking_reasons.update(f"{name}:{reason}" for reason in sorted(reasons))

    ready = bool(readiness_report["ready"]) and bool(guard_report_doc["ready"])
    report = {
        "schema": COMPOSED_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "now": guard_report_doc["now"],
        "max_telemetry_age_s": guard_report_doc["max_telemetry_age_s"],
        "ready": ready,
        "verdict": VERDICT_READY if ready else VERDICT_BLOCKED,
        "blocking_gates": blocking_gates,
        "blocking_reasons": sorted(blocking_reasons),
        "guard_blocking_gates": list(guard_report_doc["blocking_gates"]),
        "guard_blocking_reasons": list(guard_report_doc["blocking_reasons"]),
        "waivers_ignored": list(guard_report_doc["waivers_ignored"]),
        "gates": gates,
        "release_guard": guard_report_doc,
        "readiness": readiness_report,
    }
    report["composed_release_sha256"] = composed_release_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def composed_release_hash(report: Mapping) -> str:
    """Exact hash over a composed report (``composed_release_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "composed_release_sha256"}
    return _canonical_digest(payload)


__all__ = [
    "SCHEMA",
    "COMPOSED_SCHEMA",
    "SOURCE_REFS",
    "VERDICT_READY",
    "VERDICT_BLOCKED",
    "GATE_TELEMETRY",
    "GATE_DROPIN_GUARD",
    "GATES",
    "REASON_TELEMETRY_MISSING",
    "REASON_TELEMETRY_UNBOUND",
    "REASON_TELEMETRY_STALE",
    "REASON_TELEMETRY_UNKNOWN",
    "REASON_TELEMETRY_THRESHOLD_BREACH",
    "REASON_GUARD_MISSING",
    "REASON_GUARD_DRIFT",
    "REASON_GUARD_MISMATCH",
    "REASON_NOT_WAIVABLE",
    "ERROR_INVALID_TELEMETRY",
    "ERROR_INVALID_GUARD",
    "ERROR_INVALID_INPUT",
    "DEFAULT_MAX_TELEMETRY_AGE_S",
    "ReleaseGuardError",
    "canonical",
    "digest",
    "guard_digest",
    "check_telemetry",
    "check_guard",
    "evaluate_release_guard",
    "release_guard_hash",
    "is_release_ready",
    "export_json",
    "project_to_readiness_gates",
    "assess_host_health_release",
    "composed_release_hash",
]
