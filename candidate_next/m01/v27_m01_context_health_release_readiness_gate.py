"""V27-M01 context-budget + host-health + release-inventory readiness gate.

Combines the three existing M01 candidates into ONE deterministic readiness
report (PRODUCT:F01, PRODUCT:F03):

* :mod:`v27_context_budget_frontier` -- frontier report over context/RAM/
  latency configurations (admissible point required),
* :mod:`v27_host_health_telemetry`   -- host-health snapshot (OK + NOMINAL
  required, honest UNKNOWN never treated as a heartbeat),
* :mod:`release_inventory`           -- release inventory (REUSE: its public
  ``inventory_hash`` re-verifies the caller-supplied inventory binding).

Acceptance mapping (SFD V27-AI-M01-M01-CONTEXT-HEALTH-RELEASE):

* "Readiness gate combines context budget frontier, host health telemetry, and
  release inventory into one deterministic report" --
  :func:`assess_readiness` consumes all three signals and emits one report
  bound to ``gate_sha256`` over a canonical JSON projection.
* "Report records each input status and blocks readiness only when a required
  signal is missing or unhealthy" -- every gate is recorded with an explicit
  status (:data:`STATUS_OK`, ``MISSING``, ``UNHEALTHY``, ``UNREADABLE``), a
  stable ``reason`` and a detail line; ``ready`` is ``True`` only when all
  three statuses are ``OK``.
* "Unhealthy host telemetry or missing release inventory blocks readiness with
  an explicit reason" -- ELEVATED/CRITICAL tiers fail with
  :data:`REASON_HEALTH_THRESHOLD_BREACH`, an honest UNKNOWN snapshot fails with
  :data:`REASON_HEALTH_UNKNOWN`, and a missing inventory fails with
  :data:`REASON_MISSING_INVENTORY`; ``blocking_reasons`` names every failure in
  fixed gate order.
* "Gate performs no mutation and fails closed when any required input cannot be
  read" -- inputs are never mutated (bindings are fresh, sanitized copies); an
  input that is absent, unparseable, structurally invalid, digest-inconsistent
  or produced by a raising loader is classified ``MISSING``/``UNREADABLE`` and
  blocks readiness. Embedded digests are MANDATORY for every required signal:
  a frontier report without ``frontier_sha256`` or a health snapshot without
  ``snapshot_sha256`` is a forged unsigned payload and is rejected
  (``FRONTIER_DIGEST_MISSING``/``HEALTH_DIGEST_MISSING``), exactly like an
  inventory without ``inventory_sha256``. The gate core performs no I/O at
  all: callers who want to read a file pass a zero-argument loader and the
  gate records the read failure closed instead of raising.

Inputs are accepted as in-memory mappings, as canonical JSON text (str/bytes,
parsed with ``json.loads`` and re-verified against their embedded digests), or
as zero-argument loader callables supplied by the caller.

Wiring (integration point for the three read-only M01 candidates):

* :func:`run_readiness_gate` is the pipeline entry point -- it feeds raw
  caller inputs through the three real producers (``evaluate_frontier``,
  ``build_snapshot``, ``build_inventory``) and pipes their fresh outputs
  into :func:`assess_readiness`; a producer that refuses its input is
  recorded as an ``UNREADABLE`` gate and never re-raised.
* :func:`main` is the CLI entry point over three caller-supplied JSON files
  (exit 0 READY, 1 BLOCKED, 4 usage); it reads only those three paths and
  writes only to stdout.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib-first Python: deterministic function of its arguments, no
  network, no subprocess, no ambient filesystem access, no production
  mutation, no secrets, no mutation of any caller object. The gate core
  (:func:`assess_readiness` / :func:`run_readiness_gate`) performs no I/O at
  all; only :func:`main` touches storage, and only to READ the three explicit
  JSON paths it was handed as arguments.
* Deterministic output: identical inputs always produce the identical report
  and the identical ``gate_sha256`` (canonical/SHA-256 semantics reused from
  ``release_inventory``, itself matching ``jarvis.core``).

References: PRODUCT:F01 (release gate composition), PRODUCT:F03. This is a DEV
candidate only: not product-qualified and NOT a production release decision.
"""
from __future__ import annotations

import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - path already present under unittest discovery
    import release_inventory as ri
    import v27_context_budget_frontier as bf
    import v27_host_health_telemetry as ht
except ImportError:  # pragma: no cover - direct execution without discovery
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_inventory as ri
    import v27_context_budget_frontier as bf
    import v27_host_health_telemetry as ht

SCHEMA = "jarvis.m01.context_health_release_readiness_gate/1"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F03")

# Canonical/digest semantics REUSED from release_inventory (jarvis.core-identical).
canonical = ri.canonical
digest = ri.digest

# ---------------------------------------------------------------------------
# Gates, report statuses and input statuses.
# ---------------------------------------------------------------------------
GATE_CONTEXT_BUDGET = "context_budget"
GATE_HOST_HEALTH = "host_health"
GATE_RELEASE_INVENTORY = "release_inventory"
GATES = (GATE_CONTEXT_BUDGET, GATE_HOST_HEALTH, GATE_RELEASE_INVENTORY)

STATUS_READY = "READY"
STATUS_BLOCKED = "BLOCKED"

INPUT_STATUS_OK = "OK"
INPUT_STATUS_MISSING = "MISSING"
INPUT_STATUS_UNHEALTHY = "UNHEALTHY"
INPUT_STATUS_UNREADABLE = "UNREADABLE"
INPUT_STATUSES = (
    INPUT_STATUS_OK,
    INPUT_STATUS_MISSING,
    INPUT_STATUS_UNHEALTHY,
    INPUT_STATUS_UNREADABLE,
)

# Literals mirrored from the integration targets (mirrored, not required, so
# this gate stays a pure consumer of their payloads).
FRONTIER_STATUS_ADMISSIBLE = bf.STATUS_ADMISSIBLE
HEALTH_STATUS_OK = ht.STATUS_OK
TIER_NOMINAL = ht.TIER_NOMINAL
BREACH_TIERS = (ht.TIER_ELEVATED, ht.TIER_CRITICAL)

# ---------------------------------------------------------------------------
# Stable blocking reasons (explicit per the SFD negative acceptance).
# ---------------------------------------------------------------------------
REASON_MISSING_CONTEXT_BUDGET = "MISSING_CONTEXT_BUDGET"
REASON_UNREADABLE_CONTEXT_BUDGET = "UNREADABLE_CONTEXT_BUDGET"
REASON_FRONTIER_NOT_ADMISSIBLE = "FRONTIER_NOT_ADMISSIBLE"
REASON_FRONTIER_EMPTY = "FRONTIER_EMPTY"
REASON_FRONTIER_DIGEST_MISSING = "FRONTIER_DIGEST_MISSING"
REASON_FRONTIER_DIGEST_MISMATCH = "FRONTIER_DIGEST_MISMATCH"

REASON_MISSING_HEALTH = "MISSING_HEALTH_TELEMETRY"
REASON_UNREADABLE_HEALTH = "UNREADABLE_HEALTH_TELEMETRY"
REASON_HEALTH_DIGEST_MISSING = "HEALTH_DIGEST_MISSING"
REASON_HEALTH_DIGEST_MISMATCH = "HEALTH_DIGEST_MISMATCH"
REASON_HEALTH_UNKNOWN = "HEALTH_STATUS_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"

REASON_MISSING_INVENTORY = "MISSING_RELEASE_INVENTORY"
REASON_UNREADABLE_INVENTORY = "UNREADABLE_RELEASE_INVENTORY"
REASON_INVENTORY_DIGEST_MISMATCH = "RELEASE_INVENTORY_DIGEST_MISMATCH"
REASON_INVENTORY_EMPTY = "RELEASE_INVENTORY_EMPTY"

BLOCKING_REASONS = (
    REASON_MISSING_CONTEXT_BUDGET,
    REASON_UNREADABLE_CONTEXT_BUDGET,
    REASON_FRONTIER_NOT_ADMISSIBLE,
    REASON_FRONTIER_EMPTY,
    REASON_FRONTIER_DIGEST_MISSING,
    REASON_FRONTIER_DIGEST_MISMATCH,
    REASON_MISSING_HEALTH,
    REASON_UNREADABLE_HEALTH,
    REASON_HEALTH_DIGEST_MISSING,
    REASON_HEALTH_DIGEST_MISMATCH,
    REASON_HEALTH_UNKNOWN,
    REASON_HEALTH_THRESHOLD_BREACH,
    REASON_MISSING_INVENTORY,
    REASON_UNREADABLE_INVENTORY,
    REASON_INVENTORY_DIGEST_MISMATCH,
    REASON_INVENTORY_EMPTY,
)


class _Missing(Exception):
    """Internal control flow: a required input was not supplied."""


class _Unreadable(Exception):
    """Internal control flow: a required input cannot be read/trusted."""


class _BuilderFailure:
    """Internal marker: a wired producer raised instead of returning a payload.

    Produced by :func:`_build_step` inside :func:`run_readiness_gate` and
    consumed by :func:`_load_input`, so a refusing producer becomes an
    ``UNREADABLE`` gate instead of escaping the report.
    """

    def __init__(self, builder: str, error: BaseException) -> None:
        self.builder = builder
        self.detail = f"{type(error).__name__}: {error}"


def _empty_binding() -> dict:
    return {}


def _gate_record(gate: str, status: str, reason: str | None, detail: str, binding: dict) -> dict:
    return {
        "gate": gate,
        "status": status,
        "reason": reason,
        "detail": detail,
        "binding": binding,
    }


# ---------------------------------------------------------------------------
# Input loading (pure: the gate itself never touches the filesystem).
# ---------------------------------------------------------------------------
def _load_input(value: Any, label: str) -> Mapping:
    """Return a readable mapping for ``value`` or raise ``_Missing``/``_Unreadable``.

    Accepts a mapping, canonical JSON text (parsed with ``json.loads``) or a
    zero-argument loader callable supplied by the caller. A loader that raises
    or returns ``None`` fails closed as ``UNREADABLE``/``MISSING`` -- the gate
    performs no I/O of its own and never lets a read error escape.
    """
    if isinstance(value, _BuilderFailure):
        raise _Unreadable(
            f"{label} could not be built by {value.builder}: {value.detail}"
        )
    if value is None:
        raise _Missing(f"no {label} supplied")
    if callable(value) and not isinstance(value, Mapping):
        try:
            value = value()
        except Exception as err:  # noqa: BLE001 - fail closed on any loader failure
            raise _Unreadable(f"loader for {label} raised {type(err).__name__}: {err}") from err
        if value is None:
            raise _Missing(f"loader for {label} returned no data")
    if isinstance(value, (str, bytes, bytearray)):
        try:
            value = json.loads(value)
        except (ValueError, UnicodeDecodeError) as err:
            raise _Unreadable(f"{label} is not readable JSON: {err}") from err
    if not isinstance(value, Mapping):
        raise _Unreadable(f"{label} must be a mapping, got {type(value).__name__}")
    return value


def _copy_scalar(value: Any) -> Any:
    """Return a canonical-JSON-safe scalar copy (anything else becomes None)."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return None


def _safe_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


# ---------------------------------------------------------------------------
# Gate 1 -- context budget frontier.
# ---------------------------------------------------------------------------
def _assess_context_budget(value: Any) -> dict:
    gate = GATE_CONTEXT_BUDGET
    try:
        report = _load_input(value, "context budget frontier report")
    except _Missing as err:
        return _gate_record(gate, INPUT_STATUS_MISSING, REASON_MISSING_CONTEXT_BUDGET, str(err), _empty_binding())
    except _Unreadable as err:
        return _gate_record(gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_CONTEXT_BUDGET, str(err), _empty_binding())

    status = report.get("status")
    if not isinstance(status, str):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_CONTEXT_BUDGET,
            f"frontier status must be a string, got {type(status).__name__}", _empty_binding(),
        )
    frontier = report.get("frontier")
    if not isinstance(frontier, list) or any(not isinstance(point, Mapping) for point in frontier):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_CONTEXT_BUDGET,
            "frontier report must carry a list of mapping points", _empty_binding(),
        )
    sha = report.get("frontier_sha256")
    if sha is not None and not isinstance(sha, str):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_CONTEXT_BUDGET,
            f"frontier_sha256 must be a string or None, got {type(sha).__name__}", _empty_binding(),
        )
    binding = {"status": status, "frontier_size": len(frontier), "frontier_sha256": sha}

    # The embedded digest is mandatory: an unsigned hand-forged report is never
    # trusted (fail closed).  Re-verify with the evaluator's own digest
    # function, so the recomputation is exactly the builder's semantics.
    if sha is None:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_FRONTIER_DIGEST_MISSING,
            "frontier report carries no embedded frontier_sha256: an unsigned "
            "report is not bound to the evaluator and readiness fails closed", binding,
        )
    ceilings = report.get("ceilings")
    try:
        if not isinstance(ceilings, Mapping):
            raise ValueError("ceilings mapping is missing")
        # Same-package sibling reuse: the evaluator's own digest function.
        recomputed = bf._frontier_digest(bf.Ceilings(**dict(ceilings)), list(frontier))
    except (TypeError, ValueError) as err:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_FRONTIER_DIGEST_MISMATCH,
            f"frontier digest cannot be verified: {err}", binding,
        )
    if recomputed != sha:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_FRONTIER_DIGEST_MISMATCH,
            f"declared frontier_sha256 {sha} does not match recomputed {recomputed}", binding,
        )

    if status != FRONTIER_STATUS_ADMISSIBLE:
        return _gate_record(
            gate, INPUT_STATUS_UNHEALTHY, REASON_FRONTIER_NOT_ADMISSIBLE,
            f"frontier status {status!r} has no admissible point under the configured ceilings", binding,
        )
    if not frontier:
        return _gate_record(
            gate, INPUT_STATUS_UNHEALTHY, REASON_FRONTIER_EMPTY,
            "frontier report is admissible-status but carries an empty frontier", binding,
        )
    return _gate_record(
        gate, INPUT_STATUS_OK, None,
        f"frontier carries {len(frontier)} admissible point(s)", binding,
    )


# ---------------------------------------------------------------------------
# Gate 2 -- host health telemetry.
# ---------------------------------------------------------------------------
def _health_breaches(snapshot: Mapping) -> list:
    """Fresh sanitized copies of every factor at/above the ELEVATED tier."""
    breaches: list = []
    factors = snapshot.get("factors")
    if not isinstance(factors, list):
        return breaches
    for factor in factors:
        if not isinstance(factor, Mapping) or factor.get("tier") not in BREACH_TIERS:
            continue
        breaches.append({
            "dimension": _copy_scalar(factor.get("dimension")),
            "value": _safe_number(factor.get("value")),
            "tier": _copy_scalar(factor.get("tier")),
        })
    breaches.sort(key=lambda item: str(item.get("dimension")))
    return breaches


def _assess_host_health(value: Any) -> dict:
    gate = GATE_HOST_HEALTH
    try:
        snapshot = _load_input(value, "host health telemetry snapshot")
    except _Missing as err:
        return _gate_record(gate, INPUT_STATUS_MISSING, REASON_MISSING_HEALTH, str(err), _empty_binding())
    except _Unreadable as err:
        return _gate_record(gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_HEALTH, str(err), _empty_binding())

    status = snapshot.get("status")
    if not isinstance(status, str):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_HEALTH,
            f"health status must be a string, got {type(status).__name__}", _empty_binding(),
        )
    tier = snapshot.get("tier")
    if tier is not None and not isinstance(tier, str):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_HEALTH,
            f"health tier must be a string or None, got {type(tier).__name__}", _empty_binding(),
        )
    sha = snapshot.get("snapshot_sha256")
    if sha is not None and not isinstance(sha, str):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_HEALTH,
            f"snapshot_sha256 must be a string or None, got {type(sha).__name__}", _empty_binding(),
        )

    raw_unknown = snapshot.get("unknown_reasons")
    unknown_count = len(raw_unknown) if isinstance(raw_unknown, list) else 0
    breaches = _health_breaches(snapshot)
    binding = {
        "status": status,
        "tier": tier,
        "snapshot_sha256": sha,
        "observed_at": _copy_scalar(snapshot.get("observed_at")),
        "unknown_count": unknown_count,
        "breaches": breaches,
    }

    # The embedded digest is mandatory: an unsigned hand-forged snapshot is
    # never a trustworthy heartbeat (fail closed).
    if sha is None:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_HEALTH_DIGEST_MISSING,
            "host health snapshot carries no embedded snapshot_sha256: an "
            "unsigned snapshot is not bound to the collector and readiness fails closed", binding,
        )
    try:
        recomputed = ht.snapshot_hash(snapshot)
    except (TypeError, ValueError) as err:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_HEALTH_DIGEST_MISMATCH,
            f"health digest cannot be verified: {err}", binding,
        )
    if recomputed != sha:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_HEALTH_DIGEST_MISMATCH,
            f"declared snapshot_sha256 {sha} does not match recomputed {recomputed}", binding,
        )

    if status != HEALTH_STATUS_OK:
        return _gate_record(
            gate, INPUT_STATUS_UNHEALTHY, REASON_HEALTH_UNKNOWN,
            f"host health telemetry status {status!r} is not an honest OK heartbeat "
            f"({unknown_count} unknown probe reason(s) recorded)", binding,
        )
    if breaches:
        dimensions = ", ".join(str(b["dimension"]) for b in breaches)
        return _gate_record(
            gate, INPUT_STATUS_UNHEALTHY, REASON_HEALTH_THRESHOLD_BREACH,
            f"host health breaches the frozen ELEVATED/CRITICAL threshold(s): {dimensions}", binding,
        )
    if tier != TIER_NOMINAL:
        return _gate_record(
            gate, INPUT_STATUS_UNHEALTHY, REASON_HEALTH_UNKNOWN,
            f"host health tier {tier!r} does not demonstrate a NOMINAL heartbeat", binding,
        )
    return _gate_record(gate, INPUT_STATUS_OK, None, "host health is OK at NOMINAL pressure", binding)


# ---------------------------------------------------------------------------
# Gate 3 -- release inventory.
# ---------------------------------------------------------------------------
def _assess_release_inventory(value: Any) -> dict:
    gate = GATE_RELEASE_INVENTORY
    try:
        inventory = _load_input(value, "release inventory")
    except _Missing as err:
        return _gate_record(gate, INPUT_STATUS_MISSING, REASON_MISSING_INVENTORY, str(err), _empty_binding())
    except _Unreadable as err:
        return _gate_record(gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_INVENTORY, str(err), _empty_binding())

    for key in ("schema", "source_version", "inventory_sha256"):
        if not isinstance(inventory.get(key), str):
            return _gate_record(
                gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_INVENTORY,
                f"inventory {key} must be a string", _empty_binding(),
            )
    files = inventory.get("files")
    if not isinstance(files, list) or any(
        not isinstance(record, Mapping) or not isinstance(record.get("path"), str)
        for record in files
    ):
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_UNREADABLE_INVENTORY,
            "inventory files must be a list of records with a string path", _empty_binding(),
        )

    declared_sha = inventory["inventory_sha256"]
    binding = {
        "source_version": inventory["source_version"],
        "inventory_sha256": declared_sha,
        "files": len(files),
        "package_contained": sum(
            1 for record in files if record.get("containment") == ri.CONTAINMENT_PACKAGE
        ),
        "external_refs": sum(
            1 for record in files if record.get("containment") == ri.CONTAINMENT_EXTERNAL
        ),
    }

    # REUSE: the inventory builder's own hash semantics re-verify the binding.
    try:
        recomputed = ri.inventory_hash(inventory)
    except (TypeError, ValueError) as err:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_INVENTORY_DIGEST_MISMATCH,
            f"inventory digest cannot be verified: {err}", binding,
        )
    if recomputed != declared_sha:
        return _gate_record(
            gate, INPUT_STATUS_UNREADABLE, REASON_INVENTORY_DIGEST_MISMATCH,
            f"declared inventory_sha256 {declared_sha} does not match recomputed {recomputed}", binding,
        )

    if not files:
        return _gate_record(
            gate, INPUT_STATUS_UNHEALTHY, REASON_INVENTORY_EMPTY,
            "release inventory carries no artifact: there is nothing to release", binding,
        )
    return _gate_record(
        gate, INPUT_STATUS_OK, None,
        f"release inventory carries {len(files)} verified artifact(s)", binding,
    )


# ---------------------------------------------------------------------------
# Composition entry point.
# ---------------------------------------------------------------------------
def assess_readiness(
    *,
    frontier_report: Any = None,
    health_snapshot: Any = None,
    release_inventory: Any = None,
) -> dict:
    """Combine the three required signals into one deterministic readiness report.

    Each argument accepts an in-memory mapping, canonical JSON text or a
    zero-argument loader callable. ``ready`` is ``True`` only when all three
    inputs are present, readable and healthy; every failed gate contributes its
    stable reason to ``blocking_reasons`` (fixed gate order). No caller object
    is mutated and no I/O is performed.
    """
    records = [
        _assess_context_budget(frontier_report),
        _assess_host_health(health_snapshot),
        _assess_release_inventory(release_inventory),
    ]
    counts = {"ok": 0, "missing": 0, "unhealthy": 0, "unreadable": 0}
    blocking: list = []
    for record in records:
        counts[record["status"].lower()] += 1
        if record["status"] != INPUT_STATUS_OK:
            blocking.append(record["reason"])

    report = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": STATUS_BLOCKED if blocking else STATUS_READY,
        "ready": not blocking,
        "blocking_reasons": blocking,
        "counts": counts,
        "inputs": {record["gate"]: record for record in records},
    }
    report["gate_sha256"] = gate_hash(report)
    canonical(report)  # fail closed on any unrepresentable value
    return report


def gate_hash(report: Mapping) -> str:
    """Exact, deterministic hash over a readiness report (``gate_sha256`` excluded)."""
    payload = {k: v for k, v in report.items() if k != "gate_sha256"}
    return digest(canonical(payload).encode("utf-8"))


def is_ready(report: Any) -> bool:
    """True only for a report whose ``ready`` field is exactly ``True``."""
    return isinstance(report, Mapping) and report.get("ready") is True


def export_json(report: Mapping) -> str:
    """Canonical, reproducible JSON export of a readiness report."""
    return canonical(report)


# ---------------------------------------------------------------------------
# Wired pipeline entry point -- raw inputs through the three real producers.
# ---------------------------------------------------------------------------
def _build_step(builder: str, thunk):
    """Run one wired producer, converting any raise into a recorded failure."""
    try:
        return thunk()
    except Exception as err:  # noqa: BLE001 - fail closed: record, never re-raise
        return _BuilderFailure(builder, err)


def run_readiness_gate(
    *,
    samples: Any = None,
    ceilings: Any = None,
    readings: Any = None,
    now: Any = None,
    health_source: str = "readiness-pipeline",
    manifest: Any = None,
) -> dict:
    """Wired pipeline: raw inputs -> the three real M01 producers -> gate report.

    This is the composition/consumption point for the read-only integration
    targets: ``samples``/``ceilings`` feed ``v27_context_budget_frontier.
    evaluate_frontier``, ``readings``/``now``/``health_source`` feed
    ``v27_host_health_telemetry.build_snapshot`` and ``manifest`` feeds
    ``release_inventory.build_inventory``; their fresh outputs are assessed by
    :func:`assess_readiness` unchanged.

    A producer that refuses its input (``FrontierInputError``,
    ``TelemetryError``, ``InventoryError`` or any other raise) is recorded as
    an ``UNREADABLE`` gate carrying the producer's message: this function
    never raises and never mutates its arguments.
    """
    frontier_report = _build_step(
        "v27_context_budget_frontier.evaluate_frontier",
        lambda: bf.evaluate_frontier(samples, ceilings),
    )
    health_snapshot = _build_step(
        "v27_host_health_telemetry.build_snapshot",
        lambda: ht.build_snapshot(readings, now=now, source=health_source),
    )
    release_inventory = _build_step(
        "release_inventory.build_inventory",
        lambda: ri.build_inventory(manifest),
    )
    return assess_readiness(
        frontier_report=frontier_report,
        health_snapshot=health_snapshot,
        release_inventory=release_inventory,
    )


# ---------------------------------------------------------------------------
# CLI entry point.
# ---------------------------------------------------------------------------
USAGE = (
    "usage: v27_m01_context_health_release_readiness_gate.py "
    "FRONTIER_REPORT.json HEALTH_SNAPSHOT.json RELEASE_INVENTORY.json"
)


def _json_file_loader(path: str):
    """Zero-argument loader for one caller-supplied JSON file (read-only)."""
    def load():
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    return load


def main(argv: list[str] | None = None) -> int:
    """CLI: assess readiness over three caller-supplied JSON files.

    Reads ONLY the three explicit paths given as arguments (no ambient I/O,
    no mutation) and prints the canonical readiness report on stdout.
    Exit codes: 0 READY, 1 BLOCKED (including any unreadable input, which
    fails closed inside the report), 4 usage error.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3:
        print(USAGE, file=sys.stderr)
        return 4
    report = assess_readiness(
        frontier_report=_json_file_loader(args[0]),
        health_snapshot=_json_file_loader(args[1]),
        release_inventory=_json_file_loader(args[2]),
    )
    print(export_json(report))
    return 0 if report["ready"] else 1


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "GATE_CONTEXT_BUDGET",
    "GATE_HOST_HEALTH",
    "GATE_RELEASE_INVENTORY",
    "GATES",
    "STATUS_READY",
    "STATUS_BLOCKED",
    "INPUT_STATUS_OK",
    "INPUT_STATUS_MISSING",
    "INPUT_STATUS_UNHEALTHY",
    "INPUT_STATUS_UNREADABLE",
    "INPUT_STATUSES",
    "REASON_MISSING_CONTEXT_BUDGET",
    "REASON_UNREADABLE_CONTEXT_BUDGET",
    "REASON_FRONTIER_NOT_ADMISSIBLE",
    "REASON_FRONTIER_EMPTY",
    "REASON_FRONTIER_DIGEST_MISSING",
    "REASON_FRONTIER_DIGEST_MISMATCH",
    "REASON_MISSING_HEALTH",
    "REASON_UNREADABLE_HEALTH",
    "REASON_HEALTH_DIGEST_MISSING",
    "REASON_HEALTH_DIGEST_MISMATCH",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_MISSING_INVENTORY",
    "REASON_UNREADABLE_INVENTORY",
    "REASON_INVENTORY_DIGEST_MISMATCH",
    "REASON_INVENTORY_EMPTY",
    "BLOCKING_REASONS",
    "assess_readiness",
    "run_readiness_gate",
    "main",
    "USAGE",
    "gate_hash",
    "is_ready",
    "export_json",
    "canonical",
    "digest",
]


if __name__ == "__main__":  # pragma: no cover - CLI wrapper
    raise SystemExit(main())
