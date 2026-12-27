"""V27-M01 context-health + judgment-gate release gate (DEV candidate, M01).

Real wiring, not a parallel candidate: this module imports the actual producer
modules it consumes and calls the existing release-readiness path, then folds
every verdict into one deterministic, fail-closed release gate (PRODUCT:F01,
PRODUCT:F02):

* :mod:`v27_context_budget_frontier` -- frontier report over context/RAM/
  latency configurations (context budget evidence),
* :mod:`v27_host_health_telemetry`   -- host-health snapshot (health evidence),
* ``v28_w7_judgment_gate``           -- claim-provenance graph (judgment
  evidence: ``decision`` COMPLETE/PARTIAL/UNKNOWN over attested claims),
* :mod:`v27_m01_context_health_release_readiness` -- the existing readiness
  composer, invoked for real whenever a release manifest is supplied.

The producer modules are hard imports (with the repository-standard sys.path
fallback): dependency schemas and verdict literals come from the imported
modules themselves (``frontier_mod.SCHEMA`` ...), never from hand-copied
strings, so an interface change surfaces as an import/identity failure instead
of a silently diverging mirror.

Evidence-integrity binding (fail closed, recomputed -- not merely shape-checked):

* ``frontier_sha256`` must be 64-char lowercase hex AND reproduce
  ``SHA-256(canonical({"schema", "ceilings", "frontier"}))`` exactly as
  ``v27_context_budget_frontier`` computes it; a tampered ceiling, a rewritten
  frontier point or a stale digest is refused with
  :data:`ERROR_FRONTIER_DIGEST_MISMATCH`.
* ``snapshot_sha256`` must be 64-char lowercase hex AND reproduce the
  producer's own ``v27_host_health_telemetry.snapshot_hash``; altered
  telemetry whose digest does not match is refused with
  :data:`ERROR_HEALTH_DIGEST_MISMATCH`.
* ``graph_sha256`` is recomputed through the producer's own
  ``v28_w7_judgment_gate.graph_digest`` (mismatch:
  :data:`ERROR_JUDGMENT_DIGEST_MISMATCH`).

A binding proves internal consistency, not origin authenticity: a payload
rewritten *and* re-hashed by an attacker is indistinguishable from an honest
one, which is why coherent-but-degraded evidence (stale, UNKNOWN, non-NOMINAL,
PARTIAL) still blocks readiness through the gate logic itself.

Acceptance mapping (SFD V27-AI-M01-CONTEXT-HEALTH-JUDGMENT-RE-6f31f6f5):

* **"Release readiness consumes context budget frontier and host health
   telemetry outputs deterministically"** -- :func:
  `assess_judgment_release_readiness` binds the frontier gate to a recomputed
  ``frontier_sha256`` and the health gate to a recomputed ``snapshot_sha256``;
  the whole report is a deterministic function of its arguments bound to
  ``gate_sha256`` over a canonical JSON projection (same semantics as
  ``jarvis.core``).
* **"Judgment gate blocks readiness when budget or health evidence is missing
   or degraded"** and **"Stale or degraded health cannot be overridden by a
   passing judgment gate"** -- ``ready`` is true only when all gates pass
   together (AND composition). ``judgment_override_allowed`` is hard-coded
   ``False``: a COMPLETE judgment graph never cancels a
   ``MISSING_BUDGET_EVIDENCE`` / ``MISSING_HEALTH_EVIDENCE`` /
   ``HEALTH_STALE`` / ``HEALTH_UNKNOWN`` / ``HEALTH_THRESHOLD_BREACH`` failure.
* **Real release-readiness integration** -- when a ``manifest`` is supplied,
  the existing ``v27_m01_context_health_release_readiness.assess_release_readiness``
  composer runs for real (its own typed ``ReadinessInputError`` /
  ``release_inventory.InventoryError`` refusals propagate unchanged) and its
  verdict joins the gate set as ``release_readiness``: composer drift (guard
  WARN/BLOCK/REJECT, missing guard evidence, any blocking gate) keeps the
  overall verdict ``ready=False`` even when all three judgment gates pass, and
  the composer's ``readiness_sha256`` + blocking gates + inventory hash are
  recorded in the report.
* **"Missing telemetry or budget evidence fails closed with explicit
   reason"** -- ``None`` evidence is structurally accepted and fails its gate
   with an explicit stable reason; absence is never readiness.
* **"Report records module versions and decision reason without external
   calls"** -- the report carries ``module_versions`` (gate module version plus
   expected/observed schema of every consumed producer, including the
   readiness composer and whether it was wired) and a single
   ``decision_reason`` string naming every blocking gate and reason.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, pure function of its arguments: no network, no subprocess, no
  filesystem access, no wall clock, no randomness, no production mutation, no
  secrets, no external calls of any kind during evaluation. Module imports
  happen at load time; evaluation itself performs no I/O. The only
  I/O-shaped capability reachable through the composed chain
  (``release_inventory.emit_scratch``) is never called here.
* Evidence payloads are never mutated; the report embeds only freshly built
  primitive/copy projections.
* Legitimate-but-insufficient evidence (missing, stale, degraded, not
  admissible, PARTIAL/UNKNOWN judgment, graph pinned to another base SHA,
  composer blocking) blocks readiness with a stable reason. Structurally
  invalid evidence -- non-mapping, foreign schema, malformed or
  non-reproducing digests, missing ceilings/factors/unknown_reasons
  projections, a truth_status or authority_granted value the honest builder
  can never emit -- raises the typed :class:`JudgmentGateInputError` and never
  silently passes.
* ``truth_status`` in the judgment graph is ``UNKNOWN`` by design (provenance
  is not factual truth); a READY verdict here is readiness metadata, not a
  product qualification.

References: PRODUCT:F01 (release gate composition), PRODUCT:F02. This is a
DEV candidate only: not product-qualified.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from collections.abc import Mapping
from typing import Any

# Real wiring: the producers are imported, not mirrored. Hard dependency --
# the gate cannot evaluate what it cannot load. Repository-standard fallback
# pattern (same as v27_m01_context_health_release_readiness).
_HERE = pathlib.Path(__file__).resolve().parent
_M02_DIR = _HERE.parent / "m02"
try:  # pragma: no cover - path already present under unittest discovery
    import v27_context_budget_frontier as frontier_mod
    import v27_host_health_telemetry as health_mod
    import v27_m01_context_health_release_readiness as readiness_mod
    import v28_w7_judgment_gate as judgment_mod
except ImportError:  # pragma: no cover - direct execution without discovery
    for _search_dir in (str(_HERE), str(_M02_DIR)):
        if _search_dir not in sys.path:
            sys.path.insert(0, _search_dir)
    import v27_context_budget_frontier as frontier_mod
    import v27_host_health_telemetry as health_mod
    import v27_m01_context_health_release_readiness as readiness_mod
    import v28_w7_judgment_gate as judgment_mod

SCHEMA = "jarvis.m01.context_health_judgment_release_gate/1"
MODULE = "v27_context_health_judgment_release_gate"
MODULE_VERSION = "2.0.0"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

# Producer schemas are DERIVED from the imported modules: an interface change
# surfaces as an import failure or identity mismatch, never as a silent mirror
# drift.
FRONTIER_SCHEMA = frontier_mod.SCHEMA
HEALTH_SCHEMA = health_mod.SCHEMA
JUDGMENT_GRAPH_SCHEMA = judgment_mod.GRAPH_SCHEMA
READINESS_SCHEMA = readiness_mod.SCHEMA

DEPENDENCY_SCHEMAS = {
    "v27_context_budget_frontier": FRONTIER_SCHEMA,
    "v27_host_health_telemetry": HEALTH_SCHEMA,
    "v28_w7_judgment_gate": JUDGMENT_GRAPH_SCHEMA,
    "v27_m01_context_health_release_readiness": READINESS_SCHEMA,
}

GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"
GATE_JUDGMENT = "judgment"
GATES = (GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH, GATE_JUDGMENT)
# Fourth gate, evaluated only when a release manifest is supplied: the REAL
# v27_m01_context_health_release_readiness composer path.
COMPOSER_GATE = "release_readiness"

# Verdict literals come from the imported producers themselves.
FRONTIER_STATUS_ADMISSIBLE = frontier_mod.STATUS_ADMISSIBLE
HEALTH_STATUS_OK = health_mod.STATUS_OK
TIER_NOMINAL = health_mod.TIER_NOMINAL
TIER_ELEVATED = health_mod.TIER_ELEVATED
TIER_CRITICAL = health_mod.TIER_CRITICAL
BREACH_TIERS = (TIER_ELEVATED, TIER_CRITICAL)
PROBE_STALE = health_mod.REASON_STALE_PROBE
JUDGMENT_DECISION_COMPLETE = judgment_mod.COMPLETE
JUDGMENT_DECISIONS = (judgment_mod.COMPLETE, judgment_mod.PARTIAL, judgment_mod.UNKNOWN)
JUDGMENT_TRUTH_UNKNOWN = judgment_mod.UNKNOWN  # truth_status is always UNKNOWN

# Stable gate-failure (blocking) reasons.
REASON_MISSING_BUDGET_EVIDENCE = "MISSING_BUDGET_EVIDENCE"
REASON_MISSING_HEALTH_EVIDENCE = "MISSING_HEALTH_EVIDENCE"
REASON_MISSING_JUDGMENT_EVIDENCE = "MISSING_JUDGMENT_EVIDENCE"
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_HEALTH_STALE = "HEALTH_STALE"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_JUDGMENT_STALE_BASE = "JUDGMENT_STALE_BASE"
REASON_JUDGMENT_INCOMPLETE = "JUDGMENT_INCOMPLETE"
REASON_READINESS_COMPOSER_BLOCKED = "READINESS_COMPOSER_BLOCKED"
REASON_ALL_GATES_PASS = "ALL_GATES_PASS"

# Stable structural-refusal reasons (typed exceptions).
ERROR_INVALID_BASE_SHA = "INVALID_BASE_SHA"
ERROR_INVALID_FRONTIER = "INVALID_FRONTIER"
ERROR_INVALID_HEALTH = "INVALID_HEALTH"
ERROR_INVALID_JUDGMENT = "INVALID_JUDGMENT"
ERROR_FRONTIER_DIGEST_MISMATCH = "FRONTIER_DIGEST_MISMATCH"
ERROR_HEALTH_DIGEST_MISMATCH = "HEALTH_DIGEST_MISMATCH"
ERROR_JUDGMENT_DIGEST_MISMATCH = "JUDGMENT_DIGEST_MISMATCH"
ERROR_JUDGMENT_TRUTH_FABRICATED = "JUDGMENT_TRUTH_FABRICATED"
ERROR_JUDGMENT_AUTHORITY_FABRICATED = "JUDGMENT_AUTHORITY_FABRICATED"

LIMITS = (
    "READY binds budget, host-health, judgment and (when a manifest is supplied) the existing release-readiness composer verdict together; absence, staleness or degradation fails closed.",
    "A passing judgment gate never overrides missing, stale or degraded health or budget evidence, nor a blocking release-readiness composer.",
    "Digest bindings are recomputed from the evidence payloads; a binding proves internal consistency, not origin authenticity.",
    "READY is readiness metadata over declared evidence; the graph truth_status stays UNKNOWN and this is not a product qualification.",
)

_BASE_SHA = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class JudgmentGateInputError(ValueError):
    """Typed refusal with a stable ``reason`` for structurally invalid evidence."""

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


# ---------------------------------------------------------------------------
# Validation helpers.
# ---------------------------------------------------------------------------
def _require_evidence(value: Any, reason: str, detail: str) -> Mapping | None:
    """Return the mapping, ``None`` for absent evidence, else raise."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise JudgmentGateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_schema(evidence: Mapping, expected: str, reason: str) -> str:
    observed = evidence.get("schema")
    if observed != expected:
        raise JudgmentGateInputError(reason, f"expected schema {expected!r}, got {observed!r}")
    return observed


def _require_str(value: Any, reason: str, detail: str) -> str:
    if not isinstance(value, str):
        raise JudgmentGateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_hex(value: Any, length: int, reason: str, detail: str) -> str:
    pattern = _SHA256 if length == 64 else _BASE_SHA
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise JudgmentGateInputError(reason, f"{detail}: expected {length}-char lowercase hex, got {value!r}")
    return value


def _require_list(value: Any, reason: str, detail: str) -> list:
    if not isinstance(value, list):
        raise JudgmentGateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _require_mapping_field(value: Any, reason: str, detail: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise JudgmentGateInputError(reason, f"{detail}, got {type(value).__name__}")
    return value


def _passed(detail: str) -> dict:
    return {"passed": True, "reason": None, "detail": detail}


def _failed(reason: str, detail: str) -> dict:
    return {"passed": False, "reason": reason, "detail": detail}


# ---------------------------------------------------------------------------
# Gate 1 -- context budget frontier evidence (digest RECOMPUTED).
# ---------------------------------------------------------------------------
def _recomputed_frontier_sha(report: Mapping) -> str:
    """Rebuild the exact ``frontier_sha256`` the frontier producer emits.

    Mirrors ``v27_context_budget_frontier._frontier_digest`` over the payload
    fields the report itself declares (``ceilings`` + ``frontier``), using the
    producer module's own canonical/digest helpers.
    """
    payload = {
        "schema": frontier_mod.SCHEMA,
        "ceilings": dict(_require_mapping_field(report.get("ceilings"), ERROR_INVALID_FRONTIER,
                                                "frontier report must carry a ceilings mapping")),
        "frontier": report.get("frontier"),
    }
    try:
        return frontier_mod.digest(frontier_mod.canonical(payload).encode("utf-8"))
    except (TypeError, ValueError) as err:
        raise JudgmentGateInputError(ERROR_INVALID_FRONTIER, f"frontier report is not canonically representable: {err}") from err


def _gate_context_budget(report: Any) -> tuple[dict, dict]:
    """Evaluate the frontier gate; returns ``(gate_record, binding)``."""
    evidence = _require_evidence(report, ERROR_INVALID_FRONTIER, "frontier report must be a mapping")
    if evidence is None:
        gate = _failed(REASON_MISSING_BUDGET_EVIDENCE, "no context budget frontier report supplied")
        return gate, {"status": None, "frontier_size": None, "frontier_sha256": None}
    _require_schema(evidence, FRONTIER_SCHEMA, ERROR_INVALID_FRONTIER)
    status = _require_str(evidence.get("status"), ERROR_INVALID_FRONTIER, "frontier status must be a string")
    frontier = _require_list(evidence.get("frontier"), ERROR_INVALID_FRONTIER, "frontier report must carry a list frontier")
    _require_mapping_field(evidence.get("ceilings"), ERROR_INVALID_FRONTIER,
                           "frontier report must carry a ceilings mapping")
    declared_sha = _require_hex(evidence.get("frontier_sha256"), 64, ERROR_INVALID_FRONTIER,
                                "frontier_sha256 must be a SHA-256 hex digest")
    recomputed_sha = _recomputed_frontier_sha(evidence)
    if recomputed_sha != declared_sha:
        raise JudgmentGateInputError(
            ERROR_FRONTIER_DIGEST_MISMATCH,
            f"declared frontier_sha256 {declared_sha} does not reproduce {recomputed_sha} from the reported ceilings/frontier",
        )
    binding = {"status": status, "frontier_size": len(frontier), "frontier_sha256": declared_sha}
    if status != FRONTIER_STATUS_ADMISSIBLE:
        return (_failed(
            REASON_FRONTIER_NOT_ADMISSIBLE,
            f"frontier status {status!r} has no admissible point under the configured ceilings",
        ), binding)
    if not frontier:
        return (_failed(
            REASON_FRONTIER_EMPTY,
            "frontier report is admissible-status but carries an empty frontier",
        ), binding)
    return (_passed(f"frontier carries {len(frontier)} admissible point(s)"), binding)


# ---------------------------------------------------------------------------
# Gate 2 -- host health telemetry evidence (digest RECOMPUTED).
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list[dict]:
    """Every pressure factor at/above the ELEVATED threshold (never dropped)."""
    breaches: list[dict] = []
    for factor in _require_list(snapshot.get("factors"), ERROR_INVALID_HEALTH, "health snapshot must carry a list factors"):
        if not isinstance(factor, Mapping):
            raise JudgmentGateInputError(ERROR_INVALID_HEALTH, "each health factor must be a mapping")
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


def _stale_probes(snapshot: Mapping) -> list[str]:
    """Probe names the telemetry collector explicitly marked stale."""
    stale: list[str] = []
    for entry in _require_list(snapshot.get("unknown_reasons"), ERROR_INVALID_HEALTH,
                               "health snapshot must carry a list unknown_reasons"):
        if not isinstance(entry, Mapping):
            raise JudgmentGateInputError(ERROR_INVALID_HEALTH, "each unknown reason must be a mapping")
        if entry.get("reason") == PROBE_STALE:
            stale.append(str(entry.get("probe")))
    return sorted(stale)


def _gate_host_health(snapshot: Any) -> tuple[dict, dict]:
    """Evaluate the health gate: stale, unknown or breached health never passes."""
    evidence = _require_evidence(snapshot, ERROR_INVALID_HEALTH, "health snapshot must be a mapping")
    if evidence is None:
        gate = _failed(REASON_MISSING_HEALTH_EVIDENCE, "no host health telemetry snapshot supplied")
        return gate, {"status": None, "tier": None, "snapshot_sha256": None,
                      "breaches": [], "stale_probes": []}
    _require_schema(evidence, HEALTH_SCHEMA, ERROR_INVALID_HEALTH)
    status = _require_str(evidence.get("status"), ERROR_INVALID_HEALTH, "health status must be a string")
    tier = evidence.get("tier")
    if tier is not None and not isinstance(tier, str):
        raise JudgmentGateInputError(ERROR_INVALID_HEALTH, "health tier must be a string or None")
    declared_sha = _require_hex(evidence.get("snapshot_sha256"), 64, ERROR_INVALID_HEALTH,
                                "health snapshot_sha256 must be a SHA-256 hex digest")
    breaches = _health_breaches(evidence)
    stale = _stale_probes(evidence)
    # Recompute with the producer's own hash function: telemetry whose content
    # does not reproduce its declared digest is refused, never consumed.
    try:
        recomputed_sha = health_mod.snapshot_hash(evidence)
    except (TypeError, ValueError) as err:
        raise JudgmentGateInputError(ERROR_INVALID_HEALTH, f"health snapshot is not canonically representable: {err}") from err
    if recomputed_sha != declared_sha:
        raise JudgmentGateInputError(
            ERROR_HEALTH_DIGEST_MISMATCH,
            f"declared snapshot_sha256 {declared_sha} does not reproduce {recomputed_sha} from the snapshot payload",
        )
    binding = {"status": status, "tier": tier, "snapshot_sha256": declared_sha,
               "breaches": breaches, "stale_probes": stale}
    if status != HEALTH_STATUS_OK:
        if stale:
            return (_failed(
                REASON_HEALTH_STALE,
                f"host health telemetry is stale for probe(s): {', '.join(stale)}; stale health is not a heartbeat",
            ), binding)
        return (_failed(
            REASON_HEALTH_UNKNOWN,
            f"host health telemetry status {status!r}: no honest heartbeat, readiness cannot pass",
        ), binding)
    if tier in BREACH_TIERS:
        dimensions = ", ".join(str(b.get("dimension")) for b in breaches) or str(tier)
        return (_failed(
            REASON_HEALTH_THRESHOLD_BREACH,
            f"host health tier {tier} breaches the frozen threshold(s): {dimensions}",
        ), binding)
    if tier != TIER_NOMINAL:
        return (_failed(
            REASON_HEALTH_UNKNOWN,
            f"host health tier {tier!r} does not demonstrate a NOMINAL heartbeat",
        ), binding)
    return (_passed("host health is OK at NOMINAL pressure"), binding)


# ---------------------------------------------------------------------------
# Gate 3 -- judgment (claim provenance) evidence (digest RECOMPUTED).
# ---------------------------------------------------------------------------
def _verify_graph_digest(graph: Mapping, declared: str) -> None:
    """Recompute the graph digest with the producer's own function."""
    try:
        if isinstance(graph, dict):
            recomputed = judgment_mod.graph_digest(graph)
        else:
            body = {key: value for key, value in graph.items() if key != "graph_sha256"}
            recomputed = digest(canonical(body).encode("utf-8"))
    except (TypeError, ValueError) as err:
        raise JudgmentGateInputError(ERROR_INVALID_JUDGMENT, f"judgment graph is not canonically representable: {err}") from err
    if recomputed != declared:
        raise JudgmentGateInputError(
            ERROR_JUDGMENT_DIGEST_MISMATCH,
            f"declared graph_sha256 {declared} does not reproduce {recomputed}",
        )


def _gate_judgment(graph: Any, base_sha: str) -> tuple[dict, dict]:
    """Evaluate the judgment gate; COMPLETE binds the expected base SHA."""
    evidence = _require_evidence(graph, ERROR_INVALID_JUDGMENT, "judgment graph must be a mapping")
    if evidence is None:
        gate = _failed(REASON_MISSING_JUDGMENT_EVIDENCE, "no judgment (claim provenance) graph supplied")
        return gate, {"decision": None, "base_sha": None, "graph_sha256": None,
                      "claim_count": None, "unknown_count": None}
    _require_schema(evidence, JUDGMENT_GRAPH_SCHEMA, ERROR_INVALID_JUDGMENT)
    decision = _require_str(evidence.get("decision"), ERROR_INVALID_JUDGMENT, "judgment decision must be a string")
    if decision not in JUDGMENT_DECISIONS:
        raise JudgmentGateInputError(ERROR_INVALID_JUDGMENT, f"unknown judgment decision {decision!r}")
    truth = evidence.get("truth_status")
    if truth != JUDGMENT_TRUTH_UNKNOWN:
        raise JudgmentGateInputError(
            ERROR_JUDGMENT_TRUTH_FABRICATED,
            f"judgment graph truth_status must be {JUDGMENT_TRUTH_UNKNOWN!r} (provenance is not truth), got {truth!r}",
        )
    if evidence.get("authority_granted") is not False:
        raise JudgmentGateInputError(
            ERROR_JUDGMENT_AUTHORITY_FABRICATED,
            "judgment graph authority_granted must be false; a provenance graph grants no authority",
        )
    graph_base = _require_hex(evidence.get("base_sha"), 40, ERROR_INVALID_JUDGMENT,
                              "judgment graph base_sha must be a 40-char hex commit SHA")
    declared_sha = _require_hex(evidence.get("graph_sha256"), 64, ERROR_INVALID_JUDGMENT,
                                "judgment graph_sha256 must be a SHA-256 hex digest")
    claims = _require_list(evidence.get("claims"), ERROR_INVALID_JUDGMENT, "judgment graph must carry a list claims")
    unknowns = _require_list(evidence.get("unknowns"), ERROR_INVALID_JUDGMENT, "judgment graph must carry a list unknowns")
    _verify_graph_digest(evidence, declared_sha)
    binding = {"decision": decision, "base_sha": graph_base, "graph_sha256": declared_sha,
               "claim_count": len(claims), "unknown_count": len(unknowns)}
    if graph_base != base_sha:
        return (_failed(
            REASON_JUDGMENT_STALE_BASE,
            f"judgment graph is pinned to base_sha {graph_base}, not the release base_sha {base_sha}",
        ), binding)
    if decision != JUDGMENT_DECISION_COMPLETE:
        return (_failed(
            REASON_JUDGMENT_INCOMPLETE,
            f"judgment decision {decision!r}: provenance is not COMPLETE over the declared claims",
        ), binding)
    return (_passed("judgment provenance is COMPLETE on the release base SHA"), binding)


# ---------------------------------------------------------------------------
# Gate 4 -- the REAL existing release-readiness composer path.
# ---------------------------------------------------------------------------
def _gate_release_readiness(manifest: Any, frontier_report: Any,
                            health_snapshot: Any, guard_report: Any) -> tuple[dict, dict]:
    """Call ``v27_m01_context_health_release_readiness.assess_release_readiness``.

    This is the actual wiring into the existing release-readiness path: the
    sibling composer runs unmodified over the same frontier/health evidence
    plus the caller's manifest and drop-in guard payload. Its typed refusals
    (``ReadinessInputError``, ``release_inventory.InventoryError``) propagate
    unchanged -- a malformed manifest is a refusal, never a pass.
    """
    composed = readiness_mod.assess_release_readiness(
        manifest,
        frontier_report=frontier_report,
        health_snapshot=health_snapshot,
        guard_report=guard_report,
    )
    blocking = list(composed["blocking_gates"])
    if composed["ready"] is True and not blocking:
        gate = _passed("existing release-readiness composer reports ready=True")
    else:
        gate = _failed(
            REASON_READINESS_COMPOSER_BLOCKED,
            "existing release-readiness composer blocks: " + (", ".join(blocking) or "no ready verdict"),
        )
    binding = {
        "composer_schema": composed["schema"],
        "readiness_sha256": composed["readiness_sha256"],
        "composer_blocking_gates": blocking,
        "inventory_sha256": composed["inventory"]["inventory_sha256"],
    }
    return gate, binding


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def assess_judgment_release_readiness(
    frontier_report: Any,
    health_snapshot: Any,
    judgment_graph: Any,
    *,
    base_sha: str,
    manifest: Any = None,
    guard_report: Any = None,
) -> dict:
    """Compose budget + health + judgment evidence into one fail-closed verdict.

    Each evidence argument is the producer's own payload (frontier report,
    health snapshot, claim-provenance graph) or ``None``; ``None`` fails its
    gate closed with an explicit missing-evidence reason, never open.
    ``base_sha`` is the 40-char lowercase release commit SHA the judgment graph
    must be pinned to.

    When ``manifest`` is supplied, the existing
    ``v27_m01_context_health_release_readiness`` composer is invoked for real
    (``guard_report`` forwarded to it) and its verdict joins the gate set as
    ``release_readiness``: overall ``ready`` ANDs every gate, so composer
    degradation can never be overridden by the judgment gates.

    Returns a report with ``ready``, ``blocking_gates``, ``decision_reason``,
    per-gate records bound to producer digests RECOMPUTED from the evidence,
    ``module_versions``, ``release_readiness`` wiring state,
    ``judgment_override_allowed`` (always ``False``) and an exact
    ``gate_sha256``. Evaluation performs no I/O of any kind and mutates no
    input.
    """
    base = _require_hex(base_sha, 40, ERROR_INVALID_BASE_SHA, "release base_sha")

    budget, budget_binding = _gate_context_budget(frontier_report)
    health, health_binding = _gate_host_health(health_snapshot)
    judgment, judgment_binding = _gate_judgment(judgment_graph, base)

    gates = {
        GATE_CONTEXT_BUDGET: {**budget, **budget_binding},
        GATE_HOST_HEALTH: {**health, **health_binding},
        GATE_JUDGMENT: {**judgment, **judgment_binding},
    }
    composed = None
    if manifest is not None:
        composer, composer_binding = _gate_release_readiness(
            manifest, frontier_report, health_snapshot, guard_report,
        )
        composed = {
            "schema": composer_binding["composer_schema"],
            "ready": composer["passed"],
            "blocking_gates": composer_binding["composer_blocking_gates"],
            "readiness_sha256": composer_binding["readiness_sha256"],
        }
        gates[COMPOSER_GATE] = {**composer, **composer_binding}

    blocking = [name for name, record in gates.items() if not record["passed"]]
    if blocking:
        failures = "; ".join(f"{name}={gates[name]['reason']}" for name in blocking)
        decision_reason = f"BLOCKED: {failures}"
    else:
        decision_reason = f"{REASON_ALL_GATES_PASS}: budget, host health and judgment evidence all pass"

    def _observed_schema(payload: Any) -> str | None:
        return None if payload is None else payload.get("schema")

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "base_sha": base,
        "module_versions": {
            "gate": {"module": MODULE, "version": MODULE_VERSION, "schema": SCHEMA},
            "consumed": {
                "v27_context_budget_frontier": {
                    "expected_schema": FRONTIER_SCHEMA,
                    "observed_schema": _observed_schema(frontier_report),
                },
                "v27_host_health_telemetry": {
                    "expected_schema": HEALTH_SCHEMA,
                    "observed_schema": _observed_schema(health_snapshot),
                },
                "v28_w7_judgment_gate": {
                    "expected_schema": JUDGMENT_GRAPH_SCHEMA,
                    "observed_schema": _observed_schema(judgment_graph),
                },
                "v27_m01_context_health_release_readiness": {
                    "expected_schema": READINESS_SCHEMA,
                    "observed_schema": composed["schema"] if composed else None,
                },
            },
        },
        "release_readiness": {
            "wired": composed is not None,
            "expected_schema": READINESS_SCHEMA,
            "readiness_sha256": composed["readiness_sha256"] if composed else None,
            "composer_ready": composed["ready"] if composed else None,
            "composer_blocking_gates": composed["blocking_gates"] if composed else [],
        },
        "judgment_override_allowed": False,
        "gates": gates,
        "ready": not blocking,
        "blocking_gates": blocking,
        "decision_reason": decision_reason,
        "external_effects": "NONE",
        "limits": list(LIMITS),
    }
    report["gate_sha256"] = gate_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def gate_hash(report: Mapping) -> str:
    """Exact deterministic hash over the report (``gate_sha256`` excluded)."""
    payload = {key: value for key, value in report.items() if key != "gate_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_release_ready(report: Mapping) -> bool:
    """True only when every gate passed; ``False`` for any degraded report."""
    return report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness report."""
    return canonical(report)


__all__ = [
    "SCHEMA",
    "MODULE",
    "MODULE_VERSION",
    "SOURCE_REFS",
    "DEPENDENCY_SCHEMAS",
    "FRONTIER_SCHEMA",
    "HEALTH_SCHEMA",
    "JUDGMENT_GRAPH_SCHEMA",
    "READINESS_SCHEMA",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATE_JUDGMENT",
    "COMPOSER_GATE",
    "GATES",
    "REASON_ALL_GATES_PASS",
    "REASON_MISSING_BUDGET_EVIDENCE",
    "REASON_MISSING_HEALTH_EVIDENCE",
    "REASON_MISSING_JUDGMENT_EVIDENCE",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_HEALTH_STALE",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_JUDGMENT_STALE_BASE",
    "REASON_JUDGMENT_INCOMPLETE",
    "REASON_READINESS_COMPOSER_BLOCKED",
    "ERROR_INVALID_BASE_SHA",
    "ERROR_INVALID_FRONTIER",
    "ERROR_INVALID_HEALTH",
    "ERROR_INVALID_JUDGMENT",
    "ERROR_FRONTIER_DIGEST_MISMATCH",
    "ERROR_HEALTH_DIGEST_MISMATCH",
    "ERROR_JUDGMENT_DIGEST_MISMATCH",
    "ERROR_JUDGMENT_TRUTH_FABRICATED",
    "ERROR_JUDGMENT_AUTHORITY_FABRICATED",
    "JudgmentGateInputError",
    "assess_judgment_release_readiness",
    "gate_hash",
    "is_release_ready",
    "export_json",
    "canonical",
    "digest",
    "frontier_mod",
    "health_mod",
    "judgment_mod",
    "readiness_mod",
]
