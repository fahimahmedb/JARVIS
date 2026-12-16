"""R09 DEV-only candidate: one read-only provenance scan for a known task set.

This file is a source-derived proposal, not a JARVIS product module or patch.
"""
import hashlib
import json

class Refusal(RuntimeError):
    pass

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def parse_provenance_detail(raw):
    """Exact validation semantics extracted from Store.provenance."""
    try:
        detail = json.loads(raw)
        if detail == {}:
            return None
        if (not isinstance(detail, dict)
                or set(detail) != {"origin", "origin_sha256"}
                or not isinstance(detail["origin"], dict)
                or digest(canonical(detail["origin"]).encode()) != detail["origin_sha256"]):
            raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE")
        return detail["origin"]
    except (ValueError, TypeError, KeyError) as exc:
        raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE") from exc

_MISSING = object()
_DUPLICATE = object()

def provenance_many(db, task_ids):
    """Return origins in input order using one SELECT, preserving refusal rules.

    SQL NULL equality does not match a bound NULL in the original per-ID query,
    so NULL task IDs are deliberately ignored here as well.
    """
    origins = {task_id: _MISSING for task_id in task_ids}
    if not origins:
        return origins
    for row in db.execute(
            "SELECT task_id, detail FROM events WHERE kind='SUBMITTED'"):
        task_id = row["task_id"]
        if task_id is None or task_id not in origins:
            continue
        if origins[task_id] is _MISSING:
            origins[task_id] = row["detail"]
        else:
            origins[task_id] = _DUPLICATE
    for task_id in origins:
        raw = origins[task_id]
        if raw is _MISSING or raw is _DUPLICATE:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        origins[task_id] = parse_provenance_detail(raw)
    return origins
