"""Deterministic, evidence-preserving context selection for a bounded request.

The controller supplies exact accounting units, admitted source revisions and the
rights that are current *at selection time*.  A unit is opaque to this module:
it is never inferred from text and is not a measurement of model tokens.

Input schema (JSON-compatible dictionaries):

``request``
    ``request_id``, ``model``, ``admitted_models``, ``budget_units``,
    ``admitted_budget_units``, ``source_revisions`` (source -> exact revision),
    ``mandatory_citations`` and ``unresolved_contradictions``.  A contradiction
    is ``{"id": str, "citations": [citation_id, ...]}`` and is unresolved by
    definition; at least two distinct citations are required.
``evidence_items``
    Each item has ``citation_id``, ``source``, ``revision``, ``required_rights``
    (a non-empty list), ``text``, exact non-negative integer ``cost_units`` and
    optional integer ``priority`` (lower is selected first among optional items).
    An optional ``sha256`` pins the UTF-8 content and is verified when present.
``current_rights``
    An iterable of currently granted rights, or a mapping whose rights are
    granted only by the literal boolean value ``True``.  Everything else denies.

No source is fetched, no text is summarized and no generation is attempted.
Mandatory and contradictory evidence is reserved before optional evidence.  Any
hard uncertainty returns ``status=UNKNOWN`` with an empty selection; an
unresolved contradiction alone returns the preserved selection with UNKNOWN so
that a consumer cannot mistake it for a reconciled answer.

Local candidate scope only: B42 freshness and B56 synthesis are deliberately not
implemented.  Their integration, and integration with absent source adapters,
remain UNKNOWN.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
from typing import Any, Iterable, Mapping


SOURCE_REFS = (
    "PRODUCT:F04",
    "PRODUCT:F05",
    "PRODUCT:F16",
    "PRODUCT:F17",
    "PRODUCT:F28",
    "INT:INT01",
    "INT:INT02",
    "INT:INT06",
)

_REASON_PRECEDENCE = (
    "INVALID_REQUEST",
    "MODEL_NOT_ADMITTED",
    "BUDGET_NOT_ADMITTED",
    "CONFLICTING_DUPLICATE",
    "EXACT_BUDGET_ESTIMATE_ABSENT",
    "EVIDENCE_INTEGRITY_MISMATCH",
    "INVALID_EVIDENCE",
    "CRITERIA_OVERFLOW",
    "MANDATORY_EVIDENCE_UNAVAILABLE",
    "CONTRADICTION_EVIDENCE_UNAVAILABLE",
    "UNRESOLVED_CONTRADICTION",
)


def _exact_units(value: Any) -> bool:
    """Accept JSON integers only; bool is deliberately not an integer here."""

    return type(value) is int and value >= 0


def _non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _base_result(request: Mapping[str, Any] | Any) -> dict[str, Any]:
    request_id = request.get("request_id") if isinstance(request, Mapping) else None
    model = request.get("model") if isinstance(request, Mapping) else None
    budget = request.get("budget_units") if isinstance(request, Mapping) else None
    return {
        "status": "UNKNOWN",
        "reason": "INVALID_REQUEST",
        "reasons": [],
        "request_id": request_id if isinstance(request_id, str) else None,
        "model": model if isinstance(model, str) else None,
        "budget_units": budget if _exact_units(budget) else None,
        "used_units": 0,
        "remaining_units": budget if _exact_units(budget) else None,
        "selected": [],
        "exclusions": [],
        "citations": [],
        "unresolved_contradictions": [],
        "budget_unit_kind": "CONTROLLER_SUPPLIED_EXACT_UNITS",
        "generation": "NOT_PERFORMED",
        "scope": "LOCAL_CANDIDATE_ONLY",
        "integration": "UNKNOWN",
    }


def _finish(result: dict[str, Any], unknown_reasons: list[str]) -> dict[str, Any]:
    reasons = [reason for reason in _REASON_PRECEDENCE if reason in unknown_reasons]
    # Keep this fail-closed if a future reason is added without a precedence.
    reasons.extend(sorted(set(unknown_reasons) - set(reasons)))
    result["reasons"] = reasons
    result["status"] = "UNKNOWN" if reasons else "OK"
    result["reason"] = reasons[0] if reasons else None
    return result


def _exclusion(item: Any, reason: str, index: int | None = None) -> dict[str, Any]:
    excluded: dict[str, Any] = {"reason": reason}
    if isinstance(item, Mapping):
        for key in ("citation_id", "source", "revision"):
            if isinstance(item.get(key), str):
                excluded[key] = item[key]
    if index is not None:
        excluded["input_index"] = index
    return excluded


def _granted_rights(current_rights: Any) -> set[str] | None:
    if isinstance(current_rights, Mapping):
        rights = {key for key, granted in current_rights.items() if granted is True}
    elif isinstance(current_rights, (list, tuple, set, frozenset)):
        rights = set(current_rights)
    else:
        return None
    if any(not _non_empty_string(right) for right in rights):
        return None
    return rights


def _parse_contradictions(raw: Any) -> tuple[list[dict[str, Any]], bool]:
    if not isinstance(raw, list):
        return [], False
    parsed: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for contradiction in raw:
        if not isinstance(contradiction, Mapping):
            return [], False
        contradiction_id = contradiction.get("id")
        citations = contradiction.get("citations")
        if (
            not _non_empty_string(contradiction_id)
            or contradiction_id in seen_ids
            or not isinstance(citations, list)
            or len(citations) < 2
            or any(not _non_empty_string(citation) for citation in citations)
            or len(set(citations)) != len(citations)
        ):
            return [], False
        seen_ids.add(contradiction_id)
        parsed.append(deepcopy(dict(contradiction)))
    return parsed, True


def select_context(
    request: Mapping[str, Any],
    evidence_items: Iterable[Mapping[str, Any]],
    current_rights: Iterable[str] | Mapping[str, Any],
) -> dict[str, Any]:
    """Select a bounded context without discarding mandatory uncertainty.

    The function is pure: inputs are not mutated and the returned value can be
    serialized directly as JSON.  It does not grant authority to its caller.
    """

    result = _base_result(request)
    unknown: list[str] = []

    def add_unknown(reason: str) -> None:
        if reason not in unknown:
            unknown.append(reason)

    if not isinstance(request, Mapping):
        add_unknown("INVALID_REQUEST")
        return _finish(result, unknown)

    budget = request.get("budget_units")
    admitted_budget = request.get("admitted_budget_units")
    mandatory_raw = request.get("mandatory_citations")
    source_revisions = request.get("source_revisions")
    admitted_models = request.get("admitted_models")
    contradictions, contradictions_valid = _parse_contradictions(
        request.get("unresolved_contradictions")
    )
    granted = _granted_rights(current_rights)

    mandatory_valid = (
        isinstance(mandatory_raw, list)
        and all(_non_empty_string(citation) for citation in mandatory_raw)
    )
    sources_valid = (
        isinstance(source_revisions, Mapping)
        and all(
            _non_empty_string(source) and _non_empty_string(revision)
            for source, revision in source_revisions.items()
        )
    )
    models_valid = (
        isinstance(admitted_models, (list, tuple, set, frozenset))
        and all(_non_empty_string(model) for model in admitted_models)
    )
    if (
        not _non_empty_string(request.get("request_id"))
        or not _non_empty_string(request.get("model"))
        or not models_valid
        or not _exact_units(budget)
        or not _exact_units(admitted_budget)
        or not sources_valid
        or not mandatory_valid
        or not contradictions_valid
        or granted is None
        or not isinstance(evidence_items, (list, tuple))
    ):
        add_unknown("INVALID_REQUEST")
        return _finish(result, unknown)

    mandatory = list(dict.fromkeys(mandatory_raw))
    result["unresolved_contradictions"] = deepcopy(contradictions)

    if request["model"] not in admitted_models:
        add_unknown("MODEL_NOT_ADMITTED")
    if budget > admitted_budget:
        add_unknown("BUDGET_NOT_ADMITTED")
    if unknown:
        result["exclusions"] = [
            _exclusion(item, "REQUEST_NOT_ADMITTED", index)
            for index, item in enumerate(evidence_items)
        ]
        return _finish(result, unknown)

    contradiction_order = [
        citation
        for contradiction in contradictions
        for citation in contradiction["citations"]
    ]
    required_order = list(dict.fromkeys(mandatory + contradiction_order))
    required = set(required_order)
    contradiction_citations = set(contradiction_order)
    if contradictions:
        add_unknown("UNRESOLVED_CONTRADICTION")

    # Group before applying budget so duplicate copies can never be charged twice.
    groups: dict[str, list[tuple[int, Mapping[str, Any]]]] = {}
    representatives: dict[str, tuple[int, Mapping[str, Any]]] = {}
    exclusions: list[dict[str, Any]] = []
    conflicted: set[str] = set()
    for index, item in enumerate(evidence_items):
        if not isinstance(item, Mapping) or not _non_empty_string(item.get("citation_id")):
            exclusions.append(_exclusion(item, "INVALID_EVIDENCE", index))
            add_unknown("INVALID_EVIDENCE")
            continue
        citation_id = item["citation_id"]
        groups.setdefault(citation_id, []).append((index, item))

    for citation_id, copies in groups.items():
        first_index, first = copies[0]
        if any(dict(item) != dict(first) for _, item in copies[1:]):
            conflicted.add(citation_id)
            add_unknown("CONFLICTING_DUPLICATE")
            exclusions.extend(
                _exclusion(item, "CONFLICTING_DUPLICATE", index)
                for index, item in copies
            )
            continue
        representatives[citation_id] = (first_index, first)
        exclusions.extend(
            {**_exclusion(item, "DUPLICATE", index), "duplicate_of": citation_id}
            for index, item in copies[1:]
        )

    eligible: dict[str, dict[str, Any]] = {}
    input_indices: dict[str, int] = {}
    for citation_id, (index, item) in representatives.items():
        source = item.get("source")
        revision = item.get("revision")
        if not _non_empty_string(source) or not _non_empty_string(revision):
            exclusions.append(_exclusion(item, "INVALID_EVIDENCE", index))
            add_unknown("INVALID_EVIDENCE")
            continue
        pinned_revision = source_revisions.get(source)
        if pinned_revision is None:
            exclusions.append(_exclusion(item, "SOURCE_NOT_ADMITTED", index))
            continue
        if revision != pinned_revision:
            exclusions.append(_exclusion(item, "REVISION_MISMATCH", index))
            continue

        required_rights = item.get("required_rights")
        if (
            not isinstance(required_rights, list)
            or not required_rights
            or any(not _non_empty_string(right) for right in required_rights)
            or len(set(required_rights)) != len(required_rights)
        ):
            exclusions.append(_exclusion(item, "INVALID_REQUIRED_RIGHTS", index))
            add_unknown("INVALID_EVIDENCE")
            continue
        missing_rights = sorted(set(required_rights) - granted)
        if missing_rights:
            exclusions.append(
                {
                    **_exclusion(item, "CURRENT_RIGHTS_NOT_GRANTED", index),
                    "missing_rights": missing_rights,
                }
            )
            continue

        text = item.get("text")
        if not isinstance(text, str):
            exclusions.append(_exclusion(item, "INVALID_EVIDENCE", index))
            add_unknown("INVALID_EVIDENCE")
            continue
        content_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
        declared_sha256 = item.get("sha256")
        if declared_sha256 is not None and declared_sha256 != content_sha256:
            exclusions.append(_exclusion(item, "CONTENT_HASH_MISMATCH", index))
            add_unknown("EVIDENCE_INTEGRITY_MISMATCH")
            continue

        # Cost is deliberately checked after admission: an inadmissible source
        # cannot force work or turn a valid rights exclusion into another verdict.
        if not _exact_units(item.get("cost_units")):
            exclusions.append(_exclusion(item, "EXACT_UNITS_ABSENT", index))
            add_unknown("EXACT_BUDGET_ESTIMATE_ABSENT")
            continue
        priority = item.get("priority", 100)
        if type(priority) is not int:
            exclusions.append(_exclusion(item, "INVALID_PRIORITY", index))
            add_unknown("INVALID_EVIDENCE")
            continue

        normalized = deepcopy(dict(item))
        normalized["content_sha256"] = content_sha256
        eligible[citation_id] = normalized
        input_indices[citation_id] = index

    for citation_id in mandatory:
        if citation_id not in eligible:
            add_unknown("MANDATORY_EVIDENCE_UNAVAILABLE")
    for citation_id in contradiction_citations:
        if citation_id not in eligible:
            add_unknown("CONTRADICTION_EVIDENCE_UNAVAILABLE")

    required_cost = sum(
        eligible[citation_id]["cost_units"]
        for citation_id in required_order
        if citation_id in eligible
    )
    if all(citation_id in eligible for citation_id in required_order):
        if required_cost > budget:
            add_unknown("CRITERIA_OVERFLOW")

    hard_unknown = any(reason != "UNRESOLVED_CONTRADICTION" for reason in unknown)
    if hard_unknown:
        already_excluded_indices = {
            entry["input_index"]
            for entry in exclusions
            if "input_index" in entry
        }
        for citation_id, item in eligible.items():
            if input_indices[citation_id] not in already_excluded_indices:
                exclusions.append(
                    _exclusion(item, "NOT_SELECTED_UNKNOWN", input_indices[citation_id])
                )
        result["exclusions"] = exclusions
        return _finish(result, unknown)

    selected_ids: list[str] = []
    used = 0
    for citation_id in required_order:
        item = eligible[citation_id]
        selected_ids.append(citation_id)
        used += item["cost_units"]

    optional_ids = sorted(
        set(eligible) - required,
        key=lambda citation_id: (
            eligible[citation_id].get("priority", 100),
            citation_id,
        ),
    )
    for citation_id in optional_ids:
        item = eligible[citation_id]
        new_total = used + item["cost_units"]
        if new_total > budget:
            exclusions.append(
                _exclusion(item, "BUDGET_EXCEEDED_OPTIONAL", input_indices[citation_id])
            )
            continue
        selected_ids.append(citation_id)
        used = new_total

    result["selected"] = [deepcopy(eligible[citation_id]) for citation_id in selected_ids]
    result["citations"] = [
        {
            "citation_id": citation_id,
            "source": eligible[citation_id]["source"],
            "revision": eligible[citation_id]["revision"],
            "sha256": eligible[citation_id]["content_sha256"],
        }
        for citation_id in selected_ids
    ]
    result["exclusions"] = exclusions
    result["used_units"] = used
    result["remaining_units"] = budget - used
    # A contradiction is a declared UNKNOWN outcome, not a hard selection error.
    # Its complete evidence is therefore returned, with UNKNOWN retained.
    if conflicted:  # Defensive: conflicts always take the hard-unknown branch.
        raise AssertionError("conflicting duplicate reached selection")
    return _finish(result, unknown)
