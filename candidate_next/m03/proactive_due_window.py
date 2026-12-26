"""B146-M03-PROACTIVE-DUE-WINDOW -- read-only due-window decision (DEV candidate).

Scope of this module (local synthetic fixtures only):

* Decide, for explicitly authorized local project commitments/schedules supplied
  as descriptors, whether an occurrence is inside its exact due window.
* Time resolution is timezone-exact (PEP 495 aware) and the elapsed window is
  computed on exact UTC instants, never on wall-clock differences.
* Missed or repeated observations of the same occurrence are deduplicated by a
  stable event identity (label excluded, occurrence instant included).
* A current STOP (global or project) or a current revocation suppresses the
  proposal. Missing or ambiguous local times are refused, never guessed.
* The output is an outcome *proposal* addressed to the existing native event
  path for proactive J2. Nothing is scheduled, notified, sent, dispatched or
  written to a calendar: this module performs no external effect at all.

This lot is deliberately distinct from B119 / B25 / B54 / B43 / B122 (see
DISTINCT_FROM): it neither projects events, seals decisions, renders mobile
output nor delivers anything. It is a pure function of its supplied descriptors.

Stdlib only, no I/O, no state, no clock read: `decide_due_windows` is pure.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCOPE = "B146-M03-PROACTIVE-DUE-WINDOW"
FIXTURE_SCOPE = "LOCAL_SYNTHETIC_FIXTURE_ONLY"
NATIVE_EVENT_PROPOSAL_PATH = "native-event-path/proactive-j2"
EVENT_TYPE = "PROACTIVE_DUE_WINDOW"
EVENT_IDENTITY_VERSION = "EVENT_IDENTITY/1"
DISTINCT_FROM = ("B119", "B25", "B54", "B43", "B122")

OUTCOME_PROPOSAL = "OUTCOME_PROPOSAL"
NO_PROPOSAL = "NO_PROPOSAL"

DUE_EXACT = "DUE_EXACT"
DUE_WINDOW = "DUE_WINDOW"
OVERDUE_IN_WINDOW = "OVERDUE_IN_WINDOW"
OVERDUE_MISSED = "OVERDUE_MISSED"

R_GLOBAL_STOP = "GLOBAL_STOP"
R_PROJECT_STOP = "PROJECT_STOP"
R_NOT_AUTHORIZED = "NOT_AUTHORIZED"
R_REVOKED = "REVOKED"
R_ALREADY_DELIVERED = "ALREADY_DELIVERED"
R_PRIOR_DELIVERY_UNKNOWN = "PRIOR_DELIVERY_UNKNOWN"
R_DUPLICATE = "DEDUPLICATED_BY_EVENT_IDENTITY"
R_MISSING_TIME = "MISSING_TIME"
R_AMBIGUOUS_TIME = "AMBIGUOUS_TIME"
R_INVALID = "INVALID_DESCRIPTOR"
R_NOT_DUE_YET = "NOT_DUE_YET"
R_BEYOND_MISSED_CUTOFF = "BEYOND_MISSED_CUTOFF"

DELIVERED = "DELIVERED"
UNKNOWN = "UNKNOWN"
NOT_DELIVERED = "NOT_DELIVERED"
DELIVERY_STATES = (DELIVERED, UNKNOWN, NOT_DELIVERED)

# Declared effects of this module: all of them are and stay False.
EFFECTS = ("scheduler", "notification", "send", "calendar_write", "network", "process")

_UNIQUE = "UNIQUE"
_AMBIGUOUS = "AMBIGUOUS"
_NONEXISTENT = "NONEXISTENT"


class Refusal(Exception):
    """Raised for a malformed supplied observation (not for a row verdict)."""


def canonical(obj) -> str:
    """Deterministic JSON encoding used for stable identities."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def parse_instant(value) -> datetime:
    """Parse an exact UTC instant (epoch seconds or ISO-8601 with offset)."""
    if isinstance(value, bool):
        raise Refusal("TIME_NOT_BOOLEAN")
    if isinstance(value, (int, float)):
        if value != value or value in (float("inf"), float("-inf")):
            raise Refusal("TIME_NOT_FINITE")
        return datetime.fromtimestamp(value, timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise Refusal("TIME_MALFORMED") from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise Refusal("TIME_MISSING_OR_AMBIGUOUS_OFFSET")
        return parsed.astimezone(timezone.utc)
    raise Refusal("TIME_UNSUPPORTED_TYPE")


def parse_wall(value) -> datetime:
    """Parse a naive local wall-clock time (offset-free ISO-8601)."""
    if not isinstance(value, str):
        raise Refusal("WALL_TIME_UNSUPPORTED_TYPE")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise Refusal("TIME_MALFORMED") from None
    if parsed.tzinfo is not None and parsed.utcoffset() is not None:
        raise Refusal("WALL_TIME_MUST_BE_NAIVE")
    return parsed.replace(tzinfo=None)


def resolve_timezone(value):
    """Resolve a supplied timezone (IANA key or a tzinfo instance)."""
    if isinstance(value, timezone) or hasattr(value, "utcoffset"):
        key = getattr(value, "key", None) or str(value)
        return value, str(key)
    if isinstance(value, str) and value.strip():
        key = value.strip()
        try:
            return ZoneInfo(key), key
        except (ZoneInfoNotFoundError, ValueError, KeyError):
            raise Refusal("TIMEZONE_UNKNOWN") from None
    raise Refusal("TIMEZONE_UNSUPPORTED_TYPE")


def resolve_local_wall(naive: datetime, tz):
    """Exact PEP 495 resolution of a local wall-clock time in ``tz``.

    Returns ``(state, instants)`` where state is UNIQUE (one exact instant),
    AMBIGUOUS (DST fold: two distinct instants) or NONEXISTENT (DST gap: no
    instant at all). No guess is ever made for AMBIGUOUS / NONEXISTENT.
    """
    candidates = []
    for fold in (0, 1):
        aware = naive.replace(tzinfo=tz, fold=fold)
        instant = aware.astimezone(timezone.utc)
        back = instant.astimezone(tz).replace(tzinfo=None)
        if back == naive:
            candidates.append(instant)
    if not candidates:
        return _NONEXISTENT, []
    distinct = []
    for instant in candidates:
        if instant not in distinct:
            distinct.append(instant)
    if len(distinct) == 2:
        return _AMBIGUOUS, distinct
    return _UNIQUE, [distinct[0]]


def event_identity(project: str, commitment_id: str, due_utc: datetime) -> str:
    """Stable identity of one occurrence: label excluded, instant included."""
    payload = {
        "version": EVENT_IDENTITY_VERSION,
        "project": project,
        "commitment_id": commitment_id,
        "due_utc": _iso(due_utc),
    }
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def event_key(project: str, commitment_id: str, due_utc: datetime) -> str:
    """Human-readable key of the same occurrence (never used as authority)."""
    return f"{project}/{commitment_id}@{_iso(due_utc)}"


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _number(field, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Refusal("FIELD_NOT_NUMBER")
    if value != value or value in (float("inf"), float("-inf")):
        raise Refusal("FIELD_NOT_FINITE")
    if value < 0:
        raise Refusal("FIELD_NEGATIVE")
    return float(value)


def _decision(index, outcome, **fields):
    row = {
        "index": index,
        "outcome": outcome,
        "reason": None,
        "match": None,
        "detail": None,
        "project": None,
        "commitment_id": None,
        "event_identity": None,
        "event_key": None,
        "due_utc": None,
        "due_timezone": None,
        "elapsed_seconds": None,
        "window": None,
        "missed": False,
        "duplicate_of": None,
        "kept_outcome": None,
        "kept_reason": None,
        "proposal": None,
    }
    row.update(fields)
    return row


def _parse_observed_at(observation):
    if "observed_at" not in observation or observation["observed_at"] is None:
        raise Refusal("OBSERVED_AT_MISSING")
    return parse_instant(observation["observed_at"])


def _parse_deliveries(observation):
    raw = observation.get("prior_deliveries", [])
    if not isinstance(raw, (list, tuple)):
        raise Refusal("PRIOR_DELIVERIES_NOT_SEQUENCE")
    ledger = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise Refusal("PRIOR_DELIVERY_NOT_MAPPING")
        identity = entry.get("event_identity")
        state = entry.get("state")
        if not isinstance(identity, str) or not identity:
            raise Refusal("PRIOR_DELIVERY_IDENTITY_MISSING")
        if state not in DELIVERY_STATES:
            raise Refusal("PRIOR_DELIVERY_STATE_UNKNOWN")
        if identity in ledger and ledger[identity] != state:
            raise Refusal("CONFLICTING_DELIVERY_LEDGER")
        ledger[identity] = state
    return ledger


def _parse_grants(observation, observed_at):
    raw = observation.get("authorizations", [])
    if not isinstance(raw, (list, tuple)):
        raise Refusal("AUTHORIZATIONS_NOT_SEQUENCE")
    grants = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise Refusal("AUTHORIZATION_NOT_MAPPING")
        project = entry.get("project")
        if not isinstance(project, str) or not project:
            raise Refusal("AUTHORIZATION_PROJECT_MISSING")
        commitment_id = entry.get("commitment_id")
        if commitment_id is not None and not isinstance(commitment_id, str):
            raise Refusal("AUTHORIZATION_COMMITMENT_BAD_TYPE")
        granted = entry.get("granted", False)
        if not isinstance(granted, bool):
            raise Refusal("AUTHORIZATION_GRANTED_BAD_TYPE")
        granted_at = entry.get("granted_at")
        moment = parse_instant(granted_at) if granted_at is not None else None
        current = moment is None or moment <= observed_at
        grants.append((project, commitment_id, granted, current))
    return grants


def _parse_revocations(observation):
    raw = observation.get("revocations", [])
    if not isinstance(raw, (list, tuple)):
        raise Refusal("REVOCATIONS_NOT_SEQUENCE")
    revocations = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise Refusal("REVOCATION_NOT_MAPPING")
        project = entry.get("project")
        if not isinstance(project, str) or not project:
            raise Refusal("REVOCATION_PROJECT_MISSING")
        commitment_id = entry.get("commitment_id")
        if commitment_id is not None and not isinstance(commitment_id, str):
            raise Refusal("REVOCATION_COMMITMENT_BAD_TYPE")
        if "revoked_at" not in entry:
            raise Refusal("REVOCATION_TIME_MISSING")
        revoked_at = parse_instant(entry["revoked_at"])
        reinstated_raw = entry.get("reinstated_at")
        reinstated_at = parse_instant(reinstated_raw) if reinstated_raw is not None else None
        revocations.append((project, commitment_id, revoked_at, reinstated_at))
    return revocations


def _parse_stops(observation):
    global_stop = observation.get("global_stop", False)
    if not isinstance(global_stop, bool):
        raise Refusal("GLOBAL_STOP_BAD_TYPE")
    raw = observation.get("project_stops", {})
    if not isinstance(raw, dict):
        raise Refusal("PROJECT_STOPS_NOT_MAPPING")
    project_stops = {}
    for project, stopped in raw.items():
        if not isinstance(project, str) or not project or not isinstance(stopped, bool):
            raise Refusal("PROJECT_STOP_BAD_ENTRY")
        project_stops[project] = stopped
    return global_stop, project_stops


def _validate_row(row, index):
    """Validate one supplied descriptor, returning (decision | None, fields)."""
    if not isinstance(row, dict):
        return _decision(index, NO_PROPOSAL, reason=R_INVALID, detail="ROW_NOT_MAPPING"), None
    project = row.get("project")
    commitment_id = row.get("commitment_id")
    if not isinstance(project, str) or not project:
        return _decision(index, NO_PROPOSAL, reason=R_INVALID, detail="MISSING_FIELD:project"), None
    if not isinstance(commitment_id, str) or not commitment_id:
        return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                         detail="MISSING_FIELD:commitment_id", project=project), None
    base = {"project": project, "commitment_id": commitment_id}
    if "due_local" not in row or row["due_local"] in (None, ""):
        return _decision(index, NO_PROPOSAL, reason=R_MISSING_TIME,
                         detail="MISSING_DUE_LOCAL", **base), None
    if "timezone" not in row or row["timezone"] in (None, ""):
        return _decision(index, NO_PROPOSAL, reason=R_MISSING_TIME,
                         detail="MISSING_TIMEZONE", **base), None
    window = row.get("window")
    if not isinstance(window, dict):
        return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                         detail="WINDOW_NOT_MAPPING", **base), None
    if "lead_seconds" not in window or "grace_seconds" not in window:
        return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                         detail="MISSING_FIELD:window", **base), None
    try:
        lead_s = _number("lead_seconds", window["lead_seconds"])
        grace_s = _number("grace_seconds", window["grace_seconds"])
        cutoff_raw = window.get("missed_cutoff_seconds")
        cutoff_s = None if cutoff_raw is None else _number("missed_cutoff_seconds", cutoff_raw)
    except Refusal as exc:
        return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                         detail=f"WINDOW_FIELD:{exc}", **base), None
    try:
        tz, tz_key = resolve_timezone(row["timezone"])
    except Refusal as exc:
        return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                         detail=f"TIMEZONE:{exc}", **base), None
    value = row["due_local"]
    try:
        if isinstance(value, bool):
            raise Refusal("TIME_NOT_BOOLEAN")
        if isinstance(value, (int, float)):
            due_utc = parse_instant(value)
        elif isinstance(value, str):
            text = value.strip()
            if text.endswith(("Z", "z")):
                text = text[:-1] + "+00:00"
            try:
                parsed = datetime.fromisoformat(text)
            except ValueError:
                raise Refusal("TIME_MALFORMED") from None
            if parsed.tzinfo is not None and parsed.utcoffset() is not None:
                due_utc = parsed.astimezone(timezone.utc)
                if due_utc.astimezone(tz).utcoffset() != parsed.utcoffset():
                    return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                                     detail="OFFSET_TIMEZONE_MISMATCH",
                                     due_timezone=tz_key, **base), None
            else:
                state, instants = resolve_local_wall(parse_wall(value), tz)
                if state == _AMBIGUOUS:
                    return _decision(index, NO_PROPOSAL, reason=R_AMBIGUOUS_TIME,
                                     detail="DST_FOLD_TWO_INSTANTS",
                                     due_timezone=tz_key, **base), None
                if state == _NONEXISTENT:
                    return _decision(index, NO_PROPOSAL, reason=R_AMBIGUOUS_TIME,
                                     detail="DST_GAP_NO_INSTANT",
                                     due_timezone=tz_key, **base), None
                due_utc = instants[0]
        else:
            raise Refusal("TIME_UNSUPPORTED_TYPE")
    except Refusal as exc:
        return _decision(index, NO_PROPOSAL, reason=R_INVALID,
                         detail=f"TIME:{exc}", due_timezone=tz_key, **base), None
    fields = dict(base)
    fields.update({
        "_due_utc": due_utc,
        "_tz_key": tz_key,
        "_lead_s": lead_s,
        "_grace_s": grace_s,
        "_cutoff_s": cutoff_s,
    })
    return None, fields


def decide_due_windows(observation) -> dict:
    """Read-only due-window decision over supplied local descriptors.

    Pure: same input, same output. No scheduler, no notification, no send, no
    calendar access, no network, no process, no clock read, no state kept.
    """
    if not isinstance(observation, dict):
        raise Refusal("OBSERVATION_NOT_MAPPING")
    if observation.get("scope") != FIXTURE_SCOPE:
        raise Refusal("OUT_OF_SCOPE")
    observed_at = _parse_observed_at(observation)
    rows = observation.get("commitments")
    if not isinstance(rows, (list, tuple)):
        raise Refusal("COMMITMENTS_NOT_SEQUENCE")
    ledger = _parse_deliveries(observation)
    grants = _parse_grants(observation, observed_at)
    revocations = _parse_revocations(observation)
    global_stop, project_stops = _parse_stops(observation)

    observed_iso = _iso(observed_at)
    decisions = []
    seen = {}

    for index, row in enumerate(rows):
        decision, fields = _validate_row(row, index)
        if decision is not None:
            decisions.append(decision)
            continue
        project = fields["project"]
        commitment_id = fields["commitment_id"]
        due_utc = fields["_due_utc"]
        identity = event_identity(project, commitment_id, due_utc)
        key = event_key(project, commitment_id, due_utc)
        window = {
            "lead_seconds": fields["_lead_s"],
            "grace_seconds": fields["_grace_s"],
            "missed_cutoff_seconds": fields["_cutoff_s"],
        }
        common = {
            "project": project,
            "commitment_id": commitment_id,
            "event_identity": identity,
            "event_key": key,
            "due_utc": _iso(due_utc),
            "due_timezone": fields["_tz_key"],
            "window": window,
        }
        if identity in seen:
            first = seen[identity]
            decisions.append(_decision(index, NO_PROPOSAL, reason=R_DUPLICATE,
                                       duplicate_of=first["index"],
                                       kept_outcome=first["outcome"],
                                       kept_reason=first["reason"], **common))
            continue
        elapsed = observed_at - due_utc
        elapsed_seconds = elapsed.total_seconds()
        common["elapsed_seconds"] = elapsed_seconds

        authorized = any(
            granted and current
            and grant_project == project
            and (grant_commitment is None or grant_commitment == commitment_id)
            for grant_project, grant_commitment, granted, current in grants
        )
        if not authorized:
            decision = _decision(index, NO_PROPOSAL, reason=R_NOT_AUTHORIZED, **common)
        elif global_stop:
            decision = _decision(index, NO_PROPOSAL, reason=R_GLOBAL_STOP, **common)
        elif project_stops.get(project, False):
            decision = _decision(index, NO_PROPOSAL, reason=R_PROJECT_STOP, **common)
        else:
            revoked = False
            for rev_project, rev_commitment, revoked_at, reinstated_at in revocations:
                current = revoked_at <= observed_at and (
                    reinstated_at is None or reinstated_at > observed_at)
                covers = rev_project == project and (
                    rev_commitment is None or rev_commitment == commitment_id)
                if current and covers:
                    revoked = True
                    break
            if revoked:
                decision = _decision(index, NO_PROPOSAL, reason=R_REVOKED, **common)
            elif ledger.get(identity) == DELIVERED:
                decision = _decision(index, NO_PROPOSAL, reason=R_ALREADY_DELIVERED, **common)
            elif ledger.get(identity) == UNKNOWN:
                decision = _decision(index, NO_PROPOSAL,
                                     reason=R_PRIOR_DELIVERY_UNKNOWN, **common)
            else:
                decision = _match_window(index, elapsed, window, observed_iso, common)
        seen[identity] = decision
        decisions.append(decision)

    proposals = [d for d in decisions if d["outcome"] == OUTCOME_PROPOSAL]
    by_reason = {}
    by_match = {}
    for decision in decisions:
        if decision["reason"] is not None:
            by_reason[decision["reason"]] = by_reason.get(decision["reason"], 0) + 1
        if decision["match"] is not None:
            by_match[decision["match"]] = by_match.get(decision["match"], 0) + 1
    return {
        "scope": SCOPE,
        "fixture_scope": FIXTURE_SCOPE,
        "observed_at": observed_iso,
        "target_path": NATIVE_EVENT_PROPOSAL_PATH,
        "proposal_only": True,
        "effects": {name: False for name in EFFECTS},
        "distinct_from": list(DISTINCT_FROM),
        "decisions": decisions,
        "summary": {
            "rows": len(decisions),
            "proposals": len(proposals),
            "no_proposal": len(decisions) - len(proposals),
            "by_reason": by_reason,
            "by_match": by_match,
        },
    }


def _match_window(index, elapsed: timedelta, window, observed_iso, common):
    lead = timedelta(seconds=window["lead_seconds"])
    grace = timedelta(seconds=window["grace_seconds"])
    cutoff = window["missed_cutoff_seconds"]
    if elapsed < -lead:
        return _decision(index, NO_PROPOSAL, reason=R_NOT_DUE_YET, **common)
    if elapsed == timedelta(0):
        match = DUE_EXACT
    elif elapsed < timedelta(0):
        match = DUE_WINDOW
    elif elapsed <= grace:
        match = OVERDUE_IN_WINDOW
    else:
        match = OVERDUE_MISSED
        if cutoff is not None and elapsed > timedelta(seconds=cutoff):
            return _decision(index, NO_PROPOSAL, reason=R_BEYOND_MISSED_CUTOFF,
                             missed=True, **common)
    proposal = {
        "proposal_only": True,
        "dispatched": False,
        "target_path": NATIVE_EVENT_PROPOSAL_PATH,
        "event_type": EVENT_TYPE,
        "event_identity": common["event_identity"],
        "event_key": common["event_key"],
        "project": common["project"],
        "commitment_id": common["commitment_id"],
        "due_utc": common["due_utc"],
        "due_timezone": common["due_timezone"],
        "match": match,
        "missed": match == OVERDUE_MISSED,
        "elapsed_seconds": common["elapsed_seconds"],
        "observed_at": observed_iso,
        "window": dict(window),
        "distinct_from": list(DISTINCT_FROM),
        "scope": SCOPE,
    }
    return _decision(index, OUTCOME_PROPOSAL, match=match,
                     missed=match == OVERDUE_MISSED, proposal=proposal, **common)
