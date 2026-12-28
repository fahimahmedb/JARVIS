"""V27 honest host-health telemetry collector (M01) -- pure local, DEV candidate.

Normalizes raw host health probes (Oracle ARM or any Linux host) into a single
deterministic snapshot and derives an explicit pressure tier. The core promise
is honesty: when a probe is missing, negative, non-finite or stale the collector
emits an explicit ``UNKNOWN`` status and **never** a fabricated healthy
heartbeat (PRODUCT:F25 "aucun faux heartbeat", PRODUCT:F30 endurance/state).

Scope and hard boundaries (DEV_CANDIDATE_ONLY):

* Pure stdlib, pure function of caller-supplied probe text/values and an
  explicitly injected evaluation clock ``now``. It performs no I/O, no network
  call, no subprocess and no production mutation. Optional raw-probe text
  parsers (:func:`parse_meminfo`, :func:`parse_loadavg`,
  :func:`parse_cgroup_memory`) only normalize strings handed to them.
* Deterministic: the same inputs and ``now`` always produce the identical
  snapshot, including an output binding ``snapshot_sha256`` over a canonical
  JSON projection (:func:`snapshot_payload` / :func:`snapshot_hash`) with the
  same canonical/SHA-256 semantics as ``jarvis.core``.
* Pressure tiers (``NOMINAL`` < ``ELEVATED`` < ``CRITICAL``) are computed with
  explicit, frozen thresholds (:data:`THRESHOLDS`) and every emitted snapshot
  carries explicit timestamps and source tags (top-level and per probe).

Two distinct failure behaviours, kept separate on purpose:

* **Soft -- status UNKNOWN** (no tier, no heartbeat): missing probe, non-numeric
  or non-finite value, negative value, stale timestamp, or structurally invalid
  reading (for example ``mem_total_kib`` <= 0). The snapshot states exactly which
  probe failed and why (:data:`UNKNOWN_REASONS`).
* **Hard -- rejected** (:class:`TelemetryError` with a stable ``reason``):
  a future-dated timestamp (:data:`REASON_FUTURE_TIMESTAMP`) or an inconsistent
  reading such as ``MemAvailable > MemTotal`` (:data:`REASON_INCONSISTENT_MEMORY`)
  or ``disk_free_bytes > disk_total_bytes`` (:data:`REASON_INCONSISTENT_DISK`).
  Those readings are not merely unknown, they are impossible: refuse them.

Integration targets (read-only, matched interfaces): the deploy conversation
qualification harness and release checks consume status + tier style verdicts
(``require(cond, tag)`` raise/refuse semantics), so this module returns typed
dicts and raises ``ValueError`` subclasses only for hard rejections.

References: PRODUCT:F25 (observability/recovery, crash, RAM, observable state,
no fake heartbeat), PRODUCT:F30 (endurance and final validation: state, reboot
restarts), INT:INT03 (minimal sufficient deterministic method). This is a DEV
candidate only: not product-qualified and NOT iPhone / native qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import Any

SCHEMA = "jarvis.host_health/1"

STATUS_OK = "OK"
STATUS_UNKNOWN = "UNKNOWN"

TIER_NOMINAL = "NOMINAL"
TIER_ELEVATED = "ELEVATED"
TIER_CRITICAL = "CRITICAL"
TIERS = (TIER_NOMINAL, TIER_ELEVATED, TIER_CRITICAL)
_TIER_RANK = {TIER_NOMINAL: 0, TIER_ELEVATED: 1, TIER_CRITICAL: 2}

SOURCE_REFS = ("PRODUCT:F25", "PRODUCT:F30", "INT:INT03")

# ---------------------------------------------------------------------------
# Probe schema. Every probe below is REQUIRED for an OK snapshot: a missing
# required probe yields UNKNOWN instead of a partial healthy heartbeat.
# ---------------------------------------------------------------------------
MEM_TOTAL_KIB = "mem_total_kib"            # /proc/meminfo MemTotal
MEM_AVAILABLE_KIB = "mem_available_kib"    # /proc/meminfo MemAvailable
LOAD1 = "load1"                            # /proc/loadavg 1-minute average
LOAD5 = "load5"                            # /proc/loadavg 5-minute average
LOAD15 = "load15"                          # /proc/loadavg 15-minute average
CPU_COUNT = "cpu_count"                    # logical CPUs the load is relative to
DISK_FREE_BYTES = "disk_free_bytes"        # statvfs f_bavail * f_bsize
DISK_TOTAL_BYTES = "disk_total_bytes"      # statvfs f_blocks * f_bsize
CGROUP_MEM_USAGE_BYTES = "cgroup_mem_usage_bytes"  # memory.current
CGROUP_MEM_LIMIT_BYTES = "cgroup_mem_limit_bytes"  # memory.max (numeric)
RESTARTS = "restarts"                      # NRestarts / restart counter

REQUIRED_PROBES = (
    MEM_TOTAL_KIB,
    MEM_AVAILABLE_KIB,
    LOAD1,
    LOAD5,
    LOAD15,
    CPU_COUNT,
    DISK_FREE_BYTES,
    DISK_TOTAL_BYTES,
    CGROUP_MEM_USAGE_BYTES,
    CGROUP_MEM_LIMIT_BYTES,
    RESTARTS,
)

# ---------------------------------------------------------------------------
# Soft (UNKNOWN) reasons and hard (reject) reasons.
# ---------------------------------------------------------------------------
REASON_MISSING_PROBE = "MISSING_PROBE"
REASON_INVALID_PROBE = "INVALID_PROBE"
REASON_NON_FINITE_PROBE = "NON_FINITE_PROBE"
REASON_NEGATIVE_PROBE = "NEGATIVE_PROBE"
REASON_STALE_PROBE = "STALE_PROBE"

UNKNOWN_REASONS = (
    REASON_MISSING_PROBE,
    REASON_INVALID_PROBE,
    REASON_NON_FINITE_PROBE,
    REASON_NEGATIVE_PROBE,
    REASON_STALE_PROBE,
)

REASON_FUTURE_TIMESTAMP = "FUTURE_TIMESTAMP"
REASON_INCONSISTENT_MEMORY = "INCONSISTENT_MEMORY"
REASON_INCONSISTENT_DISK = "INCONSISTENT_DISK"
REASON_INVALID_READING = "INVALID_READING"

REJECT_REASONS = (
    REASON_FUTURE_TIMESTAMP,
    REASON_INCONSISTENT_MEMORY,
    REASON_INCONSISTENT_DISK,
    REASON_INVALID_READING,
)

# Frozen pressure thresholds (deterministic tiering).
# Each pair is (ELEVATED_AT, CRITICAL_AT): value >= ELEVATED_AT -> at least
# ELEVATED, value >= CRITICAL_AT -> CRITICAL.
MEMORY_ELEVATED_AT = 0.75   # used / total
MEMORY_CRITICAL_AT = 0.90
LOAD_ELEVATED_AT = 1.0      # load1 per logical CPU
LOAD_CRITICAL_AT = 2.0
DISK_ELEVATED_AT = 0.85     # used / total
DISK_CRITICAL_AT = 0.95
CGROUP_ELEVATED_AT = 0.85   # usage / limit
CGROUP_CRITICAL_AT = 0.95
RESTARTS_ELEVATED_AT = 1    # count
RESTARTS_CRITICAL_AT = 4

THRESHOLDS = {
    "memory": (MEMORY_ELEVATED_AT, MEMORY_CRITICAL_AT),
    "load": (LOAD_ELEVATED_AT, LOAD_CRITICAL_AT),
    "disk": (DISK_ELEVATED_AT, DISK_CRITICAL_AT),
    "cgroup": (CGROUP_ELEVATED_AT, CGROUP_CRITICAL_AT),
    "restarts": (RESTARTS_ELEVATED_AT, RESTARTS_CRITICAL_AT),
}

DEFAULT_STALE_AFTER_S = 60.0
DEFAULT_FUTURE_TOLERANCE_S = 0.0


class TelemetryError(ValueError):
    """Hard rejection with a stable ``reason`` for an impossible reading."""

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
# Raw probe normalization (pure string parsing, no I/O).
# ---------------------------------------------------------------------------
_KV_LINE = re.compile(r"^([A-Za-z_()0-9]+):\s*(.*?)\s*$")
_FLOAT = re.compile(r"^(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z")


def parse_meminfo(text: str) -> dict:
    """Normalize ``/proc/meminfo`` text into MemTotal/MemAvailable KiB ints.

    Only the two keys the collector needs are returned; an absent key is simply
    omitted (its later absence surfaces as UNKNOWN, never as a healthy default).
    """
    if not isinstance(text, str):
        raise TelemetryError(REASON_INVALID_READING, "meminfo text must be str")
    out: dict[str, int] = {}
    for line in text.splitlines():
        match = _KV_LINE.match(line.strip())
        if not match:
            continue
        key, raw = match.groups()
        wanted = {"MemTotal": MEM_TOTAL_KIB, "MemAvailable": MEM_AVAILABLE_KIB}.get(key)
        if wanted is None:
            continue
        parts = raw.split()
        if not parts or not parts[0].isdigit():
            continue
        value = int(parts[0])  # meminfo sizes are KiB even when "kB" is shown
        out[wanted] = value
    return out


def parse_loadavg(text: str) -> dict:
    """Normalize ``/proc/loadavg`` text into load1/load5/load15 floats."""
    if not isinstance(text, str):
        raise TelemetryError(REASON_INVALID_READING, "loadavg text must be str")
    fields = text.strip().split()
    if len(fields) < 3:
        return {}
    out: dict[str, float] = {}
    for name, raw in zip((LOAD1, LOAD5, LOAD15), fields[:3]):
        if not _FLOAT.match(raw):
            return {}
        out[name] = float(raw)
    return out


def parse_cgroup_memory(text: str) -> dict:
    """Normalize cgroup v2 memory probe text into usage/limit bytes.

    Accepts either the raw ``memory.max`` body (``123456`` or ``max``) or a
    combined ``memory.current=<n>\\nmemory.max=<m>`` block. A non-numeric
    ``max`` (unlimited) is reported as ``None`` and surfaces later as UNKNOWN
    rather than as a fabricated headroom figure.
    """
    if not isinstance(text, str):
        raise TelemetryError(REASON_INVALID_READING, "cgroup memory text must be str")
    body = text.strip()
    out: dict[str, Any] = {}
    if "memory.current" in body or "memory.max" in body:
        for line in body.splitlines():
            if "=" not in line:
                continue
            key, raw = line.split("=", 1)
            key, raw = key.strip(), raw.strip()
            if key == "memory.current" and raw.isdigit():
                out[CGROUP_MEM_USAGE_BYTES] = int(raw)
            elif key == "memory.max":
                out[CGROUP_MEM_LIMIT_BYTES] = int(raw) if raw.isdigit() else None
        return out
    # Plain two-line form: usage then limit.
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if len(lines) >= 1 and lines[0].isdigit():
        out[CGROUP_MEM_USAGE_BYTES] = int(lines[0])
    if len(lines) >= 2:
        out[CGROUP_MEM_LIMIT_BYTES] = int(lines[1]) if lines[1].isdigit() else None
    return out


# ---------------------------------------------------------------------------
# Reading normalization.
# ---------------------------------------------------------------------------
def _reject(reason: str, detail: str) -> TelemetryError:
    return TelemetryError(reason, detail)


def _check_timestamp(observed_at: Any, now: float, future_tolerance_s: float, tag: str) -> float:
    """Validate one timestamp: numeric, finite, and never future-dated."""
    if isinstance(observed_at, bool) or not isinstance(observed_at, (int, float)):
        raise _reject(REASON_INVALID_READING, f"{tag} timestamp must be a number")
    stamp = float(observed_at)
    if not math.isfinite(stamp):
        raise _reject(REASON_INVALID_READING, f"{tag} timestamp must be finite")
    if stamp > now + future_tolerance_s:
        raise _reject(REASON_FUTURE_TIMESTAMP, f"{tag} timestamp {stamp} is after now {now}")
    return stamp


def _split_reading(raw: Any, now: float, future_tolerance_s: float, tag: str) -> tuple:
    """Split a raw reading into (value, observed_at, source) with hard checks.

    A bare value is passed through untouched (its type is judged later, softly,
    as UNKNOWN); only a structurally broken reading object or a future-dated
    timestamp is a hard rejection.
    """
    if isinstance(raw, Mapping):
        if "value" not in raw:
            raise _reject(REASON_INVALID_READING, f"{tag} reading has no value")
        value = raw["value"]
        observed_at = raw.get("observed_at")
        source = raw.get("source")
        if source is not None and not isinstance(source, str):
            raise _reject(REASON_INVALID_READING, f"{tag} source must be a string tag")
        if observed_at is not None:
            observed_at = _check_timestamp(observed_at, now, future_tolerance_s, tag)
        return value, observed_at, source
    return raw, None, None


def _normalize_value(name: str, value: Any, reasons: list) -> Any:
    """Return the normalized non-negative finite number, or record UNKNOWN."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        reasons.append({"probe": name, "reason": REASON_INVALID_PROBE})
        return None
    if not math.isfinite(value):
        reasons.append({"probe": name, "reason": REASON_NON_FINITE_PROBE})
        return None
    if value < 0:
        reasons.append({"probe": name, "reason": REASON_NEGATIVE_PROBE})
        return None
    if name in (MEM_TOTAL_KIB, DISK_TOTAL_BYTES, CGROUP_MEM_LIMIT_BYTES, CPU_COUNT):
        if value <= 0 or (name == CPU_COUNT and float(value) != int(value)):
            reasons.append({"probe": name, "reason": REASON_INVALID_PROBE})
            return None
    if name == CPU_COUNT:
        return int(value)
    if name == RESTARTS:
        if float(value) != int(value):
            reasons.append({"probe": name, "reason": REASON_INVALID_PROBE})
            return None
        return int(value)
    if name in (MEM_TOTAL_KIB, MEM_AVAILABLE_KIB, DISK_FREE_BYTES, DISK_TOTAL_BYTES,
                CGROUP_MEM_USAGE_BYTES, CGROUP_MEM_LIMIT_BYTES):
        return int(value) if float(value) == int(value) else float(value)
    return float(value)


# ---------------------------------------------------------------------------
# Pressure tiering (deterministic, worst dimension wins).
# ---------------------------------------------------------------------------
def _tier_for(value: float, elevated_at: float, critical_at: float) -> str:
    if value >= critical_at:
        return TIER_CRITICAL
    if value >= elevated_at:
        return TIER_ELEVATED
    return TIER_NOMINAL


def _worst(tiers) -> str:
    worst = TIER_NOMINAL
    for tier in tiers:
        if _TIER_RANK[tier] > _TIER_RANK[worst]:
            worst = tier
    return worst


def compute_pressure(derived: Mapping[str, Any]) -> tuple:
    """Return (tier, factors) from normalized derived figures.

    The overall tier is the worst per-dimension tier; ``factors`` records every
    dimension with its value and the frozen thresholds that were applied, so a
    reviewer can reproduce the decision from the snapshot alone.
    """
    specs = (
        ("memory", derived["memory_used_fraction"]),
        ("load", derived["load1_per_cpu"]),
        ("disk", derived["disk_used_fraction"]),
        ("cgroup", derived["cgroup_used_fraction"]),
        ("restarts", derived["restarts"]),
    )
    factors = []
    for dimension, value in specs:
        elevated_at, critical_at = THRESHOLDS[dimension]
        factors.append({
            "dimension": dimension,
            "value": value,
            "elevated_at": elevated_at,
            "critical_at": critical_at,
            "tier": _tier_for(value, elevated_at, critical_at),
        })
    return _worst(f["tier"] for f in factors), factors


def _derive(metrics: Mapping[str, Any]) -> dict:
    total = metrics[MEM_TOTAL_KIB]["value"]
    avail = metrics[MEM_AVAILABLE_KIB]["value"]
    disk_total = metrics[DISK_TOTAL_BYTES]["value"]
    disk_free = metrics[DISK_FREE_BYTES]["value"]
    limit = metrics[CGROUP_MEM_LIMIT_BYTES]["value"]
    usage = metrics[CGROUP_MEM_USAGE_BYTES]["value"]
    return {
        "memory_used_fraction": (total - avail) / total,
        "load1_per_cpu": metrics[LOAD1]["value"] / metrics[CPU_COUNT]["value"],
        "disk_used_fraction": (disk_total - disk_free) / disk_total,
        "cgroup_used_fraction": min(usage / limit, 1.0),
        "restarts": metrics[RESTARTS]["value"],
    }


def snapshot_payload(snapshot: Mapping[str, Any]) -> dict:
    """Canonical projection bound by ``snapshot_sha256`` (hash fields excluded)."""
    return {k: v for k, v in snapshot.items() if k != "snapshot_sha256"}


def snapshot_hash(snapshot: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical projection -- stable across rebuilds."""
    return digest(canonical(snapshot_payload(snapshot)).encode())


# ---------------------------------------------------------------------------
# Snapshot normalization entry point.
# ---------------------------------------------------------------------------
def build_snapshot(readings: Mapping[str, Any], *, now: float, source: str,
                   observed_at: Any = None, stale_after_s: float = DEFAULT_STALE_AFTER_S,
                   future_tolerance_s: float = DEFAULT_FUTURE_TOLERANCE_S) -> dict:
    """Normalize raw readings into a host-health snapshot.

    ``readings`` maps each :data:`REQUIRED_PROBES` name to a number or to a
    reading object ``{"value": v, "observed_at": t, "source": tag}``. ``now`` is
    the injected evaluation clock and ``source`` tags the collector origin;
    ``observed_at`` defaults to ``now`` (the collection instant).

    Returns an ``OK`` snapshot with an explicit ``tier`` when every probe is
    present, non-negative, finite and fresh, else an explicit ``UNKNOWN``
    snapshot carrying each failing probe and reason. Hard inconsistencies raise
    :class:`TelemetryError` (future-dated timestamps, ``MemAvailable >
    MemTotal``, ``disk_free_bytes > disk_total_bytes``).
    """
    if not isinstance(readings, Mapping):
        raise _reject(REASON_INVALID_READING, "readings must be a mapping")
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        raise _reject(REASON_INVALID_READING, "now must be a finite number")
    if not isinstance(source, str) or not source:
        raise _reject(REASON_INVALID_READING, "source must be a non-empty string tag")
    if not isinstance(stale_after_s, (int, float)) or not math.isfinite(stale_after_s) or stale_after_s < 0:
        raise _reject(REASON_INVALID_READING, "stale_after_s must be a finite non-negative number")
    if not isinstance(future_tolerance_s, (int, float)) or not math.isfinite(future_tolerance_s) or future_tolerance_s < 0:
        raise _reject(REASON_INVALID_READING, "future_tolerance_s must be a finite non-negative number")
    now = float(now)
    collected_at = now if observed_at is None else _check_timestamp(observed_at, now, future_tolerance_s, "snapshot")

    unknown: list = []
    metrics: dict = {}
    values: dict = {}
    for name in REQUIRED_PROBES:
        raw = readings.get(name)
        if raw is None:
            unknown.append({"probe": name, "reason": REASON_MISSING_PROBE})
            metrics[name] = {"value": None, "observed_at": None, "source": None, "age_s": None}
            continue
        value, stamp, tag = _split_reading(raw, now, future_tolerance_s, name)
        stamp = collected_at if stamp is None else stamp
        age_s = now - stamp
        if age_s > stale_after_s:
            unknown.append({"probe": name, "reason": REASON_STALE_PROBE})
            metrics[name] = {"value": None, "observed_at": stamp, "source": tag, "age_s": age_s}
            continue
        normalized = _normalize_value(name, value, unknown)
        metrics[name] = {"value": normalized, "observed_at": stamp, "source": tag, "age_s": age_s}
        if normalized is not None:
            values[name] = normalized

    # Hard consistency checks -- impossible readings are refused outright.
    if MEM_TOTAL_KIB in values and MEM_AVAILABLE_KIB in values \
            and values[MEM_AVAILABLE_KIB] > values[MEM_TOTAL_KIB]:
        raise _reject(REASON_INCONSISTENT_MEMORY,
                      f"MemAvailable {values[MEM_AVAILABLE_KIB]} KiB exceeds MemTotal {values[MEM_TOTAL_KIB]} KiB")
    if DISK_FREE_BYTES in values and DISK_TOTAL_BYTES in values \
            and values[DISK_FREE_BYTES] > values[DISK_TOTAL_BYTES]:
        raise _reject(REASON_INCONSISTENT_DISK,
                      f"disk_free_bytes {values[DISK_FREE_BYTES]} exceeds disk_total_bytes {values[DISK_TOTAL_BYTES]}")

    unknown.sort(key=lambda item: (item["probe"], item["reason"]))
    snapshot = {
        "schema": SCHEMA,
        "status": STATUS_UNKNOWN if unknown else STATUS_OK,
        "tier": None,
        "factors": [],
        "derived": None,
        "now": now,
        "observed_at": collected_at,
        "source": source,
        "metrics": metrics,
        "unknown_reasons": unknown,
    }
    if not unknown:
        derived = _derive(metrics)
        tier, factors = compute_pressure(derived)
        snapshot["derived"] = derived
        snapshot["factors"] = factors
        snapshot["tier"] = tier
    snapshot["snapshot_sha256"] = snapshot_hash(snapshot)
    return snapshot


def is_heartbeat_ok(snapshot: Mapping[str, Any]) -> bool:
    """True only for an ``OK`` snapshot with an explicit tier (no fake beat)."""
    return snapshot.get("status") == STATUS_OK and snapshot.get("tier") in TIERS
