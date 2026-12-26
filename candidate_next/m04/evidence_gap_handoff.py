"""M04 B120: hand an unresolved user question over as bounded evidence needs.

Pure fixture transform, no I/O and no authority. The caller passes its current
authorized claim/source coverage and its explicit required fact slots; this
returns typed evidence need descriptors for M03/M02 and performs no action. It
is not retrieval and not a task executor: it never generates a web target,
never browses or calls a tool, never infers access, never submits a file,
never launches an agent and never invents a fact the caller did not declare.

Existing readable evidence is chosen first: a slot already covered by an
authorized complete claim yields no request, even when that claim comes from
another provided source type, and a partial OCR claim is kept as readable
evidence while only its residual is requested. The remaining missing material
facts are grouped by the source type provided on the slot, and a narrow
missing-input request is proposed only where some source of that type still
holds current rights. Duplicate, partial, unknown, unavailable, revoked-rights
and conflict reasons are preserved with source provenance and current rights
instead of being silently merged; a conflict is handed over as such because the
claims already exist and a missing-input request would not resolve it.

Boundaries stay explicit in the output: B94 tool plan (admission), B92 summary
(result) and B108 strategy choice are produced elsewhere, and ``action``,
``tool_plan``, ``summary`` and ``strategy`` stay None.

Requirement refs: PRODUCT:F03, F07, F10, F15, F23; INT01, INT02, INT03.
Local input refs B23-M04-DOC-PROJECTION and B27-M02-SOURCE-ADAPTER are working
descriptors only: never product qualification and never authority.
"""
from __future__ import annotations

import re

SCHEMA = "JARVIS-M04-EVIDENCE-GAP-HANDOFF/1"
KIND = "EVIDENCE_NEED_DESCRIPTOR"
REQUEST_KIND = "MISSING_INPUT_REQUEST"
SCOPE = "FIXTURE_SYNTHETIQUE_DEV"
CONSUMERS = ("M03", "M02")
BOUNDARIES = ("B94_TOOL_PLAN_ADMISSION", "B92_SUMMARY_RESULT", "B108_STRATEGY_CHOICE")
UNRESOLVED = "UNRESOLVED"

AUTHORIZED = "AUTHORIZED"
REVOKED = "REVOKED"
RIGHTS = (AUTHORIZED, REVOKED)

COMPLETE = "COMPLETE"
PARTIAL_OCR = "PARTIAL_OCR"
UNKNOWN = "UNKNOWN"
UNAVAILABLE = "UNAVAILABLE"
COVERAGE_STATES = (COMPLETE, PARTIAL_OCR, UNKNOWN, UNAVAILABLE)

STATE_COVERED = "COVERED"
STATE_DUPLICATE = "DUPLICATE"
STATE_CONFLICT = "CONFLICT"
STATE_PARTIAL = "PARTIAL"
STATE_UNKNOWN = UNKNOWN
STATE_UNAVAILABLE = UNAVAILABLE
STATE_RIGHTS_REVOKED = "RIGHTS_REVOKED"
STATE_MISSING = "MISSING"
STATES = (STATE_COVERED, STATE_DUPLICATE, STATE_CONFLICT, STATE_PARTIAL,
          STATE_UNKNOWN, STATE_UNAVAILABLE, STATE_RIGHTS_REVOKED, STATE_MISSING)
RESOLVED_STATES = (STATE_COVERED, STATE_DUPLICATE)
REQUESTABLE_STATES = (STATE_MISSING, STATE_PARTIAL, STATE_UNKNOWN,
                      STATE_UNAVAILABLE, STATE_RIGHTS_REVOKED)

REASON_CONFLICT = "CONFLICT"
REASON_DUPLICATE = "DUPLICATE"
REASON_PARTIAL = "PARTIAL_OCR"
REASON_UNKNOWN = "UNKNOWN"
REASON_UNAVAILABLE = "UNAVAILABLE"
REASON_RIGHTS = "RIGHTS_REVOKED"
REASON_UNRELATED = "UNRELATED"
REASONS = (REASON_CONFLICT, REASON_DUPLICATE, REASON_PARTIAL, REASON_UNKNOWN,
           REASON_UNAVAILABLE, REASON_RIGHTS, REASON_UNRELATED)
REASON_ORDER = REASONS

SUFFICIENT = "SUFFICIENT"
GAP = "GAP"
CONFLICT_STATUS = "CONFLICT"
STATUSES = (SUFFICIENT, GAP, CONFLICT_STATUS)

NO_AUTHORIZED_SOURCE = "NO_AUTHORIZED_SOURCE"

MAX_TEXT = 2048
MAX_VALUE = 512
MAX_SOURCES = 24
MAX_SLOTS = 24
MAX_COVERAGE = 96

# Token shapes exclude spaces, slashes, schemes and queries: a fact, a source
# or a source type can never name a path or a web target.
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}")
_TYPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")


class Refusal(Exception):
    """Input outside the declared fixture contract: refuse it, never guess."""


def need(condition, code):
    if not condition:
        raise Refusal(code)


def _token(value):
    return type(value) is str and _TOKEN.fullmatch(value) is not None


def _source_type(value):
    return type(value) is str and _TYPE.fullmatch(value) is not None


def _ordered(collected):
    return tuple(reason for reason in REASON_ORDER if reason in collected)


def _question(question):
    need(type(question) is dict and question.keys() == {"id", "text"}, "BAD_QUESTION")
    need(_token(question["id"]), "BAD_QUESTION")
    need(type(question["text"]) is str and 1 <= len(question["text"]) <= MAX_TEXT, "BAD_QUESTION")
    return dict(id=question["id"], text=question["text"])


def _sources(sources):
    need(type(sources) is tuple and len(sources) >= 1, "BAD_SOURCE")
    need(len(sources) <= MAX_SOURCES, "LIMIT_EXCEEDED")
    out = []
    seen = set()
    for entry in sources:
        need(type(entry) is dict and entry.keys() == {"id", "type", "rights"}, "BAD_SOURCE")
        need(_token(entry["id"]), "BAD_SOURCE")
        need(entry["id"] not in seen, "DUPLICATE_SOURCE")
        seen.add(entry["id"])
        need(_source_type(entry["type"]), "BAD_SOURCE_TYPE")
        need(entry["rights"] in RIGHTS, "BAD_SOURCE")
        out.append(dict(id=entry["id"], type=entry["type"], rights=entry["rights"]))
    return tuple(out)


def _slots(slots, sources):
    need(type(slots) is tuple and len(slots) >= 1, "BAD_SLOT")
    need(len(slots) <= MAX_SLOTS, "LIMIT_EXCEEDED")
    provided = {entry["type"] for entry in sources}
    out = []
    seen = set()
    for entry in slots:
        need(type(entry) is dict and entry.keys() == {"fact", "source_type", "material"}, "BAD_SLOT")
        need(_token(entry["fact"]), "BAD_SLOT")
        need(entry["fact"] not in seen, "DUPLICATE_FACT")
        seen.add(entry["fact"])
        need(_source_type(entry["source_type"]), "NO_SUCH_SOURCE_TYPE")
        need(entry["source_type"] in provided, "NO_SUCH_SOURCE_TYPE")
        need(type(entry["material"]) is bool, "BAD_SLOT")
        out.append(dict(fact=entry["fact"], source_type=entry["source_type"],
                        material=entry["material"]))
    return tuple(out)


def _coverage(coverage, sources):
    need(type(coverage) is tuple, "BAD_COVERAGE")
    need(len(coverage) <= MAX_COVERAGE, "LIMIT_EXCEEDED")
    known = {entry["id"] for entry in sources}
    out = []
    for entry in coverage:
        need(type(entry) is dict and entry.keys() == {"fact", "source", "state", "value"},
             "BAD_COVERAGE")
        need(_token(entry["fact"]), "BAD_COVERAGE")
        need(type(entry["source"]) is str and entry["source"] in known, "UNKNOWN_SOURCE")
        need(entry["state"] in COVERAGE_STATES, "BAD_COVERAGE")
        if entry["state"] in (COMPLETE, PARTIAL_OCR):
            need(type(entry["value"]) is str and 1 <= len(entry["value"]) <= MAX_VALUE,
                 "BAD_COVERAGE")
        else:
            need(entry["value"] is None, "BAD_COVERAGE")
        out.append(dict(fact=entry["fact"], source=entry["source"],
                        state=entry["state"], value=entry["value"]))
    return tuple(out)


def _entry_reasons(entry, source):
    """Reasons intrinsic to one coverage entry: state plus current rights."""
    collected = set()
    if source["rights"] == REVOKED:
        collected.add(REASON_RIGHTS)
    if entry["state"] == PARTIAL_OCR:
        collected.add(REASON_PARTIAL)
    elif entry["state"] == UNKNOWN:
        collected.add(REASON_UNKNOWN)
    elif entry["state"] == UNAVAILABLE:
        collected.add(REASON_UNAVAILABLE)
    return collected


def _compact(record):
    """What already exists and is reused first: provenance and rights, no value."""
    return dict(source=record["source"], source_type=record["source_type"],
                rights=record["rights"], state=record["state"], reasons=record["reasons"])


def handoff(*, question, slots, sources, coverage):
    """Return the bounded evidence need descriptor of one unresolved question.

    Pure and total on validated input: no file, network, tool or agent access
    and no fact outside ``slots``. Readable authorized evidence is chosen before
    any request; only residual missing material facts become narrow
    missing-input requests, grouped by the source type provided on the slot.
    """
    question = _question(question)
    sources = _sources(sources)
    slots = _slots(slots, sources)
    coverage = _coverage(coverage, sources)
    by_id = {entry["id"]: entry for entry in sources}
    authorized_types = {entry["type"] for entry in sources if entry["rights"] == AUTHORIZED}
    declared = {entry["fact"] for entry in slots}
    by_fact = {}
    for entry in coverage:
        by_fact.setdefault(entry["fact"], []).append(entry)

    rows = []
    for spec in slots:
        records = []
        slot_reasons = set()
        for entry in by_fact.get(spec["fact"], ()):
            source = by_id[entry["source"]]
            entry_reasons = _entry_reasons(entry, source)
            slot_reasons |= entry_reasons
            records.append(dict(source=source["id"], source_type=source["type"],
                                rights=source["rights"], state=entry["state"],
                                value=entry["value"], reasons=_ordered(entry_reasons)))
        usable = [record for record in records if record["rights"] == AUTHORIZED]
        complete = [record for record in usable if record["state"] == COMPLETE]
        values = []
        for record in complete:
            if record["value"] not in values:
                values.append(record["value"])
        if len(values) > 1:
            state = STATE_CONFLICT
            derived = {REASON_CONFLICT}
        elif complete:
            state = STATE_COVERED
            if len(complete) > 1:
                state = STATE_DUPLICATE
                derived = {REASON_DUPLICATE}
            else:
                derived = set()
        elif [record for record in usable if record["state"] == PARTIAL_OCR]:
            state, derived = STATE_PARTIAL, set()
        elif [record for record in usable if record["state"] == UNKNOWN]:
            state, derived = STATE_UNKNOWN, set()
        elif [record for record in usable if record["state"] == UNAVAILABLE]:
            state, derived = STATE_UNAVAILABLE, set()
        elif records:
            state, derived = STATE_RIGHTS_REVOKED, set()
        else:
            state, derived = STATE_MISSING, set()
        slot_reasons |= derived
        for record in complete:
            record["reasons"] = _ordered(set(record["reasons"]) | derived)
        rows.append(dict(fact=spec["fact"], source_type=spec["source_type"],
                         material=spec["material"], state=state,
                         reasons=_ordered(slot_reasons),
                         evidence=tuple(records), satisfied=state in RESOLVED_STATES))

    open_items = [row for row in rows if row["material"] and not row["satisfied"]
                  and row["state"] in REQUESTABLE_STATES]
    groups = []
    for source_type in dict.fromkeys(row["source_type"] for row in open_items):
        items = [row for row in open_items if row["source_type"] == source_type]
        grouped_reasons = set()
        for row in items:
            grouped_reasons |= set(row["reasons"])
        requestable = source_type in authorized_types
        request = None
        blocked_reason = None
        if requestable:
            request = dict(
                kind=REQUEST_KIND, source_type=source_type, route=CONSUMERS, action=None,
                items=tuple(dict(
                    fact=row["fact"], state=row["state"], reasons=row["reasons"],
                    residual=row["state"] == STATE_PARTIAL,
                    existing=tuple(_compact(record) for record in row["evidence"]))
                    for row in items))
        else:
            blocked_reason = NO_AUTHORIZED_SOURCE
        groups.append(dict(source_type=source_type,
                           facts=tuple(row["fact"] for row in items),
                           reasons=_ordered(grouped_reasons), requestable=requestable,
                           request=request, blocked_reason=blocked_reason))

    conflicts = []
    for row in rows:
        if row["state"] != STATE_CONFLICT:
            continue
        alternatives = []
        for record in row["evidence"]:
            if record["rights"] != AUTHORIZED or record["state"] != COMPLETE:
                continue
            match = next((item for item in alternatives if item["value"] == record["value"]), None)
            if match is None:
                alternatives.append(dict(value=record["value"], sources=(record["source"],)))
            else:
                match["sources"] = match["sources"] + (record["source"],)
        conflicts.append(dict(fact=row["fact"], source_type=row["source_type"],
                              material=row["material"], reasons=row["reasons"],
                              alternatives=tuple(alternatives)))

    unrelated = []
    for entry in coverage:
        if entry["fact"] in declared:
            continue
        source = by_id[entry["source"]]
        reasons = {REASON_UNRELATED} | _entry_reasons(entry, source)
        unrelated.append(dict(fact=entry["fact"], source=source["id"],
                              source_type=source["type"], rights=source["rights"],
                              state=entry["state"], value=entry["value"],
                              reasons=_ordered(reasons)))

    material_open = [row for row in rows if row["material"] and not row["satisfied"]]
    if [row for row in material_open if row["state"] == STATE_CONFLICT]:
        status = CONFLICT_STATUS
    elif material_open:
        status = GAP
    else:
        status = SUFFICIENT

    return dict(
        schema=SCHEMA, kind=KIND, scope=SCOPE,
        question=question, question_state=UNRESOLVED,
        consumers=CONSUMERS, boundaries=BOUNDARIES,
        action=None, tool_plan=None, summary=None, strategy=None,
        slots=tuple(rows),
        groups=tuple(groups),
        requests=tuple(group["request"] for group in groups if group["request"] is not None),
        conflicts=tuple(conflicts),
        unrelated=tuple(unrelated),
        status=status,
    )
