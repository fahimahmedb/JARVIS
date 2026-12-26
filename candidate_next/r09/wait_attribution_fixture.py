"""B165 R09 wait-attribution regression fixture — DEV_CANDIDATE_ONLY.

Pure synthetic local fixture pinned from the actual B129 and V18 observations.
It is a regression fixture for the Opt runtime wait-attribution fixes: it is
not a new dashboard or daemon, not a B154 proposal, and it performs no live or
provider effects.

Attribution discipline encoded here (from the B165 negative acceptance):
- The B129 residual (worker 27.789183s minus provider span 26.556s equals
  1.233183s, TTFT null) must never be attributed directly to any category.
- The V18 actual-worker timeline (8 at 20:01:16 -> 3 at 20:18:25 -> 0 at
  20:23:04) shows zero WAIT records and empty planned/parked; capacity must
  not be inferred across the gaps from worker-count changes alone.
- Ready queue vs route/rpm vs current hold vs budget vs CPU vs provider vs
  recipe vs publish are categorized only from exact per-category evidence.
- Missing sources stay UNKNOWN; they never fabricate a wait and never become
  an observed "no wait".
- Multiple supported categories are reported as an explicit overlap, never
  silently collapsed into one attribution.
"""

from __future__ import annotations

from collections.abc import Mapping

from decimal import Decimal, InvalidOperation

__all__ = [
    "WAIT_CATEGORIES",
    "OUTCOME_ATTRIBUTED",
    "OUTCOME_OVERLAP",
    "OUTCOME_NONE",
    "OUTCOME_UNKNOWN",
    "B129_OBSERVATION",
    "V18_WORKER_SAMPLES",
    "classify_attempt",
    "summarize_worker_timeline",
]

# The only categories a wait may be attributed to. Anything else is unknown.
WAIT_CATEGORIES = (
    "ready_queue",
    "route_rpm",
    "hold_current",
    "budget",
    "cpu",
    "provider",
    "recipe",
    "publish",
)

OUTCOME_ATTRIBUTED = "attributed"  # exactly one category has exact evidence
OUTCOME_OVERLAP = "overlap"        # several categories have compatible exact evidence
OUTCOME_NONE = "none"              # sources observed, every supported category is zero
OUTCOME_UNKNOWN = "unknown"        # no usable source; never a fabricated zero wait

# Actual B129 observation, pinned as exact decimal strings (synthetic fixture).
B129_OBSERVATION = {
    "worker_seconds": "27.789183",
    "provider_span_seconds": "26.556",
    "residual_seconds": "1.233183",
    "ttft_seconds": None,
}

# Actual V18 observation: (local wall-clock HH:MM:SS, observed active workers).
V18_WORKER_SAMPLES = (
    ("20:01:16", 8),
    ("20:18:25", 3),
    ("20:23:04", 0),
)


def _dec(value, field):
    """Convert an observed value to an exact non-negative Decimal, or None."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        out = value
    else:
        try:
            out = Decimal(str(value))
        except InvalidOperation:
            raise ValueError(f"{field}: not a decimal value: {value!r}") from None
    if not out.is_finite():
        raise ValueError(f"{field}: not finite: {value!r}")
    if out < 0:
        raise ValueError(f"{field}: negative duration is not observed evidence: {value!r}")
    return out


def _hhmmss(value, field):
    """Parse HH:MM:SS into Decimal seconds since local midnight."""
    parts = str(value).split(":")
    if len(parts) != 3:
        raise ValueError(f"{field}: expected HH:MM:SS, got {value!r}")
    try:
        hours, minutes, seconds = (int(part) for part in parts)
    except ValueError:
        raise ValueError(f"{field}: expected HH:MM:SS, got {value!r}") from None
    if not (0 <= hours < 24 and 0 <= minutes < 60 and 0 <= seconds < 60):
        raise ValueError(f"{field}: out-of-range clock time: {value!r}")
    return Decimal(hours * 3600 + minutes * 60 + seconds)


def classify_attempt(worker_seconds=None, provider_span_seconds=None,
                     ttft_seconds=None, evidence=None):
    """Classify one attempt's wait strictly from exact per-category evidence.

    ``evidence`` maps a category from ``WAIT_CATEGORIES`` to one of:
      - ``None``  -> the source for that category is missing (stays unknown);
      - a number -> observed non-negative duration, source available;
      - ``{"seconds": n, "source_available": bool}`` -> observation plus the
        availability of the source that produced it. Evidence from a source
        that is not available is never used for attribution.

    The worker-minus-provider residual is reported exactly but is always
    marked unattributed: with TTFT null (as in B129) it cannot even be
    turned into a provider wait, and no residual ever adds a category.
    """
    evidence = dict(evidence or {})
    for key in evidence:
        if key not in WAIT_CATEGORIES:
            raise ValueError(f"unknown evidence category: {key!r}")

    worker = _dec(worker_seconds, "worker_seconds")
    provider = _dec(provider_span_seconds, "provider_span_seconds")
    ttft = _dec(ttft_seconds, "ttft_seconds")

    supported = []
    durations = {}
    observed_zero = []
    uncertainty = []
    sources_present = False
    for category in WAIT_CATEGORIES:
        raw = evidence.get(category, None)
        if raw is None:
            uncertainty.append(category)
            continue
        if isinstance(raw, Mapping):
            seconds = _dec(raw.get("seconds"), category)
            source_available = bool(raw.get("source_available", False))
        else:
            seconds = _dec(raw, category)
            source_available = True
        if seconds is None or not source_available:
            # Source unavailable or value absent: unknown, never a zero wait.
            uncertainty.append(category)
            continue
        sources_present = True
        if seconds == 0:
            observed_zero.append(category)
        else:
            supported.append(category)
            durations[category] = seconds

    if len(supported) == 1:
        outcome = OUTCOME_ATTRIBUTED
    elif len(supported) > 1:
        outcome = OUTCOME_OVERLAP
    elif sources_present:
        outcome = OUTCOME_NONE
    else:
        outcome = OUTCOME_UNKNOWN

    if durations:
        wait_seconds = sum(durations.values(), Decimal(0))
    elif outcome == OUTCOME_NONE:
        wait_seconds = Decimal(0)
    else:
        wait_seconds = None

    residual = None
    if worker is not None and provider is not None:
        residual = worker - provider

    return {
        "outcome": outcome,
        "categories": sorted(supported),
        "durations": dict(durations),
        "observed_zero": sorted(observed_zero),
        "uncertainty": sorted(uncertainty),
        "wait_seconds": wait_seconds,
        "worker_seconds": worker,
        "provider_span_seconds": provider,
        "ttft_seconds": ttft,
        "residual_seconds": residual,
        # The residual is arithmetic, not evidence: it is never attributed.
        "residual_unattributed": residual is not None,
    }


def summarize_worker_timeline(samples, wait_records=(), planned=(), parked=(),
                              infer_from_worker_change=False):
    """Summarize an actual-worker timeline (V18 style) without inference.

    ``samples`` is a chronological sequence of ``(HH:MM:SS, active_workers)``
    observations. ``wait_records`` are actual observed wait records:
    ``{"at": HH:MM:SS, "category": <WAIT_CATEGORIES>, "seconds": n}``. A gap
    with no wait record keeps ``wait_seconds`` null (unknown); a falling
    worker count never becomes a wait. ``planned``/``parked`` are the recorded
    sets from the same observation window.
    """
    if infer_from_worker_change:
        raise ValueError(
            "capacity inference across gaps from worker-count changes is forbidden"
        )
    samples = list(samples)
    if len(samples) < 2:
        raise ValueError("timeline needs at least two samples")

    parsed = []
    for index, (at, workers) in enumerate(samples):
        if isinstance(workers, bool) or not isinstance(workers, int) or workers < 0:
            raise ValueError(f"sample {index}: worker count must be a non-negative int")
        parsed.append((_hhmmss(at, f"sample {index}"), str(at), workers))
    for (prev_at, _, _), (next_at, next_label, _) in zip(parsed, parsed[1:]):
        if next_at <= prev_at:
            raise ValueError(f"sample at {next_label!r}: timestamps must strictly increase")

    records = []
    for index, record in enumerate(wait_records):
        category = record.get("category")
        if category not in WAIT_CATEGORIES:
            raise ValueError(f"wait record {index}: unknown category {category!r}")
        seconds = _dec(record.get("seconds"), f"wait record {index}")
        if seconds is None or seconds <= 0:
            raise ValueError(f"wait record {index}: seconds must be a positive duration")
        records.append((_hhmmss(record.get("at"), f"wait record {index}"),
                        category, seconds))

    gaps = []
    per_gap_waits = {index: [] for index in range(len(parsed) - 1)}
    unmatched = 0
    for when, category, seconds in records:
        for gap_index in range(len(parsed) - 1):
            start, end = parsed[gap_index][0], parsed[gap_index + 1][0]
            if start <= when < end:
                per_gap_waits[gap_index].append((category, seconds))
                break
        else:
            unmatched += 1

    for gap_index in range(len(parsed) - 1):
        before_at, before_label, before_workers = parsed[gap_index]
        after_at, after_label, after_workers = parsed[gap_index + 1]
        found = per_gap_waits[gap_index]
        gaps.append({
            "start": before_label,
            "end": after_label,
            "workers_before": before_workers,
            "workers_after": after_workers,
            "wait_count": len(found),
            # Null (unknown) when nothing was recorded — never a zero wait
            # inferred from the worker-count change.
            "wait_seconds": sum((s for _, s in found), Decimal(0)) if found else None,
            "wait_categories": sorted({c for c, _ in found}),
            "capacity_inference": False,
        })

    return {
        "gaps": gaps,
        "transitions": [
            {
                "at": label,
                "workers_before": parsed[i - 1][2],
                "workers_after": workers,
            }
            for i, (_, label, workers) in enumerate(parsed[1:], start=1)
        ],
        "recorded_wait_count": len(records),
        # This summarizer only echoes recorded waits; it can never add one.
        "fabricated_wait_count": 0,
        "unmatched_wait_count": unmatched,
        "planned_or_parked": "empty" if not (list(planned) or list(parked)) else "non-empty",
        "capacity_inference_across_gaps": False,
    }
