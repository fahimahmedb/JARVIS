"""Read-only reconciliation of user-accepted commitments with supplied project events.

Candidate only (M03, B119-M03-COMMITMENT-RECONCILIATION, DEV). ``reconcile``
joins two supplied, read-only collections -- commitments explicitly accepted by
the user and project events -- into one reconciliation view keyed by the stable
commitment id, and classifies each id into exactly one of ``STATES``.

What this module is
- A projection of already-supplied records. Upstream producers (B25 event
  projection, B27 source adapter) are data sources only: nothing is imported
  from them, nothing is stored for them, and no product qualification or
  authority is inferred from them.
- Exact provenance or UNKNOWN: project, owner, source revision and timezone must
  all be exact for a record to establish anything. An inexact record is reported
  as ``UNKNOWN`` (or ignored for events), never as an obligation.
- Executive memory support: ``open_obligations`` exposes the read-only rows the
  M02/M05 executive memory consumers need, without creating a registry, a cache
  or any second canon.

What this module never does
- Emits nothing: no task, schedule, reminder, message/send, storage write or
  calendar entry (``FORBIDDEN_EMISSIONS``). It performs no I/O at all: no file,
  clock, network, database, process, thread or import of an effectful module.
- Manufactures no obligation from a foreign project, a revoked acceptance, an
  ambiguous due date, a conflicting completion or a duplicate event.
- Never claims completion without supplied evidence: a stale, unattributed or
  evidence-free completion is reported as ignored, never as ``DONE``.

Distinct work packages (implemented elsewhere, not re-implemented here):
B25 event projection, B54 notifications, B84 work readiness, B103 multiproject
plan (``DISTINCT_FROM``).

State vocabulary (``STATES``), one per stable commitment id:
- ``DISCUSSION``               talk only, or an implied intent: not an acceptance.
- ``PROPOSAL``                 proposed, not accepted by the user.
- ``APPROVED``                 explicit user acceptance, no overdue explicit date.
- ``COMPLETED_WITH_EVIDENCE``  completion supplied with evidence, exact provenance.
- ``OVERDUE``                  explicit user acceptance whose explicit due date is
  passed at the supplied ``as_of`` instant, evaluated in the record timezone.
- ``CANCELLED``                cancelled or revoked after explicit acceptance.
- ``UNKNOWN``                  reconciliation cannot decide exactly (inexact
  provenance, ambiguous due date, conflicting completion, conflicting identity).

Only ``APPROVED`` and ``OVERDUE`` carry ``obligation=True``.

Determinism contract: the view is a pure function of ``commitments``, ``events``,
``as_of`` and ``projects``. ``as_of`` is supplied by the caller (never read from a
clock) and must carry an exact timezone; equal inputs always return equal views,
inputs are never mutated, and no state survives between calls.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

SCHEMA = "JARVIS-M03-COMMITMENT-RECONCILIATION/1"

STATES = (
    "DISCUSSION",
    "PROPOSAL",
    "APPROVED",
    "COMPLETED_WITH_EVIDENCE",
    "OVERDUE",
    "CANCELLED",
    "UNKNOWN",
)
OBLIGATION_STATES = ("APPROVED", "OVERDUE")
STANCES = ("discussion", "proposal", "accepted")
EVENT_TYPES = (
    "discussed",
    "proposed",
    "accepted",
    "completed",
    "cancelled",
    "revoked",
    "due_set",
)
ACCEPTANCE_KINDS = ("explicit", "implied")
DUE_KINDS = ("EXPLICIT_INSTANT", "EXPLICIT_DATE", "ABSENT", "AMBIGUOUS")

#: Nothing in this vocabulary may be emitted, scheduled or written by this view.
FORBIDDEN_EMISSIONS = ("task", "schedule", "reminder", "send", "storage", "calendar")

#: Reconciliation is deliberately distinct from these work packages.
DISTINCT_FROM = (
    "B25 event projection",
    "B54 notifications",
    "B84 work readiness",
    "B103 multiproject plan",
)
SOURCE_REFS = (
    "PRODUCT:F02",
    "PRODUCT:F03",
    "PRODUCT:F16",
    "PRODUCT:F18",
    "PRODUCT:F23",
    "INT:INT01",
    "INT:INT02",
    "INT:INT04",
)
EXECUTIVE_CONSUMERS = ("M02", "M05")

VIEW_KEYS = (
    "schema",
    "as_of",
    "projects",
    "entries",
    "counts",
    "excluded",
    "ignored",
    "duplicates",
    "unattributed",
)
ENTRY_KEYS = (
    "commitment_id",
    "provenance",
    "state",
    "obligation",
    "due",
    "due_kind",
    "due_at",
    "accepted_at",
    "stated_at",
    "evidence",
    "reasons",
    "updates",
)

_INSTANT_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<clock>\d{2}:\d{2}:\d{2})"
    r"(?P<frac>\.\d{1,6})?(?P<offset>Z|[+-]\d{2}:\d{2})$"
)
_NAIVE_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<clock>\d{2}:\d{2}:\d{2})(?P<frac>\.\d{1,6})?$"
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_OFFSET_RE = re.compile(r"^(?P<sign>[+-])(?P<hours>\d{2}):(?P<minutes>\d{2})$")


# ---------------------------------------------------------------------------
# exact value parsing (no clock, no I/O, no locale)
# ---------------------------------------------------------------------------


def _text(value):
    """Return the exact string value, or None when it is absent or blank."""
    if isinstance(value, str) and value.strip() != "":
        return value
    return None


def _exact_timezone(value):
    """Return the timezone of an exact offset/UTC token, or None when inexact."""
    token = _text(value)
    if token is None:
        return None
    if token in ("UTC", "Z"):
        return timezone.utc
    match = _OFFSET_RE.match(token)
    if match is None:
        return None
    hours = int(match.group("hours"))
    minutes = int(match.group("minutes"))
    if hours > 23 or minutes > 59:
        return None
    delta = timedelta(hours=hours, minutes=minutes)
    return timezone(delta) if match.group("sign") == "+" else timezone(-delta)


def _instant(value, allow_naive_as=None):
    """Parse an exact instant (aware datetime or ISO 8601 with explicit offset).

    ``allow_naive_as`` resolves a naive ISO instant against an exact record
    timezone; without it a naive value is refused as inexact.
    Returns ``None`` when the value is missing or inexact.
    """
    if isinstance(value, datetime):
        if value.tzinfo is not None and value.utcoffset() is not None:
            return value
        if allow_naive_as is not None:
            return value.replace(tzinfo=allow_naive_as)
        return None
    token = _text(value)
    if token is None:
        return None
    match = _INSTANT_RE.match(token)
    naive = _NAIVE_RE.match(token) if match is None else None
    if match is None and (naive is None or allow_naive_as is None):
        return None
    source = match or naive
    date_part = source.group("date")
    clock_part = source.group("clock")
    frac = source.group("frac") or ""
    year, month, day = (int(part) for part in date_part.split("-"))
    hour, minute, second = (int(part) for part in clock_part.split(":"))
    microsecond = int((frac[1:] + "000000")[:6]) if frac else 0
    if match is not None:
        offset = match.group("offset")
        tz = timezone.utc if offset in ("Z", "z") else _exact_timezone(offset)
    else:
        tz = allow_naive_as
    if tz is None:
        return None
    try:
        return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=tz)
    except ValueError:
        return None


def _iso(value):
    return None if value is None else value.isoformat()


def _due(value, tz):
    """Classify a due value into (kind, deadline instant or None).

    - ISO instant with explicit offset: exact deadline at that instant.
    - ``YYYY-MM-DD`` calendar date: exact deadline at the end of that calendar
      day in the record's exact timezone (23:59:59.999999 local).
    - absent/None/empty: ``ABSENT`` (no deadline, still an obligation).
    - anything else, or a value needing a timezone the record does not have
      exactly: ``AMBIGUOUS`` (never an obligation, never overdue).
    """
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return ("ABSENT", None)
    if isinstance(value, datetime):
        instant = _instant(value, allow_naive_as=tz)
        return ("EXPLICIT_INSTANT", instant) if instant is not None else ("AMBIGUOUS", None)
    if not isinstance(value, str):
        return ("AMBIGUOUS", None)
    if _DATE_RE.match(value):
        if tz is None:
            return ("AMBIGUOUS", None)
        try:
            day = date.fromisoformat(value)
        except ValueError:
            return ("AMBIGUOUS", None)
        start = datetime(day.year, day.month, day.day, tzinfo=tz)
        return ("EXPLICIT_DATE", start + timedelta(days=1) - timedelta(microseconds=1))
    instant = _instant(value, allow_naive_as=tz)
    if instant is not None:
        return ("EXPLICIT_INSTANT", instant)
    return ("AMBIGUOUS", None)


def _freeze(value):
    """Canonical, hashable shape of a supplied data value (identity excluded)."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return _iso(_instant(value))
    if isinstance(value, dict):
        return tuple(sorted((str(key), _freeze(item)) for key, item in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return ("unsupported", type(value).__name__)


def _evidence_key(value):
    """Canonical identity of supplied completion evidence, or None if unusable."""
    if isinstance(value, str):
        return ("text", value) if value.strip() != "" else None
    if isinstance(value, dict) and value:
        return ("map", _freeze(value))
    return None


def _mapping(raw, collection):
    if not isinstance(raw, dict):
        raise TypeError("%s entries must be mappings, got %s" % (collection, type(raw).__name__))
    return raw


def _require_instant(value, field):
    instant = _instant(value)
    if instant is None:
        raise ValueError("%s must be an exact instant with an explicit timezone" % field)
    return instant


def _require_projects(projects):
    if isinstance(projects, str):
        raise ValueError("projects must be a collection of exact project ids")
    try:
        items = list(projects)
    except TypeError as exc:
        raise ValueError("projects must be a collection of exact project ids") from exc
    scope = []
    for item in items:
        project = _text(item)
        if project is None or project in scope:
            raise ValueError("projects must be exact, non-empty and distinct")
        scope.append(project)
    if not scope:
        raise ValueError("projects must not be empty")
    return tuple(scope)


# ---------------------------------------------------------------------------
# record ingestion
# ---------------------------------------------------------------------------

_PROVENANCE_FIELDS = ("project", "owner", "source_revision", "timezone")
_IDENTITY_FIELDS = ("label", "text", "note", "comment")


def _provenance_of(item):
    return dict((field, _text(item.get(field))) for field in _PROVENANCE_FIELDS)


def _same_timezone(left, right):
    """Compare timezones as exact values (``Z`` equals ``UTC``), else as text."""
    left_tz = _exact_timezone(left)
    right_tz = _exact_timezone(right)
    if left_tz is not None and right_tz is not None:
        return left_tz == right_tz
    return left == right


def _new_record(commitment_id, item):
    provenance = _provenance_of(item)
    tz = _exact_timezone(provenance["timezone"])
    reasons = []
    if any(provenance[field] is None for field in ("project", "owner", "source_revision")):
        reasons.append("INEXACT_PROVENANCE")
    if tz is None:
        reasons.append("INEXACT_TIMEZONE")
    stance = item.get("stance")
    acceptance = item.get("acceptance")
    if acceptance is not None and acceptance not in ACCEPTANCE_KINDS:
        acceptance = None
    stated_at = _instant(item.get("stated_at"), allow_naive_as=tz)
    if stated_at is None:
        reasons.append("INEXACT_TIME")
    due_kind, due_at = _due(item.get("due"), tz)
    return {
        "commitment_id": commitment_id,
        "provenance": provenance,
        "tz": tz,
        "reasons": reasons,
        "identity_conflict": False,
        "stance": stance if isinstance(stance, str) else None,
        "acceptance": acceptance,
        "stated_at": stated_at,
        "due": item.get("due"),
        "due_kind": due_kind,
        "due_at": due_at,
        "updates": 0,
        "event_notes": [],
    }


def _record_payload(item):
    return tuple(
        sorted((str(key), _freeze(value)) for key, value in item.items() if key not in _IDENTITY_FIELDS)
    )


def _update_record(record, item, duplicates):
    """Same stable commitment id: update the view entry, never add a second one."""
    if _record_payload(item) == record["payload"]:
        duplicates.append(
            {"kind": "commitment", "commitment_id": record["commitment_id"], "reason": "DUPLICATE_COMMITMENT"}
        )
        return
    record["updates"] += 1
    provenance = _provenance_of(item)
    for field in _PROVENANCE_FIELDS:
        same = _same_timezone(provenance[field], record["provenance"][field]) if field == "timezone" else provenance[field] == record["provenance"][field]
        if not same:
            record["identity_conflict"] = True
    reasons = record["reasons"]
    tz = record["tz"]
    stance = item.get("stance")
    if isinstance(stance, str):
        record["stance"] = stance
    if "acceptance" in item:
        acceptance = item.get("acceptance")
        record["acceptance"] = acceptance if acceptance in ACCEPTANCE_KINDS else None
    stated_at = _instant(item.get("stated_at"), allow_naive_as=tz)
    if stated_at is None:
        if "INEXACT_TIME" not in reasons:
            reasons.append("INEXACT_TIME")
    elif record["stated_at"] is None or stated_at > record["stated_at"]:
        record["stated_at"] = stated_at
    if "due" in item:
        due_kind, due_at = _due(item.get("due"), tz)
        record["due"], record["due_kind"], record["due_at"] = item.get("due"), due_kind, due_at


def _event_payload(item):
    return tuple(
        sorted((str(key), _freeze(value)) for key, value in item.items() if key not in _IDENTITY_FIELDS and key != "event_id")
    )


# ---------------------------------------------------------------------------
# reconciliation
# ---------------------------------------------------------------------------


def reconcile(commitments, events, *, as_of, projects):
    """Reconcile supplied commitments and project events into one read-only view.

    ``commitments`` and ``events`` are iterables of mappings and are never
    mutated. ``as_of`` is the caller-supplied evaluation instant (exact
    timezone required). ``projects`` is the exact, non-empty set of projects
    being reconciled; anything else is foreign and manufactures nothing.
    """
    if commitments is None or events is None:
        raise TypeError("commitments and events are required")
    now = _require_instant(as_of, "as_of")
    scope = _require_projects(projects)

    excluded = []
    ignored = []
    duplicates = []
    unattributed = []
    records = {}
    order = []
    buckets = {}

    for raw in commitments:
        item = _mapping(raw, "commitments")
        commitment_id = _text(item.get("commitment_id"))
        project = _text(item.get("project"))
        if commitment_id is None:
            excluded.append({"kind": "commitment", "commitment_id": None, "project": project, "reason": "INEXACT_COMMITMENT_ID"})
            continue
        if project is None or project not in scope:
            excluded.append({"kind": "commitment", "commitment_id": commitment_id, "project": project, "reason": "FOREIGN_PROJECT"})
            continue
        if commitment_id in records:
            _update_record(records[commitment_id], item, duplicates)
            continue
        record = _new_record(commitment_id, item)
        record["payload"] = _record_payload(item)
        records[commitment_id] = record
        buckets[commitment_id] = []
        order.append(commitment_id)

    seen_event_ids = set()
    seen_event_payloads = set()
    for raw in events:
        item = _mapping(raw, "events")
        event_id = _text(item.get("event_id"))
        commitment_id = _text(item.get("commitment_id"))
        payload = _event_payload(item)
        if (event_id is not None and event_id in seen_event_ids) or payload in seen_event_payloads:
            duplicates.append(
                {"kind": "event", "event_id": event_id, "commitment_id": commitment_id, "reason": "DUPLICATE_EVENT"}
            )
            continue
        if event_id is not None:
            seen_event_ids.add(event_id)
        seen_event_payloads.add(payload)
        project = _text(item.get("project"))
        if project is None or project not in scope:
            excluded.append({"kind": "event", "event_id": event_id, "commitment_id": commitment_id, "project": project, "reason": "FOREIGN_PROJECT"})
            continue
        if commitment_id is None or commitment_id not in records:
            unattributed.append({"kind": "event", "event_id": event_id, "commitment_id": commitment_id, "reason": "UNKNOWN_COMMITMENT"})
            continue
        buckets[commitment_id].append((event_id, item))

    entries = [_reconcile_record(records[cid], buckets[cid], ignored, now) for cid in order]
    entries.sort(key=lambda entry: entry["commitment_id"])
    counts = dict((state, 0) for state in STATES)
    for entry in entries:
        counts[entry["state"]] += 1
    return {
        "schema": SCHEMA,
        "as_of": _iso(now),
        "projects": sorted(scope),
        "entries": entries,
        "counts": counts,
        "excluded": excluded,
        "ignored": ignored,
        "duplicates": duplicates,
        "unattributed": unattributed,
    }


def _ignore(ignored, event_id, commitment_id, reason):
    ignored.append({"kind": "event", "event_id": event_id, "commitment_id": commitment_id, "reason": reason})


def _reconcile_record(record, event_items, ignored, now):
    reasons = list(record["reasons"])
    notes = list(record["event_notes"])
    provenance = record["provenance"]
    commitment_id = record["commitment_id"]
    if record["identity_conflict"] and "CONFLICTING_IDENTITY" not in reasons:
        reasons.append("CONFLICTING_IDENTITY")

    prepared = []
    for event_id, item in event_items:
        kind = item.get("type")
        occurred_at = _instant(item.get("occurred_at"), allow_naive_as=record["tz"])
        exact = all(_text(item.get(field)) == provenance[field] for field in ("project", "owner", "source_revision"))
        exact = exact and record["tz"] is not None and _same_timezone(item.get("timezone"), provenance["timezone"])
        prepared.append((event_id, item, kind, occurred_at, exact))
    prepared.sort(key=lambda row: (row[3] or datetime.max.replace(tzinfo=timezone.utc), row[0] or ""))

    # Acceptance is established before anything is applied: a claim that
    # predates the acceptance that created the obligation cannot prove it.
    acceptance_times = []
    if record["stance"] == "accepted" and record["acceptance"] != "implied" and record["stated_at"] is not None:
        acceptance_times.append(record["stated_at"])
    for event_id, item, kind, occurred_at, exact in prepared:
        if kind == "accepted" and exact and occurred_at is not None and item.get("acceptance") == "explicit":
            acceptance_times.append(occurred_at)
    accepted_at = max(acceptance_times) if acceptance_times else None
    has_acceptance = accepted_at is not None
    claim_threshold = accepted_at if accepted_at is not None else record["stated_at"]

    completions = []
    terminal = []
    due_candidates = []
    for event_id, item, kind, occurred_at, exact in prepared:
        if kind not in EVENT_TYPES:
            _ignore(ignored, event_id, commitment_id, "UNKNOWN_EVENT_TYPE")
            continue
        if not exact or occurred_at is None:
            _ignore(ignored, event_id, commitment_id, "INEXACT_EVENT_PROVENANCE" if not exact else "INEXACT_EVENT_TIME")
            continue
        if kind == "accepted":
            if item.get("acceptance") != "explicit":
                notes.append("IMPLIED_INTENT_NOT_AN_ACCEPTANCE")
            continue
        if kind in ("discussed", "proposed"):
            notes.append("SOURCE_STANCE_ONLY")
            continue
        threshold = claim_threshold if kind in ("completed", "cancelled", "revoked") else record["stated_at"]
        if threshold is not None and occurred_at < threshold:
            reason = "STALE_COMPLETION_IGNORED" if kind == "completed" else "STALE_EVENT_IGNORED"
            _ignore(ignored, event_id, commitment_id, reason)
            continue
        if kind == "due_set":
            due_candidates.append((occurred_at, event_id, item.get("due")))
            continue
        if kind in ("cancelled", "revoked"):
            terminal.append((occurred_at, event_id, "ACCEPTANCE_REVOKED" if kind == "revoked" else "CANCELLED_BY_EVENT"))
            continue
        evidence = item.get("evidence")
        evidence_key = _evidence_key(evidence)
        if evidence_key is None:
            _ignore(ignored, event_id, commitment_id, "COMPLETION_WITHOUT_EVIDENCE")
            continue
        completions.append((occurred_at, event_id, evidence_key, evidence))

    for occurred_at, event_id, value in sorted(due_candidates, key=lambda row: (row[0], row[1] or "")):
        due_kind, due_at = _due(value, record["tz"])
        record["due"], record["due_kind"], record["due_at"] = value, due_kind, due_at

    exact_record = not record["identity_conflict"] and not any(
        reason in reasons for reason in ("INEXACT_PROVENANCE", "INEXACT_TIMEZONE", "INEXACT_TIME")
    )
    if not exact_record:
        state, obligation, evidence = "UNKNOWN", False, []
    elif completions and terminal:
        state, obligation, evidence = "UNKNOWN", False, []
        reasons.append("CONFLICTING_COMPLETION")
    elif len(set(row[2] for row in completions)) > 1:
        state, obligation, evidence = "UNKNOWN", False, []
        reasons.append("CONFLICTING_COMPLETION")
    elif completions:
        if has_acceptance:
            state, obligation = "COMPLETED_WITH_EVIDENCE", False
            evidence = [completions[-1][3]]
            reasons.append("COMPLETED_WITH_SUPPLIED_EVIDENCE")
        else:
            state, obligation, evidence = _stance_state(record, reasons)
            notes.append("COMPLETION_WITHOUT_ACCEPTANCE_IGNORED")
    elif terminal:
        if has_acceptance:
            state, obligation, evidence = "CANCELLED", False, []
            reasons.append(terminal[-1][2])
        else:
            state, obligation, evidence = _stance_state(record, reasons)
            notes.append("TERMINAL_CLAIM_WITHOUT_ACCEPTANCE_IGNORED")
    else:
        state, obligation, evidence = _resolved_state(record, reasons, has_acceptance, now)

    for note in notes:
        if note not in reasons:
            reasons.append(note)
    return {
        "commitment_id": commitment_id,
        "provenance": dict((field, provenance[field]) for field in _PROVENANCE_FIELDS),
        "state": state,
        "obligation": obligation,
        "due": record["due"],
        "due_kind": record["due_kind"],
        "due_at": _iso(record["due_at"]),
        "accepted_at": _iso(accepted_at),
        "stated_at": _iso(record["stated_at"]),
        "evidence": evidence,
        "reasons": reasons,
        "updates": record["updates"],
    }


def _stance_state(record, reasons):
    """No verifiable lifecycle claim: report only what the source stance says."""
    if record["stance"] not in STANCES:
        reasons.append("UNKNOWN_STANCE")
        return ("UNKNOWN", False, [])
    if record["stance"] == "proposal":
        reasons.append("PROPOSED_NOT_ACCEPTED")
        return ("PROPOSAL", False, [])
    reasons.append("IMPLIED_INTENT_NOT_AN_ACCEPTANCE")
    return ("DISCUSSION", False, [])


def _resolved_state(record, reasons, has_acceptance, now):
    """Explicit acceptance on exact provenance: approved, overdue or unknown."""
    if not has_acceptance:
        return _stance_state(record, reasons)
    if record["due_kind"] == "AMBIGUOUS":
        reasons.append("AMBIGUOUS_DUE_DATE")
        return ("UNKNOWN", False, [])
    if record["due_kind"] == "ABSENT":
        reasons.append("NO_EXPLICIT_DUE_DATE")
        return ("APPROVED", True, [])
    if now > record["due_at"]:
        reasons.append("EXPLICIT_DUE_PASSED")
        return ("OVERDUE", True, [])
    reasons.append("EXPLICIT_DUE_IN_FUTURE")
    return ("APPROVED", True, [])


def open_obligations(view):
    """Read-only obligations of a view, for the M02/M05 executive memory consumers.

    Returns only ``obligation`` rows (``APPROVED`` / ``OVERDUE``), earliest
    explicit deadline first and undated rows last. No registry and no state is
    created: the rows are derived from ``view`` alone.
    """
    rows = []
    for entry in view["entries"]:
        if not entry["obligation"]:
            continue
        rows.append(
            {
                "commitment_id": entry["commitment_id"],
                "project": entry["provenance"]["project"],
                "owner": entry["provenance"]["owner"],
                "source_revision": entry["provenance"]["source_revision"],
                "timezone": entry["provenance"]["timezone"],
                "state": entry["state"],
                "due": entry["due"],
                "due_at": entry["due_at"],
            }
        )
    rows.sort(key=lambda row: (row["due_at"] is None, row["due_at"] or "", row["commitment_id"]))
    return rows
