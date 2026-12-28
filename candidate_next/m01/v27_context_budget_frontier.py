"""M01-CU01-07 context/RAM/latency frontier evaluator -- pure synthetic DEV candidate.

Evaluates caller-provided synthetic trace samples of *context window
configurations* and computes the Pareto-optimal frontier balancing three
objectives under explicit Oracle ARM ceilings:

  * ``quality_score``  -- maximize (finite, non-negative; scale is caller-owned),
  * ``peak_ram_mib``   -- minimize (finite, non-negative),
  * ``latency_ms``     -- minimize (finite, non-negative, MUST be measured).

Ceilings (:class:`Ceilings`) carry the Oracle ARM limits and mandatory safety
margins.  The cleanest default derives the RAM ceiling from the measured Oracle
ARM ``MemTotal`` (``12211460 Kio``) and keeps a non-zero safety headroom margin.

Hard boundaries (DEV_CANDIDATE_ONLY):

* Pure and deterministic, standard library only.  No network, no model call, no
  process launch, no production mutation and no filesystem write: the export is
  a canonical JSON string (:func:`export_json`) bound to
  ``frontier_sha256``.
* Output is independent of input ordering: evaluated points are keyed by
  ``config_id`` and sorted, the frontier ranking is stably sorted, and the
  digest uses canonical JSON (sorted keys, compact, no NaN).
* Each sample is either admissible or disqualified with a stable ``reason``.
  Disqualification reasons, in precedence order:
    ``MALFORMED_SAMPLE``, ``INVALID_CONFIG_ID``, ``INVALID_CONTEXT_TOKENS``,
    ``MISSING_LATENCY``, ``INVALID_METRIC`` (non-numeric, bool, NaN/infinite,
    or negative), ``RAM_CEILING_EXCEEDED``, ``INSUFFICIENT_HEADROOM``,
    ``LATENCY_CEILING_EXCEEDED``.
* Every evaluated point records ``memory_headroom_mib`` (ceiling minus peak
  RAM) whenever peak RAM is a valid number, even if the point is disqualified.
* When zero samples are admissible the report status is explicitly
  ``NO_ADMISSIBLE_POINT`` with an empty frontier.

This is a synthetic trace evaluator, not a product qualification and not a
measured ARM campaign.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
import json
import math
import re
from typing import Any

SCHEMA = "jarvis.m01.context_budget_frontier/1"

STATUS_ADMISSIBLE = "ADMISSIBLE"
STATUS_NO_ADMISSIBLE_POINT = "NO_ADMISSIBLE_POINT"

# Measured Oracle ARM total memory (Kio) kept as a documented synthetic ceiling
# baseline.  No live host read is performed here.
ORACLE_ARM_MEM_TOTAL_KIB = 12211460
ORACLE_ARM_MEM_TOTAL_MIB = ORACLE_ARM_MEM_TOTAL_KIB / 1024.0
DEFAULT_MIN_MEMORY_HEADROOM_MIB = 512.0

CONFIG_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")

# Stable disqualification reasons (also the documented precedence order).
REASON_MALFORMED_SAMPLE = "MALFORMED_SAMPLE"
REASON_INVALID_CONFIG_ID = "INVALID_CONFIG_ID"
REASON_INVALID_CONTEXT_TOKENS = "INVALID_CONTEXT_TOKENS"
REASON_MISSING_LATENCY = "MISSING_LATENCY"
REASON_INVALID_METRIC = "INVALID_METRIC"
REASON_RAM_CEILING_EXCEEDED = "RAM_CEILING_EXCEEDED"
REASON_INSUFFICIENT_HEADROOM = "INSUFFICIENT_HEADROOM"
REASON_LATENCY_CEILING_EXCEEDED = "LATENCY_CEILING_EXCEEDED"

REASONS = (
    REASON_MALFORMED_SAMPLE,
    REASON_INVALID_CONFIG_ID,
    REASON_INVALID_CONTEXT_TOKENS,
    REASON_MISSING_LATENCY,
    REASON_INVALID_METRIC,
    REASON_RAM_CEILING_EXCEEDED,
    REASON_INSUFFICIENT_HEADROOM,
    REASON_LATENCY_CEILING_EXCEEDED,
)

# Structural input refusal reasons.
ERROR_INVALID_SAMPLES = "INVALID_SAMPLES"
ERROR_INVALID_CEILINGS = "INVALID_CEILINGS"
ERROR_DUPLICATE_CONFIG_ID = "DUPLICATE_CONFIG_ID"


class FrontierInputError(ValueError):
    """Typed refusal for structurally invalid evaluator input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class _MetricError(ValueError):
    """Internal marker for one unreadable metric value."""


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def _finite_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _MetricError(f"{field} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise _MetricError(f"{field} must be finite")
    if number < 0:
        raise _MetricError(f"{field} must be non-negative")
    return number


@dataclass(frozen=True)
class Ceilings:
    """Oracle ARM ceilings and mandatory safety margins (all in MiB or ms)."""

    ram_ceiling_mib: float = ORACLE_ARM_MEM_TOTAL_MIB
    min_memory_headroom_mib: float = DEFAULT_MIN_MEMORY_HEADROOM_MIB
    max_latency_ms: float | None = None

    def __post_init__(self) -> None:
        ram = _finite_non_negative(self.ram_ceiling_mib, "ram_ceiling_mib")
        if ram <= 0:
            raise ValueError("ram_ceiling_mib must be positive")
        headroom = _finite_non_negative(self.min_memory_headroom_mib, "min_memory_headroom_mib")
        latency = self.max_latency_ms
        if latency is not None:
            latency = _finite_non_negative(latency, "max_latency_ms")
        object.__setattr__(self, "ram_ceiling_mib", ram)
        object.__setattr__(self, "min_memory_headroom_mib", headroom)
        object.__setattr__(self, "max_latency_ms", latency)

    def as_dict(self) -> dict:
        return {
            "ram_ceiling_mib": self.ram_ceiling_mib,
            "min_memory_headroom_mib": self.min_memory_headroom_mib,
            "max_latency_ms": self.max_latency_ms,
        }


DEFAULT_CEILINGS = Ceilings()


def _resolve_ceilings(ceilings: Any) -> Ceilings:
    if ceilings is None:
        return DEFAULT_CEILINGS
    if isinstance(ceilings, Ceilings):
        return ceilings
    if isinstance(ceilings, Mapping):
        allowed = {"ram_ceiling_mib", "min_memory_headroom_mib", "max_latency_ms"}
        unknown = set(ceilings) - allowed
        if unknown:
            raise FrontierInputError(ERROR_INVALID_CEILINGS, f"unknown ceiling keys: {sorted(map(str, unknown))}")
        try:
            kwargs = {}
            if "ram_ceiling_mib" in ceilings:
                kwargs["ram_ceiling_mib"] = ceilings["ram_ceiling_mib"]
            if "min_memory_headroom_mib" in ceilings:
                kwargs["min_memory_headroom_mib"] = ceilings["min_memory_headroom_mib"]
            if "max_latency_ms" in ceilings:
                kwargs["max_latency_ms"] = ceilings["max_latency_ms"]
            return Ceilings(**kwargs)
        except (TypeError, ValueError) as err:
            raise FrontierInputError(ERROR_INVALID_CEILINGS, str(err)) from err
    raise FrontierInputError(ERROR_INVALID_CEILINGS, f"ceilings must be Ceilings, mapping or None, got {type(ceilings).__name__}")


def _valid_config_id(value: Any) -> bool:
    return isinstance(value, str) and bool(CONFIG_ID_RE.fullmatch(value))


def _base_record(config_id: str | None) -> dict:
    return {
        "config_id": config_id,
        "context_tokens": None,
        "quality_score": None,
        "peak_ram_mib": None,
        "latency_ms": None,
        "memory_headroom_mib": None,
        "admissible": False,
        "reason": None,
        "detail": None,
        "frontier": False,
        "frontier_rank": None,
        "dominated_by": [],
    }


def _evaluate_sample(sample: Any, ceilings: Ceilings) -> dict:
    if not isinstance(sample, Mapping):
        record = _base_record(None)
        record["reason"] = REASON_MALFORMED_SAMPLE
        record["detail"] = f"sample must be a mapping, got {type(sample).__name__}"
        return record

    raw_id = sample.get("config_id")
    if not _valid_config_id(raw_id):
        record = _base_record(None)
        record["reason"] = REASON_INVALID_CONFIG_ID
        record["detail"] = "config_id must match [A-Za-z0-9][A-Za-z0-9._:-]{0,127}"
        return record

    record = _base_record(raw_id)
    first_reason: str | None = None
    first_detail: str | None = None

    def refuse(reason: str, detail: str) -> None:
        nonlocal first_reason, first_detail
        if first_reason is None:
            first_reason, first_detail = reason, detail

    # context_tokens: positive integer, bool refused.
    ctx = sample.get("context_tokens")
    if isinstance(ctx, bool) or not isinstance(ctx, int) or ctx <= 0:
        refuse(REASON_INVALID_CONTEXT_TOKENS, "context_tokens must be a positive integer")
    else:
        record["context_tokens"] = ctx

    # latency_ms: mandatory measurement (key absent or None => MISSING_LATENCY).
    if "latency_ms" not in sample or sample.get("latency_ms") is None:
        refuse(REASON_MISSING_LATENCY, "latency_ms measurement is missing")
    else:
        try:
            record["latency_ms"] = _finite_non_negative(sample["latency_ms"], "latency_ms")
        except _MetricError as err:
            refuse(REASON_INVALID_METRIC, str(err))

    # quality_score and peak_ram_mib: finite non-negative numbers.
    try:
        record["quality_score"] = _finite_non_negative(sample.get("quality_score"), "quality_score")
    except _MetricError as err:
        refuse(REASON_INVALID_METRIC, str(err))

    peak: float | None = None
    try:
        peak = _finite_non_negative(sample.get("peak_ram_mib"), "peak_ram_mib")
        record["peak_ram_mib"] = peak
    except _MetricError as err:
        refuse(REASON_INVALID_METRIC, str(err))

    # Memory headroom is exported for every point with a readable peak RAM,
    # even when another metric already disqualifies the point.
    headroom: float | None = None
    if peak is not None:
        headroom = ceilings.ram_ceiling_mib - peak
        record["memory_headroom_mib"] = headroom

    if first_reason is None:
        if peak is not None and peak > ceilings.ram_ceiling_mib:
            refuse(
                REASON_RAM_CEILING_EXCEEDED,
                f"peak RAM {peak} MiB exceeds ceiling {ceilings.ram_ceiling_mib} MiB",
            )
        elif headroom is not None and headroom < ceilings.min_memory_headroom_mib:
            refuse(
                REASON_INSUFFICIENT_HEADROOM,
                f"headroom {headroom} MiB below mandatory margin {ceilings.min_memory_headroom_mib} MiB",
            )
        elif ceilings.max_latency_ms is not None and record["latency_ms"] > ceilings.max_latency_ms:
            refuse(
                REASON_LATENCY_CEILING_EXCEEDED,
                f"latency {record['latency_ms']} ms exceeds ceiling {ceilings.max_latency_ms} ms",
            )

    if first_reason is not None:
        record["reason"] = first_reason
        record["detail"] = first_detail
        return record

    record["admissible"] = True
    return record


def _dominates(better: Mapping, worse: Mapping) -> bool:
    """True when ``better`` Pareto-dominates ``worse`` (max quality, min RAM, min latency)."""
    ge = (
        better["quality_score"] >= worse["quality_score"]
        and better["peak_ram_mib"] <= worse["peak_ram_mib"]
        and better["latency_ms"] <= worse["latency_ms"]
    )
    strict = (
        better["quality_score"] > worse["quality_score"]
        or better["peak_ram_mib"] < worse["peak_ram_mib"]
        or better["latency_ms"] < worse["latency_ms"]
    )
    return ge and strict


def _ranking_key(record: Mapping) -> tuple:
    return (
        -record["quality_score"],
        record["peak_ram_mib"],
        record["latency_ms"],
        record["config_id"],
    )


def _sort_key(record: Mapping) -> tuple:
    config_id = record["config_id"]
    if config_id is not None:
        return (0, config_id)
    return (1, record["detail"] or "")


def _frontier_projection(record: Mapping) -> dict:
    return {
        "rank": record["frontier_rank"],
        "config_id": record["config_id"],
        "context_tokens": record["context_tokens"],
        "quality_score": record["quality_score"],
        "peak_ram_mib": record["peak_ram_mib"],
        "latency_ms": record["latency_ms"],
        "memory_headroom_mib": record["memory_headroom_mib"],
    }


def _frontier_digest(ceilings: Ceilings, frontier: list[dict]) -> str:
    payload = {"schema": SCHEMA, "ceilings": ceilings.as_dict(), "frontier": frontier}
    return digest(canonical(payload).encode("utf-8"))


def evaluate_frontier(samples: Iterable[Any], ceilings: Ceilings | Mapping | None = None) -> dict:
    """Evaluate synthetic context configurations and return the frontier report.

    ``samples`` is an iterable of mappings with ``config_id``,
    ``context_tokens``, ``quality_score``, ``peak_ram_mib`` and ``latency_ms``.
    Individual invalid samples are disqualified, never raised; structural input
    problems (non-iterable input, duplicate ``config_id``, invalid ceilings)
    raise :class:`FrontierInputError`.
    """
    resolved = _resolve_ceilings(ceilings)

    if (
        isinstance(samples, (str, bytes, bytearray, Mapping))
        or not isinstance(samples, Iterable)
    ):
        raise FrontierInputError(ERROR_INVALID_SAMPLES, "samples must be an iterable of mappings")

    raw_samples = list(samples)
    seen_ids: set[str] = set()
    for sample in raw_samples:
        if isinstance(sample, Mapping):
            raw_id = sample.get("config_id")
            if _valid_config_id(raw_id):
                if raw_id in seen_ids:
                    raise FrontierInputError(ERROR_DUPLICATE_CONFIG_ID, f"duplicate config_id: {raw_id!r}")
                seen_ids.add(raw_id)

    evaluated = [_evaluate_sample(sample, resolved) for sample in raw_samples]
    evaluated.sort(key=_sort_key)

    admissible = [record for record in evaluated if record["admissible"]]

    # Pareto frontier: an admissible point is on the frontier iff no other
    # admissible point dominates it.  Identical metric tuples do not dominate
    # each other and both remain on the frontier.
    frontier_records: list[dict] = []
    for record in admissible:
        dominators = sorted(
            other["config_id"] for other in admissible
            if other is not record and _dominates(other, record)
        )
        record["dominated_by"] = dominators
        if not dominators:
            frontier_records.append(record)

    frontier_records.sort(key=_ranking_key)
    for rank, record in enumerate(frontier_records, start=1):
        record["frontier"] = True
        record["frontier_rank"] = rank

    frontier = [_frontier_projection(record) for record in frontier_records]
    admissible_count = len(admissible)
    disqualified_count = len(evaluated) - admissible_count

    report = {
        "schema": SCHEMA,
        "status": STATUS_ADMISSIBLE if admissible_count else STATUS_NO_ADMISSIBLE_POINT,
        "ceilings": resolved.as_dict(),
        "counts": {
            "evaluated": len(evaluated),
            "admissible": admissible_count,
            "disqualified": disqualified_count,
            "frontier": len(frontier),
        },
        "evaluated": evaluated,
        "frontier": frontier,
        "frontier_sha256": _frontier_digest(resolved, frontier),
    }
    # Fail closed if any unrepresentable value slipped into the report.
    canonical(report)
    return report


def export_json(report: Mapping) -> str:
    """Return the canonical, reproducible JSON export of a frontier report."""
    return canonical(report)
