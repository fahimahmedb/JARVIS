"""Deterministic user-intervention evidence classification (R09, DEV only).

Pure functions over a synthetic journey-event fixture. Classifies events into
required approvals, clarifications, technical retries, automated steps and
STOP events; deduplicates exact re-sends; keeps unknown actors separate.

Hard guarantees enforced by this module:
- Exact duplicates collapse to one unique event; an altered duplicate (same id,
  different actor/kind/receipt) or a receipt shared by two distinct ids is a
  conflict and the whole fixture is rejected.
- REQUIRED_APPROVAL and STOP events are structurally never counted as avoidable.
- Savings are never claimed without a matched, comparable baseline:
  proven_avoidable_owner_actions stays None without a matched baseline and an
  actual user_active_seconds; proven_time_saved_s additionally requires an
  actual baseline user_active_seconds. Otherwise both stay None (unknowns are
  preserved, never fabricated).
- The classifier is pure: it never mutates its input and never touches rights,
  runtime, files, network or clocks.
"""

SCHEMA = "R09-USER-INTERVENTION-EVIDENCE-FIXTURE/1"

EVENT_FIELDS = ("actor", "id", "kind", "receipt")
KNOWN_ACTORS = frozenset(("OWNER", "JARVIS"))
OWNER_ACTOR = "OWNER"
KINDS = frozenset((
    "REQUIRED_APPROVAL",
    "CLARIFICATION",
    "TECHNICAL_RETRY",
    "AUTOMATED_STEP",
    "STOP",
))
# Kinds that can never be counted as avoidable owner actions, by definition.
NEVER_AVOIDABLE_KINDS = frozenset(("REQUIRED_APPROVAL", "STOP"))
# The only kind the classifier may attribute as an avoidable owner action,
# and only when a matched comparable baseline plus actual time exist.
AVOIDABLE_OWNER_KIND = "TECHNICAL_RETRY"

RESULT_FIELDS = (
    "unique_events",
    "duplicate_events",
    "owner_actions",
    "required_approvals",
    "clarifications",
    "technical_retries",
    "automated_steps",
    "stop_events",
    "unknown_actor_events",
    "proven_avoidable_owner_actions",
    "proven_time_saved_s",
    "savings_claimed",
)


class EvidenceFixtureError(ValueError):
    """Raised when a fixture cannot be classified deterministically."""

    def __init__(self, code, message):
        ValueError.__init__(self, "%s: %s" % (code, message))
        self.code = code


def _require_nonempty_str(value, code, what):
    if not isinstance(value, str) or not value:
        raise EvidenceFixtureError(code, "%s must be a non-empty string" % what)
    return value


def _validate_event(event, position):
    if not isinstance(event, dict):
        raise EvidenceFixtureError(
            "event_not_object", "event at position %d is not an object" % position)
    missing = [f for f in EVENT_FIELDS if f not in event]
    if missing:
        raise EvidenceFixtureError(
            "event_missing_field",
            "event at position %d missing fields %s" % (position, sorted(missing)))
    extra = sorted(k for k in event if k not in EVENT_FIELDS)
    if extra:
        raise EvidenceFixtureError(
            "event_unknown_field",
            "event at position %d has unknown fields %s" % (position, extra))
    actor = _require_nonempty_str(event["actor"], "event_bad_actor",
                                  "actor at position %d" % position)
    event_id = _require_nonempty_str(event["id"], "event_bad_id",
                                     "id at position %d" % position)
    kind = _require_nonempty_str(event["kind"], "event_bad_kind",
                                 "kind at position %d" % position)
    receipt = _require_nonempty_str(event["receipt"], "event_bad_receipt",
                                    "receipt at position %d" % position)
    if kind not in KINDS:
        raise EvidenceFixtureError(
            "event_unknown_kind",
            "event at position %d has unknown kind %r" % (position, kind))
    return (actor, event_id, kind, receipt)


def _deduplicate(events):
    """Return (unique_events, duplicate_count), rejecting conflicts.

    unique_events preserves first-seen order as (actor, id, kind, receipt).
    """
    seen_by_id = {}
    id_by_receipt = {}
    unique = []
    duplicates = 0
    for position, raw in enumerate(events):
        actor, event_id, kind, receipt = _validate_event(raw, position)
        identity = (actor, kind, receipt)
        if event_id in seen_by_id:
            if seen_by_id[event_id] == identity:
                duplicates += 1
                continue
            raise EvidenceFixtureError(
                "duplicate_id_conflict",
                "event id %r re-sent with altered actor/kind/receipt" % event_id)
        other_id = id_by_receipt.get(receipt)
        if other_id is not None and other_id != event_id:
            raise EvidenceFixtureError(
                "receipt_conflict",
                "receipt %r shared by distinct event ids %r and %r"
                % (receipt, other_id, event_id))
        seen_by_id[event_id] = identity
        id_by_receipt[receipt] = event_id
        unique.append((actor, event_id, kind, receipt))
    return unique, duplicates


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_top_level(fixture):
    if not isinstance(fixture, dict):
        raise EvidenceFixtureError("fixture_not_object", "fixture is not an object")
    if fixture.get("schema") != SCHEMA:
        raise EvidenceFixtureError(
            "fixture_bad_schema",
            "fixture schema must be exactly %r" % SCHEMA)
    _require_nonempty_str(fixture.get("journey"), "fixture_bad_journey", "journey")
    _require_nonempty_str(fixture.get("scope"), "fixture_bad_scope", "scope")
    events = fixture.get("events")
    if not isinstance(events, list) or not events:
        raise EvidenceFixtureError(
            "fixture_bad_events", "events must be a non-empty list")
    seconds = fixture.get("user_active_seconds")
    if seconds is not None and (not _is_number(seconds) or seconds < 0):
        raise EvidenceFixtureError(
            "fixture_bad_user_active_seconds",
            "user_active_seconds must be null or a non-negative number")
    baseline = fixture.get("matched_baseline")
    if baseline is not None and not isinstance(baseline, dict):
        raise EvidenceFixtureError(
            "fixture_bad_matched_baseline",
            "matched_baseline must be null or an object")
    return events, seconds, baseline


def _baseline_is_comparable(baseline, journey):
    if baseline is None:
        return False
    _require_nonempty_str(baseline.get("journey"),
                          "baseline_bad_journey", "matched_baseline.journey")
    return baseline["journey"] == journey


def _savings(unique, user_active_seconds, baseline, journey):
    """Return (proven_avoidable_owner_actions, proven_time_saved_s).

    Both stay None (unknown preserved) unless the claims are admissible:
    - a matched baseline comparable on journey, and an actual
      user_active_seconds, are required for any avoidable-action count;
    - an actual numeric baseline user_active_seconds is additionally required
      to claim time saved;
    - REQUIRED_APPROVAL and STOP are never counted as avoidable.
    """
    if not _baseline_is_comparable(baseline, journey):
        return None, None
    if user_active_seconds is None:
        # No actual time: nothing provable, keep both unknowns.
        return None, None
    avoidable = sum(
        1 for actor, _id, kind, _receipt in unique
        if actor == OWNER_ACTOR and kind == AVOIDABLE_OWNER_KIND
        and kind not in NEVER_AVOIDABLE_KINDS
    )
    baseline_seconds = baseline.get("user_active_seconds")
    if not _is_number(baseline_seconds) or baseline_seconds < 0:
        return avoidable, None
    return avoidable, max(0, baseline_seconds - user_active_seconds)


def classify(fixture):
    """Classify one user-intervention evidence fixture deterministically.

    Returns a plain dict with exactly RESULT_FIELDS. Raises
    EvidenceFixtureError on any structural problem, altered duplicate or
    receipt conflict. Pure: the input fixture is never modified.
    """
    events, user_active_seconds, baseline = _validate_top_level(fixture)
    unique, duplicates = _deduplicate(events)

    counts = {
        "owner_actions": 0,
        "required_approvals": 0,
        "clarifications": 0,
        "technical_retries": 0,
        "automated_steps": 0,
        "stop_events": 0,
        "unknown_actor_events": 0,
    }
    kind_field = {
        "REQUIRED_APPROVAL": "required_approvals",
        "CLARIFICATION": "clarifications",
        "TECHNICAL_RETRY": "technical_retries",
        "AUTOMATED_STEP": "automated_steps",
        "STOP": "stop_events",
    }
    for actor, _event_id, kind, _receipt in unique:
        if actor not in KNOWN_ACTORS:
            # Unknown actors are counted separately, never merged into the
            # owner/automated breakdown.
            counts["unknown_actor_events"] += 1
            continue
        if actor == OWNER_ACTOR:
            counts["owner_actions"] += 1
        counts[kind_field[kind]] += 1

    avoidable, time_saved = _savings(
        unique, user_active_seconds, baseline, fixture["journey"])

    result = {
        "unique_events": len(unique),
        "duplicate_events": duplicates,
    }
    result.update(counts)
    result["proven_avoidable_owner_actions"] = avoidable
    result["proven_time_saved_s"] = time_saved
    result["savings_claimed"] = (
        avoidable is not None or time_saved is not None)
    assert tuple(result) == RESULT_FIELDS, "result field drift"
    return result
