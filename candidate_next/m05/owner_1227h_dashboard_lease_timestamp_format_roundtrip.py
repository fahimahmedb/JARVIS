"""Cockpit rendering of an event's UTC timestamp — format-roundtrip candidate.

Lot OWNER-20261227-H (DASHBOARD-LEASE-TIMESTAMP-FORMAT-ROUNDTRIP), scope
DEV_CANDIDATE_ONLY: an isolated display candidate. It does not modify
jarvis/dashboard.py, serves no request, and touches no file, clock or network.

Reused contract — jarvis/dashboard.py, ``_utc_timestamp``: an exact int/float
(bool refused) >= 0 renders as ``datetime.fromtimestamp(value,
timezone.utc).isoformat()``; anything else renders ``None``. The candidate
imports the versioned function whenever the package is importable
(CONTRACT_SOURCE == "jarvis.dashboard") and otherwise falls back to the
byte-compatible copy ``_local_utc_timestamp`` below; the test suite proves
both paths byte-equal the versioned function.

Delivered invariants:
1. ``attest(value) -> str | None`` produces an attested instant only inside
   the ``_utc_timestamp`` domain: epoch >= 0. Strings and aware datetimes are
   normalized to UTC and rendered in the very same isoformat shape, so
   attesting an ISO text equals ``_utc_timestamp(epoch_of_that_instant)``
   byte for byte (when the epoch is exactly representable).
2. Valid UTC offsets keep their equivalent instant: an ISO string whose
   offset is strictly between -24:00 and +24:00 (the datetime.timezone rule)
   is accepted, converted to UTC, and roundtrips —
   ``parse_instant(attest(v)) == parse_instant(v)``. The zone decision is
   taken on the UTC instant, not on the wall date.
3. ``render_event(value, quantum=60)`` keeps displayed rounding distinct from
   the stored instant: the rounded value carries a rounding marker and an
   explicit quantum annotation, while the stored instant is attested
   separately on the same line — even when both strings happen to be equal.
4. A date without zone, a malformed string, a wrong value type or an
   impossible (out-of-domain) timestamp never displays an attested instant:
   ``render_event`` returns a static UNKNOWN line with the matching refusal
   reason and never echoes the untrusted input.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

__all__ = ["REASONS", "classify", "attest", "parse_instant", "render_event"]


def _local_utc_timestamp(value):
    """Byte-compatible copy of jarvis/dashboard.py::_utc_timestamp."""
    if type(value) not in (int, float) or value < 0:
        return None
    try:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


try:  # REUSE the versioned contract when the JARVIS package is importable.
    from jarvis.dashboard import _utc_timestamp
    CONTRACT_SOURCE = "jarvis.dashboard"
except Exception:  # Isolated run without the package: compatible fallback.
    _utc_timestamp = _local_utc_timestamp
    CONTRACT_SOURCE = "local-compatible-copy"

# Static refusal wording; untrusted input is never echoed into the display.
REASONS = {
    "ABSENT": "aucun horodatage fourni",
    "NAIVE": "date sans zone horaire",
    "MALFORMED": "valeur mal formée",
    "IMPOSSIBLE": "horodatage impossible",
}

_REFUSAL_LINE = "UNKNOWN ({reason}) · horodatage non attesté"
_ROUND_MARK = "≈"
_STORED_SEP = " · instant stocké "
_ANNOTATION_SEP = " (arrondi à "
_ROUND_SUFFIX = " s)"

# Strict, closed ISO subset: exactly padded fields, an explicit zone designator
# (Z or +HH:MM) and a fraction bound to the seconds. No week dates, no basic
# format, no trailing newline (absolute \Z anchors), no partial strings.
_WITH_OFFSET_RE = re.compile(
    r"^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"[Tt ](?P<hour>\d{2}):(?P<minute>\d{2})"
    r"(?::(?P<second>\d{2})(?:[.,](?P<frac>\d{1,6}))?)?"
    r"(?P<offset>[Zz]|[+-]\d{2}:\d{2})\Z"
)

# Date or date-time without any zone: structurally fine, never attestable.
_WITHOUT_OFFSET_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:[Tt ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d{1,6})?)?)?\Z"
)


def _parse_string(text):
    """Return (aware UTC datetime | None, refusal code | None) for a string."""
    match = _WITH_OFFSET_RE.match(text)
    if match is None:
        if _WITHOUT_OFFSET_RE.match(text):
            return None, "NAIVE"
        return None, "MALFORMED"
    groups = match.groupdict()
    microsecond = int(groups["frac"].ljust(6, "0")) if groups["frac"] else 0
    try:
        naive = datetime(
            int(groups["year"]),
            int(groups["month"]),
            int(groups["day"]),
            int(groups["hour"]),
            int(groups["minute"]),
            int(groups["second"] or 0),
            microsecond,
        )
    except ValueError:
        # month 13, day 32, Feb 30, hour 25, minute/second 60, year 0...
        return None, "IMPOSSIBLE"
    offset = groups["offset"]
    if offset in ("Z", "z"):
        delta = timedelta(0)
    else:
        hours, minutes = int(offset[1:3]), int(offset[4:6])
        if hours > 23 or minutes > 59:
            return None, "IMPOSSIBLE"
        delta = timedelta(hours=hours, minutes=minutes)
        if offset[0] == "-":
            delta = -delta
    try:
        zone = timezone(delta)
    except ValueError:  # exactly +/-24:00 is refused by datetime.timezone
        return None, "IMPOSSIBLE"
    return _domain(naive.replace(tzinfo=zone).astimezone(timezone.utc))


def _domain(utc_instant):
    """Keep the contract boundary: only instants with epoch >= 0 attest."""
    if utc_instant.timestamp() < 0:
        return None, "IMPOSSIBLE"
    return utc_instant, None


def _instant(value):
    """Return (aware UTC datetime | None, refusal code | None) for any value."""
    if value is None:
        return None, "ABSENT"
    if type(value) in (int, float):  # exact-type check mirrors the contract
        stamp = _utc_timestamp(value)
        if stamp is None:
            return None, "IMPOSSIBLE"
        parsed, _ = _parse_string(stamp)  # contract output always re-parses
        if parsed is None:
            return None, "IMPOSSIBLE"
        return parsed, None
    if type(value) is str:
        return _parse_string(value)
    if type(value) is datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return None, "NAIVE"
        return _domain(value.astimezone(timezone.utc))
    return None, "MALFORMED"


def classify(value):
    """None when the value can attest an instant, else the refusal code."""
    return _instant(value)[1]


def attest(value):
    """UTC instant in _utc_timestamp format, or None when nothing is attestable."""
    if type(value) in (int, float):
        return _utc_timestamp(value)
    instant, _ = _instant(value)
    return None if instant is None else instant.isoformat()


def parse_instant(value):
    """Strict offset-bearing ISO string -> aware UTC datetime, else None."""
    if type(value) is not str:
        return None
    instant, _ = _parse_string(value)
    return instant


def render_event(value, quantum=60):
    """Cockpit line for an event timestamp; refusal lines carry no instant.

    Attested values render as:
        ``≈<rounded> (arrondi à <q> s) · instant stocké <attested>``
    where ``<rounded>`` is floor-rounded to ``quantum`` seconds, marked as a
    displayed rounding, and ``<attested>`` is the exact stored instant. The
    two are always visually distinct, even when numerically equal.

    Refused values render a static ``UNKNOWN (<reason>)`` line with no date at
    all and never echo the input.
    """
    if type(quantum) is not int or quantum < 1:
        raise ValueError("quantum must be a positive integer number of seconds")
    instant, code = _instant(value)
    if instant is None:
        return _REFUSAL_LINE.format(reason=REASONS[code])
    seconds = int(instant.timestamp())
    rounded = seconds - (seconds % quantum)
    rounded_text = _utc_timestamp(rounded)
    if rounded_text is None:  # unreachable inside the attested domain
        return _REFUSAL_LINE.format(reason=REASONS["IMPOSSIBLE"])
    return (
        f"{_ROUND_MARK}{rounded_text}{_ANNOTATION_SEP}{quantum}{_ROUND_SUFFIX}"
        f"{_STORED_SEP}{attest(value)}"
    )


if __name__ == "__main__":
    import json

    print(json.dumps({
        "status": "DEMO_RENDER_EVENT",
        "scope": "DEV_CANDIDATE_ONLY",
        "contract_source": CONTRACT_SOURCE,
        "renders": [
            render_event(1766851237.125, 60),
            render_event("2026-12-27T13:00:37+01:00", 60),
            render_event("2026-12-27T12:00:00"),
            render_event("2026-13-01T00:00:00Z"),
            render_event("not a timestamp"),
        ],
    }, ensure_ascii=True))
