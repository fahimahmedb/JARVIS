"""Synthetic employment-project planning with no external effects.

The public entry point is :func:`build_employment_project_advice`.  It accepts
only caller-supplied synthetic facts; it never looks up a person, employer,
source revision, or current date.  An opportunity is ranked only when its
source is authorized, current and explicitly verified, and every required
eligibility criterion is explicitly ``"met"``.

This is a DEV candidate for M04/M05 adaptation and M02/M06 evaluation.  It is
not a production qualification, an eligibility decision service, or a means of
contacting anyone.  Drafts are returned as local data with ``sent == False``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

SCHEMA_VERSION = "r08.employment-project-advice.v1"
_ELIGIBILITY_STATUSES = frozenset({"met", "unmet", "unknown"})
_SOURCE_ACCESS = frozenset({"granted", "denied"})
_ACTION_FOR_STATUS = {
    "SOURCE_DENIED": "record_an_authorized_source",
    "SOURCE_REVISION_CONTRADICTION": "resolve_source_revision_contradiction",
    "SOURCE_STALE": "refresh_source_revision",
    "PROVENANCE_UNVERIFIED": "verify_source_provenance",
    "CONTRADICTION": "resolve_eligibility_contradiction",
    "INELIGIBLE": "record_explicit_ineligibility",
    "ELIGIBILITY_UNKNOWN": "confirm_required_eligibility",
    "DEADLINE_PASSED": "review_past_deadline",
}


def _fields(value: Any, allowed: set[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a mapping")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError(f"{label} has unsupported fields: {', '.join(unknown)}")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{label} must be a non-empty, trimmed string")
    return value


def _string_list(value: Any, label: str) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{label} must be a sequence of strings")
    result = [_text(item, f"{label} item") for item in value]
    if len(set(result)) != len(result):
        raise ValueError(f"{label} must not contain duplicates")
    return result


def _revision(value: Any, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    return value


def _iso_date(value: Any, label: str) -> date:
    text = _text(value, label)
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO calendar date") from exc
    if parsed.isoformat() != text:
        raise ValueError(f"{label} must use YYYY-MM-DD form")
    return parsed


def _criteria(value: Any) -> tuple[list[str], list[str]]:
    criteria = _fields(value, {"required", "preferred"}, "criteria")
    required = _string_list(criteria.get("required"), "criteria.required")
    preferred = _string_list(criteria.get("preferred", []), "criteria.preferred")
    if not required:
        raise ValueError("criteria.required must contain at least one explicit criterion")
    overlap = sorted(set(required) & set(preferred))
    if overlap:
        raise ValueError(f"criteria cannot be both required and preferred: {', '.join(overlap)}")
    return required, preferred


def _source(value: Any) -> tuple[dict[str, Any], list[str]]:
    source = _fields(
        value,
        {"reference", "access", "provenance_verified", "revision", "latest_revision"},
        "opportunity.source",
    )
    normalized = {
        "reference": _text(source.get("reference"), "source.reference"),
        "access": _text(source.get("access"), "source.access"),
        "provenance_verified": source.get("provenance_verified"),
        "revision": _revision(source.get("revision"), "source.revision"),
        "latest_revision": _revision(source.get("latest_revision"), "source.latest_revision"),
    }
    if normalized["access"] not in _SOURCE_ACCESS:
        raise ValueError("source.access must be 'granted' or 'denied'")
    if type(normalized["provenance_verified"]) is not bool:
        raise ValueError("source.provenance_verified must be a boolean")

    issues: list[str] = []
    if normalized["access"] == "denied":
        issues.append("SOURCE_DENIED")
    if normalized["revision"] > normalized["latest_revision"]:
        issues.append("SOURCE_REVISION_CONTRADICTION")
    elif normalized["revision"] < normalized["latest_revision"]:
        issues.append("SOURCE_STALE")
    if not normalized["provenance_verified"]:
        issues.append("PROVENANCE_UNVERIFIED")
    return normalized, issues


def _facts(
    value: Any, declared_criteria: list[str]
) -> tuple[dict[str, set[str]], list[dict[str, Any]]]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError("opportunity.eligibility must be a sequence of fact mappings")
    observed: dict[str, set[str]] = {criterion: set() for criterion in declared_criteria}
    for index, item in enumerate(value):
        fact = _fields(item, {"criterion", "status"}, f"opportunity.eligibility[{index}]")
        criterion = _text(fact.get("criterion"), "eligibility.criterion")
        status = _text(fact.get("status"), "eligibility.status")
        if criterion not in declared_criteria:
            raise ValueError(f"eligibility criterion is not declared: {criterion}")
        if status not in _ELIGIBILITY_STATUSES:
            raise ValueError("eligibility.status must be 'met', 'unmet', or 'unknown'")
        observed[criterion].add(status)

    contradictions = [
        {"criterion": criterion, "observed_statuses": sorted(observed[criterion])}
        for criterion in declared_criteria
        if len(observed[criterion]) > 1
    ]
    return observed, contradictions


def _next_action(record: Mapping[str, Any]) -> dict[str, Any]:
    status = str(record["status"])
    action = {
        "action": _ACTION_FOR_STATUS[status],
        "opportunity_id": record["opportunity_id"],
        "status": "PROPOSED_ONLY",
        "external_effect": "NONE",
    }
    if record["missing_facts"]:
        action["facts_to_establish"] = list(record["missing_facts"])
    if record["contradictions"]:
        action["contradictions"] = list(record["contradictions"])
    if record["source_issues"]:
        action["source_issues"] = list(record["source_issues"])
    return action


def _draft(record: Mapping[str, Any], required: list[str], preferred: list[str]) -> dict[str, Any]:
    resolved = record["_resolved_facts"]
    claims = [
        {"criterion": criterion, "status": "met"}
        for criterion in required + preferred
        if resolved.get(criterion) == "met"
    ]
    do_not_claim = [
        {"criterion": criterion, "status": resolved.get(criterion, "missing")}
        for criterion in required + preferred
        if resolved.get(criterion) != "met"
    ]
    matched_preferences = [claim["criterion"] for claim in claims if claim["criterion"] in preferred]
    required_text = ", ".join(required)
    preference_text = ", ".join(matched_preferences) if matched_preferences else "none claimed"
    missing_text = ", ".join(record["missing_facts"]) if record["missing_facts"] else "none"
    text = (
        f"Local synthetic motivation draft for {record['title']}.\n"
        f"Explicitly met required criteria: {required_text}.\n"
        f"Explicitly matched preferences: {preference_text}.\n"
        f"Unconfirmed facts not claimed: {missing_text}.\n"
        "Review locally before any separate, explicitly authorized use. "
        "This draft has not been sent or submitted."
    )
    return {
        "opportunity_id": record["opportunity_id"],
        "document_type": "motivation_note",
        "status": "DRAFT_ONLY",
        "claims": claims,
        "do_not_claim": do_not_claim,
        "text": text,
        "sent": False,
        "submission_status": "NOT_ATTEMPTED",
        "external_communication": "NONE",
    }


def build_employment_project_advice(
    *,
    as_of: str,
    criteria: Mapping[str, Sequence[str]],
    opportunities: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return deterministic ranking, local next actions, and unsent drafts.

    ``criteria`` has ``required`` and optional ``preferred`` lists.  Every
    opportunity has ``id``, ``title``, ``deadline``, ``source`` and
    ``eligibility``.  Eligibility is a list of ``{"criterion", "status"}``
    facts, where status is exactly ``met``, ``unmet`` or ``unknown``.  Missing
    facts remain unknown.  Contradictory facts are disclosed and block ranking.

    A source contains a synthetic ``reference``, ``access`` (granted/denied),
    explicit boolean ``provenance_verified``, and caller-supplied ``revision``
    and ``latest_revision`` integers.  A revision mismatch blocks ranking; no
    freshness or provenance is inferred by this function.

    Only explicitly matched preferences affect score.  Ranking is descending
    score, then ascending deadline, then opportunity id.  Proposed actions use
    deadline order so a higher-scoring later deadline cannot hide an earlier
    one.  No input is mutated and the result is JSON serializable.
    """

    today = _iso_date(as_of, "as_of")
    required, preferred = _criteria(criteria)
    declared = required + preferred
    if isinstance(opportunities, (str, bytes)) or not isinstance(opportunities, Sequence):
        raise ValueError("opportunities must be a sequence")

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(opportunities):
        opportunity = _fields(
            item,
            {"id", "title", "deadline", "source", "eligibility"},
            f"opportunities[{index}]",
        )
        opportunity_id = _text(opportunity.get("id"), "opportunity.id")
        if opportunity_id in seen_ids:
            raise ValueError(f"duplicate opportunity id: {opportunity_id}")
        seen_ids.add(opportunity_id)
        title = _text(opportunity.get("title"), "opportunity.title")
        deadline = _iso_date(opportunity.get("deadline"), "opportunity.deadline")
        source, source_issues = _source(opportunity.get("source"))
        observed, contradictions = _facts(opportunity.get("eligibility"), declared)

        source_usable = not source_issues
        facts_usable = source_usable and not contradictions
        resolved = {
            criterion: next(iter(statuses))
            for criterion, statuses in observed.items()
            if len(statuses) == 1
        } if facts_usable else {}
        missing_facts = [
            criterion
            for criterion in declared
            if resolved.get(criterion, "unknown") == "unknown"
        ]
        missing_required = [criterion for criterion in required if criterion in missing_facts]
        unmet_required = [
            criterion for criterion in required if resolved.get(criterion) == "unmet"
        ]
        matched_preferences = [
            criterion for criterion in preferred if resolved.get(criterion) == "met"
        ]

        eligibility = "UNDETERMINED"
        if facts_usable:
            if unmet_required:
                eligibility = "INELIGIBLE"
            elif not missing_required:
                eligibility = "ELIGIBLE"

        status: str | None = None
        if source_issues:
            status = source_issues[0]
        elif contradictions:
            status = "CONTRADICTION"
        elif unmet_required:
            status = "INELIGIBLE"
        elif missing_required:
            status = "ELIGIBILITY_UNKNOWN"
        elif deadline < today:
            status = "DEADLINE_PASSED"

        rankable = status is None
        records.append({
            "opportunity_id": opportunity_id,
            "title": title,
            "deadline": deadline.isoformat(),
            "status": status or "RANKED",
            "eligibility": eligibility,
            "source": source,
            "source_issues": source_issues,
            "contradictions": contradictions,
            "missing_facts": missing_facts,
            "missing_required_facts": missing_required,
            "unmet_required_facts": unmet_required,
            "matched_preferences": matched_preferences,
            "explicit_preference_score": len(matched_preferences) if rankable else None,
            "rank": None,
            "competing_opportunity_ids": [],
            "_deadline": deadline,
            "_resolved_facts": resolved,
            "_rankable": rankable,
        })

    ranked = sorted(
        (record for record in records if record["_rankable"]),
        key=lambda record: (
            -len(record["matched_preferences"]),
            record["_deadline"],
            record["opportunity_id"],
        ),
    )
    for rank, record in enumerate(ranked, start=1):
        record["rank"] = rank

    by_deadline: dict[str, list[str]] = {}
    for record in ranked:
        by_deadline.setdefault(record["deadline"], []).append(record["opportunity_id"])
    deadline_conflicts = [
        {"deadline": deadline, "opportunity_ids": sorted(ids)}
        for deadline, ids in sorted(by_deadline.items())
        if len(ids) > 1
    ]
    competitors = {
        conflict["deadline"]: conflict["opportunity_ids"]
        for conflict in deadline_conflicts
    }
    for record in ranked:
        ids = competitors.get(record["deadline"], [])
        record["competing_opportunity_ids"] = [
            opportunity_id for opportunity_id in ids if opportunity_id != record["opportunity_id"]
        ]

    next_actions: list[dict[str, Any]] = [
        {
            "action": "arbitrate_competing_deadlines",
            "deadline": conflict["deadline"],
            "opportunity_ids": conflict["opportunity_ids"],
            "reason": "Capacity is unknown; compare the explicitly ranked alternatives locally.",
            "status": "PROPOSED_ONLY",
            "external_effect": "NONE",
        }
        for conflict in deadline_conflicts
    ]
    for record in sorted(ranked, key=lambda item: (item["_deadline"], item["rank"])):
        next_actions.append({
            "action": "review_local_draft",
            "opportunity_id": record["opportunity_id"],
            "deadline": record["deadline"],
            "status": "PROPOSED_ONLY",
            "external_effect": "NONE",
        })
    for record in sorted(
        (item for item in records if not item["_rankable"]),
        key=lambda item: item["opportunity_id"],
    ):
        next_actions.append(_next_action(record))

    drafts = [_draft(record, required, preferred) for record in ranked]
    public_records = []
    for record in sorted(records, key=lambda item: item["opportunity_id"]):
        public_records.append({
            key: value for key, value in record.items() if not key.startswith("_")
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "domain": "synthetic_employment_project",
        "as_of": today.isoformat(),
        "decision_scope": "ADVICE_AND_LOCAL_DRAFT_ONLY",
        "qualification": "DEV_CANDIDATE_ONLY",
        "ranking": [
            {
                "rank": record["rank"],
                "opportunity_id": record["opportunity_id"],
                "deadline": record["deadline"],
                "explicit_preference_score": record["explicit_preference_score"],
            }
            for record in ranked
        ],
        "deadline_conflicts": deadline_conflicts,
        "opportunities": public_records,
        "missing_facts": [
            {"opportunity_id": record["opportunity_id"], "criteria": record["missing_facts"]}
            for record in public_records
            if record["missing_facts"]
        ],
        "next_actions": next_actions,
        "drafts": drafts,
        "external_effects": {
            "network_calls": 0,
            "messages_sent": 0,
            "applications_submitted": 0,
            "drafts_sent": False,
        },
    }


__all__ = ["SCHEMA_VERSION", "build_employment_project_advice"]
