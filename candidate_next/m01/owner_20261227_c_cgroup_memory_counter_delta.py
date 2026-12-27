"""Pure delta of cgroup memory.events for one exact invocation identity."""

import re

_IDENTITY = ("unit", "invocation_id", "membership", "directory", "device", "inode")
_REQUIRED = (
    "schema", "unit", "invocation_id", "membership", "directory", "device",
    "inode", "start_monotonic_ns", "end_monotonic_ns", "values", "unavailable",
)
_EVENT = "memory.events"
_SCOPE = "same_invocation_event_delta_not_task_peak"


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_events(snapshot):
    values = snapshot["values"]
    unavailable = snapshot["unavailable"]
    if not isinstance(values, dict) or not isinstance(unavailable, dict):
        raise ValueError("snapshot values and unavailable must be dictionaries")
    if _EVENT in unavailable:
        raise ValueError("memory.events is unavailable")
    if _EVENT not in values or not isinstance(values[_EVENT], str):
        raise ValueError("memory.events is missing or malformed")
    events = {}
    lines = values[_EVENT].splitlines()
    if not lines:
        raise ValueError("memory.events is empty")
    for line in lines:
        parts = line.split()
        if len(parts) != 2 or not parts[0]:
            raise ValueError("malformed memory.events line")
        key, raw = parts
        if not re.fullmatch(r"[0-9]+", raw):
            raise ValueError("malformed memory.events counter")
        if key in events:
            raise ValueError("duplicate memory.events key")
        events[key] = int(raw)
    return events


def memory_event_delta(before: dict, after: dict) -> dict:
    """Return exact nonnegative counter deltas for two serial snapshots."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("snapshots must be dictionaries")
    for snapshot in (before, after):
        if snapshot.get("schema") != "m01-cgroup-snapshot-v1":
            raise ValueError("unsupported snapshot schema")
        if any(field not in snapshot for field in _REQUIRED):
            raise ValueError("snapshot field missing")
        for field in ("start_monotonic_ns", "end_monotonic_ns"):
            if not _is_int(snapshot[field]):
                raise ValueError("monotonic timestamp must be an integer")
    for field in _IDENTITY:
        if before[field] != after[field]:
            raise ValueError("snapshot identity mismatch: " + field)
    if before["end_monotonic_ns"] > after["start_monotonic_ns"]:
        raise ValueError("snapshot windows overlap or run backwards")
    old = _parse_events(before)
    new = _parse_events(after)
    if set(old) != set(new):
        raise ValueError("memory.events key sets differ")
    result = {}
    for key in old:
        delta = new[key] - old[key]
        if delta < 0:
            raise ValueError("decreased memory.events counter: " + key)
        result[key] = delta
    result["scope"] = _SCOPE
    return result
