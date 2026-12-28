"""Deterministic read-only lexical recall relevance and temporal policy.

Pure functions over caller-supplied memory descriptors. No storage or search
service, vectors, embeddings, model calls, data copying or external effects.
Missing metadata is never guessed: the affected item or query yields UNKNOWN.

Stable error tokens (also used by tests):
  QUERY_INVALID, QUERY_TIME_INVALID, QUERY_HORIZON_INVALID, QUERY_MODE_INVALID,
  UNKNOWN_PERMISSION, INVALID_DESCRIPTOR
"""
from __future__ import annotations

import re
import unicodedata

MODE_CURRENT = "current"
MODE_ARCHIVE = "archive"
VALID_MODES = (MODE_CURRENT, MODE_ARCHIVE)

# The stable reference instant for every relative answer in this scope.
DEFAULT_NOW = 1767225600
DEFAULT_TTL_SECONDS = 30 * 24 * 60 * 60
DEFAULT_ARCHIVE_HORIZON_SECONDS = 10 * 365 * 24 * 60 * 60
MAX_TERMS = 32

_TOKEN = re.compile(r"[a-z0-9]+")
_IDENT = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)+")

_REASONS = (
    "SCOPE_MISMATCH",
    "PERMISSION_UNKNOWN",
    "PERMISSION_REVOKED",
    "METADATA_UNKNOWN",
    "DUPLICATE_MEMORY",
    "SUPERSEDED_CONFLICTING_REVISION",
    "OUTSIDE_TIME_HORIZON",
    "STALE",
    "NOT_ARCHIVED",
    "NO_QUERY_TERM_MATCH",
    "LEXICAL_PARTIAL_MATCH",
    "LEXICAL_EXACT_MATCH",
)
REASONS = tuple(_REASONS)
_KNOWN_REASONS = frozenset(_REASONS)


class Unknown(Exception):
    """Raised with a stable token when required metadata is missing or invalid."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _unknown(code):
    raise Unknown(code)


def normalize_terms(text):
    """Lowercased identifier-preserving lexical terms (snake_case stays intact)."""
    if isinstance(text, (list, tuple)) and all(isinstance(t, str) for t in text):
        text = " ".join(text)
    if not isinstance(text, str):
        _unknown("QUERY_INVALID")
    folded = unicodedata.normalize("NFKD", text)
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    tokens = set(_TOKEN.findall(folded.lower()))
    tokens.update(_IDENT.findall(folded.lower()))
    return tuple(sorted(tokens))


_normalize_terms_keep_ids = normalize_terms


def _int(value, code):
    if type(value) is not int:
        _unknown(code)
    return value


def _hex(value, length):
    if not isinstance(value, str) or len(value) != length:
        return False
    return all(ch in "0123456789abcdef" for ch in value)


def _iso(ts):
    """UTC ISO-8601 rendering of a Unix timestamp (display only, no clock read)."""
    import datetime

    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()


def parse_query(query):
    """Validate a query descriptor and return its normalized lexical terms."""
    if not isinstance(query, dict):
        _unknown("QUERY_INVALID")
    terms = _normalize_terms_keep_ids(query.get("terms"))
    if not terms or len(terms) > MAX_TERMS:
        _unknown("QUERY_INVALID")
    project = query.get("project")
    if not isinstance(project, str) or not project.strip():
        _unknown("QUERY_INVALID")
    now = _int(query.get("now", DEFAULT_NOW), "QUERY_TIME_INVALID")
    start = query.get("time_horizon_start", 0)
    end = query.get("time_horizon_end", now)
    start = _int(start, "QUERY_HORIZON_INVALID")
    end = _int(end, "QUERY_HORIZON_INVALID")
    if not 0 <= start <= end:
        _unknown("QUERY_HORIZON_INVALID")
    mode = query.get("mode", MODE_CURRENT)
    if mode not in VALID_MODES:
        _unknown("QUERY_MODE_INVALID")
    ttl = query.get("staleness_ttl_seconds", DEFAULT_TTL_SECONDS)
    ttl = _int(ttl, "QUERY_HORIZON_INVALID")
    if ttl < 0:
        _unknown("QUERY_HORIZON_INVALID")
    if mode == MODE_ARCHIVE and not isinstance(query.get("include_archived"), bool):
        _unknown("QUERY_MODE_INVALID")
    return {"terms": terms, "project": project, "now": now,
            "time_horizon_start": start, "time_horizon_end": end,
            "mode": mode, "include_archived": bool(query.get("include_archived")),
            "staleness_ttl_seconds": ttl}


def query_identity(query):
    """Canonical string identity of the validated request (project/scope/window)."""
    q = parse_query(query)
    return "query|terms=%s|project=%s|%d-%d|mode=%s|ttl=%d" % (
        ",".join(q["terms"]), q["project"], q["time_horizon_start"],
        q["time_horizon_end"], q["mode"], q["staleness_ttl_seconds"])


def recall(memories, query):
    """Rank authorized memories for the query.

    Returns {"query_id", "view", "items", "excluded", "returned", "unknown"}
    where every item carries its stable explicit reason and every exclusion
    carries the reason that removed it.
    """
    if not isinstance(memories, (list, tuple)):
        _unknown("INVALID_DESCRIPTOR")
    q = parse_query(query)
    view = q["mode"]
    unknown = 0
    excluded = []
    kept = []
    for descriptor in memories:
        try:
            item, reason, is_unknown = _screen(descriptor, q)
        except Unknown:
            item, reason, is_unknown = None, "METADATA_UNKNOWN", True
        if is_unknown:
            unknown += 1
        if item is None:
            excluded.append({"reason": reason, "descriptor": descriptor})
        else:
            kept.append((item, reason))
    kept, dropped = _deduplicate(kept)
    excluded.extend(dropped)
    kept.sort(key=lambda pair: (-pair[0]["relevance_score"],
                                -pair[0]["timestamp"],
                                pair[0]["memory_id"]))
    items = [item for item, _ in kept]
    for item in items:
        item["requested_archive_view"] = view == MODE_ARCHIVE
        item["current_answer_eligible"] = (view == MODE_CURRENT and item["current"])
    return {"query_id": query_identity(query), "view": view, "items": items,
            "excluded": excluded, "returned": len(items), "unknown": unknown}


def _screen(descriptor, q):
    """Return (item_or_None, stable_reason, counts_as_unknown_metadata)."""
    if not isinstance(descriptor, dict):
        return None, "INVALID_DESCRIPTOR", False

    def field(name):
        if name not in descriptor:
            _unknown("METADATA_UNKNOWN")
        return descriptor[name]

    project = field("project")
    source = field("source_id")
    version = field("source_version")
    permission = field("permission")
    status = field("status")
    timestamp = field("timestamp")
    text = field("text")
    archived = field("archived")
    digest = field("source_digest")
    memory_id = field("memory_id")
    if permission not in ("granted", "revoked"):
        return None, "PERMISSION_UNKNOWN", True
    if not (isinstance(project, str) and project and isinstance(source, str) and source
            and _hex(version, 40) and _hex(digest, 64)
            and isinstance(memory_id, str) and memory_id
            and type(timestamp) is int and isinstance(text, str)
            and type(archived) is bool
            and status in ("current", "stale", "superseded")):
        return None, "INVALID_DESCRIPTOR", True
    if project != q["project"]:
        return None, "SCOPE_MISMATCH", False
    if permission == "revoked":
        return None, "PERMISSION_REVOKED", False
    if timestamp < 0:
        return None, "METADATA_UNKNOWN", True
    if not q["time_horizon_start"] <= timestamp <= q["time_horizon_end"]:
        return None, "OUTSIDE_TIME_HORIZON", False
    archived_view = q["mode"] == MODE_ARCHIVE
    if archived_view and not q["include_archived"]:
        return None, "NOT_ARCHIVED", False
    if not archived_view and archived:
        return None, "NOT_ARCHIVED", False
    if not archived_view:
        age = q["now"] - timestamp
        if age < 0 or age > q["staleness_ttl_seconds"]:
            return None, "STALE", False
    terms = set(q["terms"])
    doc = _normalize_terms_keep_ids(text)
    hits = sum(1 for term in terms if term in doc)
    if hits == 0:
        return None, "NO_QUERY_TERM_MATCH", False
    score = (1000 if hits == len(terms) else 0) + hits
    if status == "superseded":
        reason = "SUPERSEDED_CONFLICTING_REVISION"
    elif status == "stale":
        reason = "STALE"
    elif hits == len(terms):
        reason = "LEXICAL_EXACT_MATCH"
    else:
        reason = "LEXICAL_PARTIAL_MATCH"
    # In the current answer view, stale or superseded revisions are never
    # answers; the archived historical view can still surface them explicitly.
    if reason in ("STALE", "SUPERSEDED_CONFLICTING_REVISION") and not archived_view:
        return None, reason, False
    item = {
        "memory_id": memory_id,
        "project": project,
        "source_id": source,
        "source_version": version,
        "source_digest": digest,
        "timestamp": timestamp,
        "observed_at": _iso(timestamp),
        "archived": archived,
        "current": status == "current" and not archived,
        "permission": permission,
        "text": text,
        "term_hits": hits,
        "relevance_score": score,
        "reason": reason,
    }
    return item, reason, False


def _deduplicate(kept):
    """Resolve one effective revision per (project, source_id) identity.

    Same identity + same source_version -> duplicate: best entry kept, the
    others excluded with DUPLICATE_MEMORY. Same identity + different
    source_version -> conflicting revisions: the current revision wins and the
    others are excluded with SUPERSEDED_CONFLICTING_REVISION. Every dropped
    entry is returned so its reason stays explicit.
    """
    best = {}
    dropped = []
    for item, reason in kept:
        key = (item["project"], item["source_id"])
        prev = best.get(key)
        if prev is None:
            best[key] = (item, reason)
            continue
        other = prev[0]
        if other["source_version"] != item["source_version"]:
            if other["current"] and not item["current"]:
                winner, loser = prev, (item, reason)
            elif item["current"] and not other["current"]:
                winner, loser = (item, reason), prev
            elif (item["relevance_score"], -item["timestamp"], item["memory_id"]) > \
                 (other["relevance_score"], -other["timestamp"], other["memory_id"]):
                winner, loser = (item, reason), prev
            else:
                winner, loser = prev, (item, reason)
            best[key] = (winner[0], winner[1])
            dropped.append({"reason": "SUPERSEDED_CONFLICTING_REVISION",
                            "descriptor": loser[0]})
        else:
            if (item["relevance_score"], -item["timestamp"], item["memory_id"]) > \
               (other["relevance_score"], -other["timestamp"], other["memory_id"]):
                best[key] = (item, reason)
                dropped.append({"reason": "DUPLICATE_MEMORY", "descriptor": other})
            else:
                dropped.append({"reason": "DUPLICATE_MEMORY", "descriptor": item})
    return list(best.values()), dropped
