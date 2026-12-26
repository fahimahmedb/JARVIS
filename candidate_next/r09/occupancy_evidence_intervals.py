"""B191-R09 deterministic occupancy evidence intervals (DEV_CANDIDATE_ONLY).

Pure, deterministic analysis of synthetic occupancy *evidence*:

- matched ``admit/start/end/settle`` events from compact invocations of the
  accepted candidate (``source="compact"``, per-model attribution) and from
  scheduler leases (``source="lease"``, bounded admission windows);
- sparse OS point samples (``source="os"``), the only carrier of host-level
  gross activity counters.

Epistemic rules implemented here (they are the product of this fixture):

- Only a complete, matched ``admit/start/end/settle`` sequence sharing one
  attempt id, one host and one source yields a confirmed bounded interval.
- Confirmed worker-seconds come only from bounded intervals; an open sequence
  (start without end) contributes UNKNOWN, never a duration.
- Gaps between observations are UNKNOWN: sparse samples prove neither mean
  occupancy nor downtime, so both stay UNKNOWN unconditionally.
- The reported concurrency peak is a lower bound derived from observed
  instants and intervals only; cross-source views describe the same worker
  and are combined by max, never by sum.
- OS gross delta is host-level activity and is never attributed to the
  accepted candidate; gross deltas are never merged with per-model confirmed
  seconds. OS evidence must arrive as samples, never as interval events.

No runtime effect: no dashboard, no daemon, no scheduler, no B165 wait
reasons, no network. Isolated DEV fixture on authorized synthetic evidence.
"""

from __future__ import annotations

KINDS = ("admit", "start", "end", "settle")
INTERVAL_SOURCES = ("compact", "lease")
SAMPLE_SOURCE = "os"
UNKNOWN = "UNKNOWN"

_EVIDENCE_KEYS = {"horizon_us", "events", "samples"}
_EVENT_KEYS = {"id", "kind", "attempt_id", "host", "ts_us", "source", "model"}
_SAMPLE_KEYS = {"id", "host", "ts_us", "source", "busy_us"}


class EvidenceError(ValueError):
    """Refusal of occupancy evidence with a stable machine-readable code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _need(condition: bool, code: str, detail: str) -> None:
    if not condition:
        raise EvidenceError(code, detail)


def _label(value: object, where: str) -> str:
    _need(isinstance(value, str) and value != "", "MALFORMED_EVENT", f"{where}: expected a non-empty string")
    return value


def _timestamp(value: object, where: str) -> int:
    _need(_is_int(value) and value >= 0, "MALFORMED_EVENT", f"{where}: ts_us must be a non-negative integer")
    return value


def _parse_event(raw: object, index: int, seen_ids: set) -> dict:
    where = f"events[{index}]"
    _need(isinstance(raw, dict), "MALFORMED_EVENT", f"{where}: expected an object")
    _need("wait_reason" not in raw, "WAIT_REASON_UNSUPPORTED",
          f"{where}: B165 wait reasons are out of scope for occupancy intervals")
    extra = set(raw) - _EVENT_KEYS
    _need(not extra, "MALFORMED_EVENT", f"{where}: unknown field(s) {sorted(extra)}")
    missing = _EVENT_KEYS - set(raw) - {"model"}
    _need(not missing, "MALFORMED_EVENT", f"{where}: missing field(s) {sorted(missing)}")

    event_id = _label(raw["id"], where)
    _need(event_id not in seen_ids, "DUPLICATE_EVENT_ID", f"{where}: id {event_id!r} already observed")
    _need(raw["kind"] in KINDS, "MALFORMED_EVENT", f"{where}: kind must be one of {list(KINDS)}")
    source = raw["source"]
    if source == SAMPLE_SOURCE:
        raise EvidenceError("SOURCE_NOT_ALLOWED",
                            f"{where}: OS activity is gross evidence and must be submitted as a sample, "
                            "never as a candidate interval event")
    _need(source in INTERVAL_SOURCES, "SOURCE_NOT_ALLOWED",
          f"{where}: event source must be one of {list(INTERVAL_SOURCES)}")
    model = raw.get("model")
    if source == "compact":
        _need(isinstance(model, str) and model != "", "MALFORMED_EVENT",
              f"{where}: compact events require a model for per-model attribution")
    else:
        _need(model is None, "MALFORMED_EVENT", f"{where}: lease events must not carry a model")

    parsed = {
        "id": event_id,
        "kind": raw["kind"],
        "attempt_id": _label(raw["attempt_id"], where),
        "host": _label(raw["host"], where),
        "ts_us": _timestamp(raw["ts_us"], where),
        "source": source,
        "model": model,
    }
    seen_ids.add(event_id)
    return parsed


def _parse_sample(raw: object, index: int, seen_ids: set) -> dict:
    where = f"samples[{index}]"
    _need(isinstance(raw, dict), "MALFORMED_SAMPLE", f"{where}: expected an object")
    _need("wait_reason" not in raw, "WAIT_REASON_UNSUPPORTED",
          f"{where}: B165 wait reasons are out of scope for occupancy intervals")
    extra = set(raw) - _SAMPLE_KEYS
    _need(not extra, "MALFORMED_SAMPLE", f"{where}: unknown field(s) {sorted(extra)}")
    missing = _SAMPLE_KEYS - set(raw) - {"busy_us"}
    _need(not missing, "MALFORMED_SAMPLE", f"{where}: missing field(s) {sorted(missing)}")

    sample_id = _label(raw["id"], where)
    _need(sample_id not in seen_ids, "DUPLICATE_EVENT_ID", f"{where}: id {sample_id!r} already observed")
    _need(raw["source"] == SAMPLE_SOURCE, "SOURCE_NOT_ALLOWED",
          f"{where}: samples must use source {SAMPLE_SOURCE!r}; invocation evidence belongs to events")
    busy = raw.get("busy_us")
    if busy is not None:
        _need(_is_int(busy) and busy >= 0, "MALFORMED_SAMPLE", f"{where}: busy_us must be a non-negative integer")
    sample = {
        "id": sample_id,
        "host": _label(raw["host"], where),
        "ts_us": _timestamp(raw["ts_us"], where),
        "source": raw["source"],
        "busy_us": busy,
    }
    seen_ids.add(sample_id)
    return sample


def _classify_attempts(events: list) -> tuple:
    """Group events per attempt id and split them into confirmed intervals.

    Returns (candidate_intervals, lease_intervals, incomplete_records).
    """
    groups: dict = {}
    for event in events:
        groups.setdefault(event["attempt_id"], []).append(event)

    candidate: list = []
    leased: list = []
    incomplete: list = []
    for attempt_id in sorted(groups):
        ordered = sorted(groups[attempt_id], key=lambda e: (e["ts_us"], e["id"]))
        hosts = {event["host"] for event in ordered}
        _need(len(hosts) == 1, "HOST_MISMATCH",
              f"attempt {attempt_id!r}: events span hosts {sorted(hosts)}")
        sources = {event["source"] for event in ordered}
        _need(len(sources) == 1, "SOURCE_CONFLICT",
              f"attempt {attempt_id!r}: events mix sources {sorted(sources)}")

        by_kind: dict = {}
        settle_seen = False
        for event in ordered:
            kind = event["kind"]
            if kind in by_kind:
                _need(not settle_seen, "REUSED_ATTEMPT",
                      f"attempt {attempt_id!r}: {kind!r} event after settle reuses a closed attempt")
                raise EvidenceError("DUPLICATE_KIND",
                                    f"attempt {attempt_id!r}: duplicate {kind!r} event")
            by_kind[kind] = event
            settle_seen = settle_seen or kind == "settle"

        for earlier, later in zip(KINDS, KINDS[1:]):
            if earlier in by_kind and later in by_kind:
                _need(by_kind[earlier]["ts_us"] <= by_kind[later]["ts_us"], "ORDER_VIOLATION",
                      f"attempt {attempt_id!r}: {earlier} must not follow {later}")

        host = ordered[0]["host"]
        source = ordered[0]["source"]
        if len(by_kind) == len(KINDS):
            interval = {
                "attempt_id": attempt_id,
                "host": host,
                "model": by_kind["admit"]["model"],
                "source": source,
                "start_us": by_kind["start"]["ts_us"],
                "end_us": by_kind["end"]["ts_us"],
                "duration_us": by_kind["end"]["ts_us"] - by_kind["start"]["ts_us"],
            }
            (candidate if source == "compact" else leased).append(interval)
        else:
            kinds_present = [kind for kind in KINDS if kind in by_kind]
            status = "OPEN" if "start" in by_kind and "end" not in by_kind else "INCOMPLETE"
            incomplete.append({
                "attempt_id": attempt_id,
                "host": host,
                "kinds": kinds_present,
                "source": source,
                "status": status,
            })

    key = lambda i: (i["start_us"], i["end_us"], i["attempt_id"])
    candidate.sort(key=key)
    leased.sort(key=key)
    return candidate, leased, incomplete


def _reject_overlaps(intervals: list, label: str) -> None:
    by_host: dict = {}
    for interval in intervals:
        by_host.setdefault(interval["host"], []).append(interval)
    for host in sorted(by_host):
        previous_end = None
        previous_attempt = None
        for interval in sorted(by_host[host], key=lambda i: (i["start_us"], i["end_us"])):
            if previous_end is not None and interval["start_us"] < previous_end:
                raise EvidenceError("OVERLAP",
                                    f"{label} intervals {previous_attempt!r} and {interval['attempt_id']!r} "
                                    f"overlap on host {host!r}")
            if previous_end is None or interval["end_us"] > previous_end:
                previous_end = interval["end_us"]
                previous_attempt = interval["attempt_id"]


def _gross_delta(samples: list) -> dict:
    """Gross per-host OS activity delta between the first and last observed counter."""
    by_host: dict = {}
    for sample in samples:
        if sample["busy_us"] is not None:
            by_host.setdefault(sample["host"], []).append(sample)
    gross: dict = {}
    for host in sorted(by_host):
        ordered = sorted(by_host[host], key=lambda s: (s["ts_us"], s["id"]))
        previous = None
        for sample in ordered:
            if previous is not None:
                if sample["ts_us"] == previous["ts_us"]:
                    _need(sample["busy_us"] == previous["busy_us"], "MALFORMED_SAMPLE",
                          f"host {host!r}: conflicting counters at ts {sample['ts_us']}")
                    continue
                _need(sample["busy_us"] >= previous["busy_us"], "OS_COUNTER_REGRESSION",
                      f"host {host!r}: busy_us decreased between observations")
            previous = sample
        if len(ordered) >= 2:
            gross[host] = ordered[-1]["busy_us"] - ordered[0]["busy_us"]
    return gross


def _peak_of(intervals: list) -> int:
    points: list = []
    for interval in intervals:
        if interval["end_us"] > interval["start_us"]:
            points.append((interval["start_us"], 1))
            points.append((interval["end_us"], -1))
    points.sort()
    current = best = 0
    for _, delta in points:
        current += delta
        best = max(best, current)
    return best


def analyze(evidence: dict) -> dict:
    """Summarize occupancy evidence without inventing unobserved activity."""
    _need(isinstance(evidence, dict), "MALFORMED_EVIDENCE", "evidence must be an object")
    extra = set(evidence) - _EVIDENCE_KEYS
    _need(not extra, "MALFORMED_EVIDENCE", f"unknown field(s) {sorted(extra)}")
    _need("horizon_us" in evidence, "MALFORMED_EVIDENCE", "horizon_us is required")
    horizon = evidence["horizon_us"]
    _need(_is_int(horizon) and horizon >= 0, "MALFORMED_EVIDENCE", "horizon_us must be a non-negative integer")
    raw_events = evidence.get("events", [])
    raw_samples = evidence.get("samples", [])
    _need(isinstance(raw_events, list) and isinstance(raw_samples, list),
          "MALFORMED_EVIDENCE", "events and samples must be lists")

    seen_ids: set = set()
    events = [_parse_event(raw, i, seen_ids) for i, raw in enumerate(raw_events)]
    samples = [_parse_sample(raw, i, seen_ids) for i, raw in enumerate(raw_samples)]
    for event in events:
        _need(event["ts_us"] <= horizon, "FUTURE_TIMESTAMP",
              f"event {event['id']!r} observed at ts {event['ts_us']} beyond horizon {horizon}")
    for sample in samples:
        _need(sample["ts_us"] <= horizon, "FUTURE_TIMESTAMP",
              f"sample {sample['id']!r} observed at ts {sample['ts_us']} beyond horizon {horizon}")

    candidate, leased, incomplete = _classify_attempts(events)
    _reject_overlaps(candidate, "compact")
    _reject_overlaps(leased, "lease")

    observed_ts = [event["ts_us"] for event in events] + [sample["ts_us"] for sample in samples]
    gross = _gross_delta(samples)
    candidate_total = sum(interval["duration_us"] for interval in candidate)
    per_model: dict = {}
    for interval in candidate:
        per_model[interval["model"]] = per_model.get(interval["model"], 0) + interval["duration_us"]

    if observed_ts:
        first = min(observed_ts)
        window = horizon - first
        merged: list = []
        for interval in sorted(candidate + leased, key=lambda i: (i["start_us"], i["end_us"])):
            if interval["end_us"] <= interval["start_us"]:
                continue
            if merged and interval["start_us"] <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], interval["end_us"])
            else:
                merged.append([interval["start_us"], interval["end_us"]])
        covered = sum(end - start for start, end in merged)
        gaps: list = []
        cursor = first
        for start, end in merged:
            if start > cursor:
                gaps.append([cursor, start])
            cursor = end
        if horizon > cursor:
            gaps.append([cursor, horizon])
        unknown_gap = window - covered
        base_peak = 1
    else:
        window = UNKNOWN
        covered = 0
        gaps = []
        unknown_gap = UNKNOWN
        first = UNKNOWN
        base_peak = 0

    peak = max(base_peak, _peak_of(candidate), _peak_of(leased))
    return {
        "status": "OK",
        "horizon_us": horizon,
        "first_observed_us": first,
        "window_span_us": window,
        "confirmed_intervals": candidate + leased,
        "incomplete_attempts": incomplete,
        "candidate_worker_seconds_us": candidate_total,
        "candidate_worker_seconds_per_model_us": {model: per_model[model] for model in sorted(per_model)},
        "lease_confirmed_seconds_us": sum(interval["duration_us"] for interval in leased),
        "os_sample_count": len(samples),
        "os_gross_delta_us_per_host": gross,
        "gross_delta_is_candidate_seconds": False,
        "unattributed_os_activity_us": {host: delta - candidate_total for host, delta in gross.items()},
        "covered_seconds_us": covered,
        "unknown_gap_seconds_us": unknown_gap,
        "unknown_gaps": gaps,
        "mean_occupancy": UNKNOWN,
        "downtime": UNKNOWN,
        "peak_worker_lower_bound": peak,
        "peak_is_lower_bound": True,
    }
