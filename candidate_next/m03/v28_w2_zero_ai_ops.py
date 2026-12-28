"""Wave 2 zero-AI page snapshot jitter filter (M03 DEV candidate).

Deterministic, stdlib-only filter for page monitoring (PRODUCT:F18, F19, F27):

* F18: one event per material change, zero AI call for non-events.
* F19: page snapshot diff with jitter suppression and duplicate-free events.
* F27: idempotent replay and explicit provenance digests.

A caller supplies one request envelope holding the project scope, the current
Git base SHA, current source pins, a filter policy and an ordered list of page
snapshots.  The module validates everything fail-closed, normalizes each
snapshot (line endings, optional whitespace collapsing, optional literal
volatile-line removal), computes a bounded deterministic line diff between
consecutive snapshots and classifies each transition:

  NO_CHANGE        raw content is identical,
  JITTER_FILTERED  content differed only by normalization noise, volatile lines
                   or below the configured materiality thresholds,
  CHANGE           material change: one deterministic event is emitted.

Absent evidence is never guessed: an empty snapshot list yields verdict
``UNKNOWN`` with reason ``NO_SNAPSHOT_EVIDENCE``; a single snapshot yields
verdict ``UNKNOWN`` with reason ``NO_TRANSITION_EVIDENCE``.

Malformed input, missing or unexpected fields, an invalid or stale base SHA
pin, a stale pin SHA, a project scope mismatch, a content digest mismatch, an
unknown source pin or a non-increasing snapshot order raise :class:`Refusal`
with a stable machine-readable code and path.  The whole request is refused;
no partial report is produced.

Scope: isolated local DEV candidate (candidate_next/m03).  Pure stdlib, no
network call, no file I/O, no wall clock, no randomness, no model call and no
mutation of the caller's objects.  Outputs are deterministic dictionaries and
canonical JSON carrying explicit provenance digests.  Not a product
qualification.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re

REQUEST_SCHEMA = "JARVIS-M03-V28-W2-ZERO-AI-OPS-REQUEST/1"
OUTPUT_SCHEMA = "JARVIS-M03-V28-W2-ZERO-AI-OPS-REPORT/1"

UNKNOWN = "UNKNOWN"
NO_CHANGE = "NO_CHANGE"
CHANGE = "CHANGE"

JITTER_FILTERED = "JITTER_FILTERED"

REASON_NO_SNAPSHOT_EVIDENCE = "NO_SNAPSHOT_EVIDENCE"
REASON_NO_TRANSITION_EVIDENCE = "NO_TRANSITION_EVIDENCE"
REASON_NO_MATERIAL_CHANGE = "NO_MATERIAL_CHANGE"
REASON_MATERIAL_CHANGE_DETECTED = "MATERIAL_CHANGE_DETECTED"

TRANSITION_IDENTICAL_RAW = "IDENTICAL_RAW"
TRANSITION_NORMALIZED_IDENTICAL = "NORMALIZED_IDENTICAL"
TRANSITION_BELOW_MIN_CHANGED_LINES = "BELOW_MIN_CHANGED_LINES"
TRANSITION_BELOW_MIN_CHANGE_RATIO = "BELOW_MIN_CHANGE_RATIO"
TRANSITION_MATERIAL_CHANGE = "MATERIAL_CHANGE"

MAX_PROJECT = 64
MAX_SOURCE_LENGTH = 512
MAX_SNAPSHOT_ID_LENGTH = 96
MAX_CONTENT_LENGTH = 65536
MAX_LINES = 2000
MAX_PINS = 256
MAX_SNAPSHOTS = 1024
MAX_VOLATILE_LITERALS = 16
MAX_VOLATILE_LITERAL_LENGTH = 128
MAX_CHANGED_LINES_THRESHOLD = 10000
MAX_RATIO_BPS = 10000
MAX_EPOCH = 32503680000

_PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_SNAPSHOT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
_BASE_SHA_RE = re.compile(r"[0-9a-f]{40}")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")

_ENVELOPE_KEYS = frozenset(
    {"schema", "project", "base_sha", "pins", "policy", "snapshots"}
)
_PIN_KEYS = frozenset({"source", "project", "base_sha", "sha256"})
_POLICY_KEYS = frozenset(
    {
        "project",
        "base_sha",
        "collapse_whitespace",
        "strip_volatile_lines",
        "volatile_literals",
        "min_changed_lines",
        "min_change_ratio_bps",
        "max_snapshots",
    }
)
_SNAPSHOT_KEYS = frozenset(
    {"id", "observed_at_epoch", "source", "pin_sha256", "content", "content_sha256"}
)

LIMITS = (
    "NO_NETWORK: nothing is fetched, resolved or invoked; every input is a declared in-memory object.",
    "NO_SIDE_EFFECT: the module reads nothing and writes nothing; outputs are deterministic dicts and canonical JSON.",
    "FAIL_CLOSED: malformed input, missing or unexpected fields, stale SHA pins, project scope mismatches and digest mismatches refuse the whole request.",
    "UNKNOWN_WHEN_ABSENT: an empty or single-snapshot request yields explicit UNKNOWN, never a fabricated change event.",
    "ZERO_AI: jitter suppression and diffing are purely deterministic and never call a model.",
)

__all__ = [
    "REQUEST_SCHEMA",
    "OUTPUT_SCHEMA",
    "UNKNOWN",
    "NO_CHANGE",
    "CHANGE",
    "JITTER_FILTERED",
    "REASON_NO_SNAPSHOT_EVIDENCE",
    "REASON_NO_TRANSITION_EVIDENCE",
    "REASON_NO_MATERIAL_CHANGE",
    "REASON_MATERIAL_CHANGE_DETECTED",
    "TRANSITION_IDENTICAL_RAW",
    "TRANSITION_NORMALIZED_IDENTICAL",
    "TRANSITION_BELOW_MIN_CHANGED_LINES",
    "TRANSITION_BELOW_MIN_CHANGE_RATIO",
    "TRANSITION_MATERIAL_CHANGE",
    "LIMITS",
    "Refusal",
    "canonical_json",
    "provenance_digest",
    "report_digest",
    "validate_request",
    "normalize_content",
    "filter_snapshots",
    "assess",
    "render_json",
]


class Refusal(ValueError):
    """Fail-closed admission error with a stable code and field path."""

    def __init__(self, code: str, path: str):
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _need(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise Refusal(code, path)


def canonical_json(value: object) -> str:
    """Return strict canonical JSON: sorted keys, compact separators, no NaN."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def provenance_digest(value: object) -> str:
    """SHA-256 of the exact UTF-8 canonical JSON representation."""

    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _digest_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def report_digest(report: object) -> str:
    """Recompute a report digest, excluding only its top-level self-reference."""

    _need(type(report) is dict, "REPORT_SHAPE_INVALID", "report")
    body = {key: value for key, value in report.items() if key != "report_sha256"}
    try:
        return provenance_digest(body)
    except (TypeError, ValueError, RecursionError):
        raise Refusal("REPORT_NOT_CANONICAL", "report")


def _exact_keys(value: object, required: frozenset, prefix: str, path: str) -> dict:
    _need(type(value) is dict, f"{prefix}_SHAPE_INVALID", path)
    keys = set(value)
    _need(required <= keys, f"{prefix}_FIELDS_MISSING", path)
    _need(keys == required, f"{prefix}_FIELDS_UNEXPECTED", path)
    return value


def _clean_text(value: object, limit: int, code: str, path: str) -> str:
    _need(
        type(value) is str
        and 0 < len(value) <= limit
        and value == value.strip()
        and not any(ord(char) < 32 or ord(char) == 127 for char in value),
        code,
        path,
    )
    return value


def _project(value: object, path: str) -> str:
    _need(
        type(value) is str and _PROJECT_RE.fullmatch(value) is not None,
        "PROJECT_INVALID",
        path,
    )
    return value


def _base_sha(value: object, path: str) -> str:
    _need(
        type(value) is str and _BASE_SHA_RE.fullmatch(value) is not None,
        "BASE_SHA_INVALID",
        path,
    )
    return value


def _sha256(value: object, code: str, path: str) -> str:
    _need(type(value) is str and _SHA256_RE.fullmatch(value) is not None, code, path)
    return value


def _integer(value: object, low: int, high: int, code: str, path: str) -> int:
    _need(
        type(value) is int and type(value) is not bool and low <= value <= high,
        code,
        path,
    )
    return value


def _parse_pins(raw_pins: object, project: str, base_sha: str) -> tuple:
    path = "pins"
    _need(type(raw_pins) is list, "PINS_SHAPE_INVALID", path)
    _need(len(raw_pins) <= MAX_PINS, "TOO_MANY_SOURCE_PINS", path)

    normalized = []
    by_source = {}
    for index, raw in enumerate(raw_pins):
        item_path = f"pins[{index}]"
        pin = _exact_keys(raw, _PIN_KEYS, "PIN", item_path)
        source = _clean_text(pin["source"], MAX_SOURCE_LENGTH, "PIN_SOURCE_INVALID", f"{item_path}.source")
        pin_project = _project(pin["project"], f"{item_path}.project")
        pin_base = _base_sha(pin["base_sha"], f"{item_path}.base_sha")
        source_sha = _sha256(pin["sha256"], "PIN_SHA256_INVALID", f"{item_path}.sha256")
        _need(source not in by_source, "DUPLICATE_SOURCE_PIN", f"{item_path}.source")
        _need(pin_project == project, "PROJECT_SCOPE_MISMATCH", f"{item_path}.project")
        _need(pin_base == base_sha, "STALE_BASE_SHA_PIN", f"{item_path}.base_sha")
        clean = {
            "source": source,
            "project": pin_project,
            "base_sha": pin_base,
            "sha256": source_sha,
        }
        normalized.append(clean)
        by_source[source] = clean

    normalized.sort(key=lambda item: item["source"])
    return normalized, by_source


def _parse_policy(raw_policy: object, project: str, base_sha: str) -> dict:
    path = "policy"
    policy = _exact_keys(raw_policy, _POLICY_KEYS, "POLICY", path)
    policy_project = _project(policy["project"], f"{path}.project")
    policy_base = _base_sha(policy["base_sha"], f"{path}.base_sha")
    _need(policy_project == project, "PROJECT_SCOPE_MISMATCH", f"{path}.project")
    _need(policy_base == base_sha, "STALE_BASE_SHA_PIN", f"{path}.base_sha")

    collapse = policy["collapse_whitespace"]
    strip_volatile = policy["strip_volatile_lines"]
    _need(type(collapse) is bool, "POLICY_BOOLEAN_INVALID", f"{path}.collapse_whitespace")
    _need(type(strip_volatile) is bool, "POLICY_BOOLEAN_INVALID", f"{path}.strip_volatile_lines")

    literals_path = f"{path}.volatile_literals"
    raw_literals = policy["volatile_literals"]
    _need(type(raw_literals) is list, "VOLATILE_LITERALS_SHAPE_INVALID", literals_path)
    _need(len(raw_literals) <= MAX_VOLATILE_LITERALS, "TOO_MANY_VOLATILE_LITERALS", literals_path)
    literals = []
    seen = set()
    for index, raw in enumerate(raw_literals):
        literal_path = f"{literals_path}[{index}]"
        literal = _clean_text(
            raw, MAX_VOLATILE_LITERAL_LENGTH, "VOLATILE_LITERAL_INVALID", literal_path
        )
        _need(literal not in seen, "DUPLICATE_VOLATILE_LITERAL", literal_path)
        seen.add(literal)
        literals.append(literal)
    if not strip_volatile:
        _need(not literals, "VOLATILE_LITERALS_INCOHERENT", literals_path)
    literals.sort()

    min_lines = _integer(
        policy["min_changed_lines"], 1, MAX_CHANGED_LINES_THRESHOLD,
        "MIN_CHANGED_LINES_INVALID", f"{path}.min_changed_lines",
    )
    min_ratio = _integer(
        policy["min_change_ratio_bps"], 0, MAX_RATIO_BPS,
        "MIN_CHANGE_RATIO_INVALID", f"{path}.min_change_ratio_bps",
    )
    max_snapshots = _integer(
        policy["max_snapshots"], 1, MAX_SNAPSHOTS,
        "MAX_SNAPSHOTS_INVALID", f"{path}.max_snapshots",
    )
    return {
        "project": policy_project,
        "base_sha": policy_base,
        "collapse_whitespace": collapse,
        "strip_volatile_lines": strip_volatile,
        "volatile_literals": literals,
        "min_changed_lines": min_lines,
        "min_change_ratio_bps": min_ratio,
        "max_snapshots": max_snapshots,
    }


def _content_text(value: object, path: str) -> str:
    _need(
        type(value) is str
        and len(value) <= MAX_CONTENT_LENGTH
        and "\x00" not in value
        and not any(
            ord(char) < 32 and char not in ("\t", "\n", "\r")
            for char in value
        )
        and not any(ord(char) == 127 for char in value),
        "SNAPSHOT_CONTENT_INVALID",
        path,
    )
    return value


def _parse_snapshots(
    raw_snapshots: object, pins: dict, policy: dict
) -> list:
    path = "snapshots"
    _need(type(raw_snapshots) is list, "SNAPSHOTS_SHAPE_INVALID", path)
    _need(
        len(raw_snapshots) <= policy["max_snapshots"],
        "TOO_MANY_SNAPSHOTS",
        path,
    )

    normalized = []
    seen_ids = set()
    previous_epoch = None
    for index, raw in enumerate(raw_snapshots):
        item_path = f"snapshots[{index}]"
        snapshot = _exact_keys(raw, _SNAPSHOT_KEYS, "SNAPSHOT", item_path)

        snapshot_id = snapshot["id"]
        _need(
            type(snapshot_id) is str
            and _SNAPSHOT_ID_RE.fullmatch(snapshot_id) is not None,
            "SNAPSHOT_ID_INVALID",
            f"{item_path}.id",
        )
        _need(snapshot_id not in seen_ids, "DUPLICATE_SNAPSHOT_ID", f"{item_path}.id")
        seen_ids.add(snapshot_id)

        observed = _integer(
            snapshot["observed_at_epoch"], 0, MAX_EPOCH,
            "SNAPSHOT_TIME_INVALID", f"{item_path}.observed_at_epoch",
        )
        if previous_epoch is not None:
            _need(
                observed > previous_epoch,
                "SNAPSHOT_ORDER_INVALID",
                f"{item_path}.observed_at_epoch",
            )
        previous_epoch = observed

        source = _clean_text(
            snapshot["source"], MAX_SOURCE_LENGTH,
            "SNAPSHOT_SOURCE_INVALID", f"{item_path}.source",
        )
        _need(source in pins, "UNKNOWN_SOURCE_PIN", f"{item_path}.source")
        pin_sha = _sha256(
            snapshot["pin_sha256"], "SNAPSHOT_PIN_SHA256_INVALID",
            f"{item_path}.pin_sha256",
        )
        _need(
            pin_sha == pins[source]["sha256"],
            "STALE_SHA_PIN",
            f"{item_path}.pin_sha256",
        )

        content = _content_text(snapshot["content"], f"{item_path}.content")
        _need(
            len(content.splitlines()) <= MAX_LINES,
            "SNAPSHOT_CONTENT_TOO_LARGE",
            f"{item_path}.content",
        )
        declared_digest = _sha256(
            snapshot["content_sha256"], "SNAPSHOT_CONTENT_SHA256_INVALID",
            f"{item_path}.content_sha256",
        )
        _need(
            declared_digest == _digest_text(content),
            "SNAPSHOT_CONTENT_DIGEST_MISMATCH",
            f"{item_path}.content_sha256",
        )

        normalized.append(
            {
                "id": snapshot_id,
                "observed_at_epoch": observed,
                "source": source,
                "pin_sha256": pin_sha,
                "content": content,
                "content_sha256": declared_digest,
            }
        )
    return normalized


def validate_request(request: object) -> dict:
    """Validate and normalize an entire request, or raise fail-closed."""

    envelope = _exact_keys(request, _ENVELOPE_KEYS, "ENVELOPE", "request")
    _need(
        envelope["schema"] == REQUEST_SCHEMA,
        "ENVELOPE_SCHEMA_INVALID",
        "request.schema",
    )
    project = _project(envelope["project"], "request.project")
    base_sha = _base_sha(envelope["base_sha"], "request.base_sha")
    pins, pins_by_source = _parse_pins(envelope["pins"], project, base_sha)
    policy = _parse_policy(envelope["policy"], project, base_sha)
    snapshots = _parse_snapshots(envelope["snapshots"], pins_by_source, policy)
    return {
        "schema": REQUEST_SCHEMA,
        "project": project,
        "base_sha": base_sha,
        "pins": pins,
        "policy": policy,
        "snapshots": snapshots,
    }


def normalize_content(content: str, policy: dict) -> dict:
    """Normalize one snapshot body according to an already validated policy.

    Returns deterministic fields: normalized_text, normalized_sha256,
    normalized_line_count, volatile_lines_filtered and lines.
    """

    _need(type(content) is str, "SNAPSHOT_CONTENT_INVALID", "content")
    _need(type(policy) is dict, "POLICY_SHAPE_INVALID", "policy")
    collapse = policy.get("collapse_whitespace")
    strip_volatile = policy.get("strip_volatile_lines")
    literals = policy.get("volatile_literals")
    _need(type(collapse) is bool, "POLICY_BOOLEAN_INVALID", "policy.collapse_whitespace")
    _need(type(strip_volatile) is bool, "POLICY_BOOLEAN_INVALID", "policy.strip_volatile_lines")
    _need(type(literals) is list, "VOLATILE_LITERALS_SHAPE_INVALID", "policy.volatile_literals")
    _need(
        len(literals) <= MAX_VOLATILE_LITERALS,
        "TOO_MANY_VOLATILE_LITERALS",
        "policy.volatile_literals",
    )
    for index, literal in enumerate(literals):
        _clean_text(
            literal, MAX_VOLATILE_LITERAL_LENGTH, "VOLATILE_LITERAL_INVALID",
            f"policy.volatile_literals[{index}]",
        )
    _need(
        len(set(literals)) == len(literals),
        "DUPLICATE_VOLATILE_LITERAL",
        "policy.volatile_literals",
    )
    if not strip_volatile:
        _need(
            not literals,
            "VOLATILE_LITERALS_INCOHERENT",
            "policy.volatile_literals",
        )
    _need(len(content) <= MAX_CONTENT_LENGTH, "SNAPSHOT_CONTENT_INVALID", "content")

    text = content.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = text.split("\n")
    if raw_lines and raw_lines[-1] == "":
        raw_lines.pop()

    kept = []
    filtered = 0
    for line in raw_lines:
        if strip_volatile and any(literal in line for literal in literals):
            filtered += 1
            continue
        if collapse:
            line = " ".join(line.split())
            if line == "":
                continue
        kept.append(line)

    normalized_text = "\n".join(kept)
    return {
        "normalized_text": normalized_text,
        "normalized_sha256": _digest_text(normalized_text),
        "normalized_line_count": len(kept),
        "volatile_lines_filtered": filtered,
        "lines": kept,
    }


def _line_diff(previous_lines: list, current_lines: list) -> dict:
    matcher = difflib.SequenceMatcher(
        None, previous_lines, current_lines, autojunk=False
    )
    opcodes = []
    changed_lines = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        opcodes.append([tag, i1, i2, j1, j2])
        if tag != "equal":
            changed_lines += max(i2 - i1, j2 - j1)
    total = max(1, max(len(previous_lines), len(current_lines)))
    ratio_bps = (changed_lines * MAX_RATIO_BPS) // total
    if ratio_bps > MAX_RATIO_BPS:
        ratio_bps = MAX_RATIO_BPS
    return {
        "changed_lines": changed_lines,
        "total_lines": total,
        "change_ratio_bps": ratio_bps,
        "opcodes": opcodes,
    }


def _transition_report(
    previous: dict,
    previous_norm: dict,
    current: dict,
    current_norm: dict,
    policy: dict,
) -> dict:
    diff = _line_diff(previous_norm["lines"], current_norm["lines"])
    raw_equal = previous["content_sha256"] == current["content_sha256"]
    normalized_equal = (
        previous_norm["normalized_sha256"] == current_norm["normalized_sha256"]
    )

    if raw_equal:
        classification = NO_CHANGE
        reason = TRANSITION_IDENTICAL_RAW
    elif normalized_equal:
        classification = JITTER_FILTERED
        reason = TRANSITION_NORMALIZED_IDENTICAL
    elif diff["changed_lines"] < policy["min_changed_lines"]:
        classification = JITTER_FILTERED
        reason = TRANSITION_BELOW_MIN_CHANGED_LINES
    elif diff["change_ratio_bps"] < policy["min_change_ratio_bps"]:
        classification = JITTER_FILTERED
        reason = TRANSITION_BELOW_MIN_CHANGE_RATIO
    else:
        classification = CHANGE
        reason = TRANSITION_MATERIAL_CHANGE

    diff_evidence = {
        "previous_normalized_sha256": previous_norm["normalized_sha256"],
        "current_normalized_sha256": current_norm["normalized_sha256"],
        "changed_lines": diff["changed_lines"],
        "total_lines": diff["total_lines"],
        "change_ratio_bps": diff["change_ratio_bps"],
        "opcodes": diff["opcodes"],
        "classification": classification,
        "reason": reason,
    }
    diff_sha = provenance_digest(diff_evidence)

    transition = {
        "previous_snapshot_id": previous["id"],
        "current_snapshot_id": current["id"],
        "classification": classification,
        "reason": reason,
        "raw_changed": not raw_equal,
        "normalized_changed": not normalized_equal,
        "changed_lines": diff["changed_lines"],
        "total_lines": diff["total_lines"],
        "change_ratio_bps": diff["change_ratio_bps"],
        "previous_volatile_lines_filtered": previous_norm["volatile_lines_filtered"],
        "current_volatile_lines_filtered": current_norm["volatile_lines_filtered"],
        "previous_normalized_sha256": previous_norm["normalized_sha256"],
        "current_normalized_sha256": current_norm["normalized_sha256"],
        "diff_sha256": diff_sha,
    }

    event = None
    if classification == CHANGE:
        source = current["source"]
        event_identity = {
            "project": policy["project"],
            "base_sha": policy["base_sha"],
            "source": source,
            "pin_sha256": current["pin_sha256"],
            "previous_snapshot_id": previous["id"],
            "current_snapshot_id": current["id"],
            "previous_normalized_sha256": previous_norm["normalized_sha256"],
            "current_normalized_sha256": current_norm["normalized_sha256"],
            "changed_lines": diff["changed_lines"],
            "change_ratio_bps": diff["change_ratio_bps"],
            "diff_sha256": diff_sha,
        }
        event_id = provenance_digest(event_identity)
        event = {
            "event_id": event_id,
            "alert_key": event_id,
            "project": policy["project"],
            "base_sha": policy["base_sha"],
            "source": source,
            "pin_sha256": current["pin_sha256"],
            "previous_snapshot_id": previous["id"],
            "current_snapshot_id": current["id"],
            "previous_content_sha256": previous["content_sha256"],
            "current_content_sha256": current["content_sha256"],
            "previous_normalized_sha256": previous_norm["normalized_sha256"],
            "current_normalized_sha256": current_norm["normalized_sha256"],
            "changed_lines": diff["changed_lines"],
            "total_lines": diff["total_lines"],
            "change_ratio_bps": diff["change_ratio_bps"],
            "diff_sha256": diff_sha,
            "ai_calls": 0,
        }
    return transition, event


def filter_snapshots(request: object) -> dict:
    """Validate a request and return a deterministic jitter-filter report."""

    clean = validate_request(request)
    project = clean["project"]
    base_sha = clean["base_sha"]
    policy = clean["policy"]
    pins = clean["pins"]
    snapshots = clean["snapshots"]

    try:
        request_sha = provenance_digest(request)
    except (TypeError, ValueError, RecursionError):
        raise Refusal("REQUEST_NOT_CANONICAL", "request")

    normalized_snapshots = []
    normalized_bodies = []
    for snapshot in snapshots:
        body = normalize_content(snapshot["content"], policy)
        normalized_bodies.append(body)
        normalized_snapshots.append(
            {
                "id": snapshot["id"],
                "observed_at_epoch": snapshot["observed_at_epoch"],
                "source": snapshot["source"],
                "pin_sha256": snapshot["pin_sha256"],
                "content_sha256": snapshot["content_sha256"],
                "normalized_sha256": body["normalized_sha256"],
                "normalized_line_count": body["normalized_line_count"],
                "volatile_lines_filtered": body["volatile_lines_filtered"],
            }
        )

    transitions = []
    events = []
    for index in range(1, len(snapshots)):
        transition, event = _transition_report(
            snapshots[index - 1],
            normalized_bodies[index - 1],
            snapshots[index],
            normalized_bodies[index],
            policy,
        )
        transitions.append(transition)
        if event is not None:
            events.append(event)

    if not snapshots:
        verdict = UNKNOWN
        reason = REASON_NO_SNAPSHOT_EVIDENCE
        unknowns = [REASON_NO_SNAPSHOT_EVIDENCE]
    elif len(snapshots) == 1:
        verdict = UNKNOWN
        reason = REASON_NO_TRANSITION_EVIDENCE
        unknowns = [REASON_NO_TRANSITION_EVIDENCE]
    elif events:
        verdict = CHANGE
        reason = REASON_MATERIAL_CHANGE_DETECTED
        unknowns = []
    else:
        verdict = NO_CHANGE
        reason = REASON_NO_MATERIAL_CHANGE
        unknowns = []

    summary = {
        "snapshots": len(snapshots),
        "transitions": len(transitions),
        "events": len(events),
        "jitter_filtered": sum(
            1 for item in transitions if item["classification"] == JITTER_FILTERED
        ),
        "no_change": sum(
            1 for item in transitions if item["classification"] == NO_CHANGE
        ),
        "ai_calls": 0,
    }

    policy_digest = provenance_digest(policy)
    pins_digest = provenance_digest(pins)
    snapshots_digest = provenance_digest(normalized_snapshots)
    transitions_digest = provenance_digest(transitions)
    events_digest = provenance_digest(events)

    body = {
        "schema": OUTPUT_SCHEMA,
        "verdict": verdict,
        "reason": reason,
        "unknowns": unknowns,
        "project": project,
        "base_sha": base_sha,
        "policy_sha256": policy_digest,
        "pins_sha256": pins_digest,
        "snapshots_sha256": snapshots_digest,
        "transitions_sha256": transitions_digest,
        "events_sha256": events_digest,
        "request_sha256": request_sha,
        "snapshots": normalized_snapshots,
        "transitions": transitions,
        "events": events,
        "summary": summary,
    }
    body["report_sha256"] = provenance_digest(body)
    return body


def assess(request: object) -> dict:
    """Alias of :func:`filter_snapshots` for uniform module entry points."""

    return filter_snapshots(request)


def render_json(report: object) -> str:
    """Canonical JSON rendering of a report dictionary."""

    return canonical_json(report)
