"""JSON roundtrip adapter: model proposal JSON -> typed decision candidate.

Contract (reuse of ``jarvis.model.validate_proposal``): the engine's choice is
exactly ``{"decision","task_id"}``; an explanation is *presentation*, never part
of the choice.  This adapter parses a synthetic proposal response, separates
the explanatory text from the choice, validates the choice with the actual
versioned ``validate_proposal`` (catalog admission included), and re-encodes the
result canonically so an exact validate_proposal response roundtrips
byte-for-byte when it carries no explanation.

Failures raise :class:`jarvis.core.Refusal`:
- ``ROUNDTRIP_UNEXPECTED_TYPE``        payload or field of an unexpected type
- ``ROUNDTRIP_UNEXPECTED_FIELD``       keys outside decision/task_id/explanation
- ``ROUNDTRIP_EXPLANATION_ONLY``       text without a ``decision`` choice field
- ``ROUNDTRIP_INVALID_CHOICE``         constructor invariant violated
- ``ROUNDTRIP_EXPLANATION_TOO_LONG``   unbounded explanatory text
- propagated: ``INVALID_JSON``, ``DUPLICATE_JSON_KEY``, ``NONFINITE_JSON``,
  ``INVALID_PROPOSAL_FIELDS``, ``PROPOSAL_OUTSIDE_CATALOG`` (unknown reference),
  ``CANDIDATE_LIMIT``, ``INVALID_CANDIDATE``.

This module is pure and local: it never submits the choice to an executor,
backend, endpoint or shell.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from jarvis.core import Refusal
from jarvis.model import candidates_checked, strict_json, validate_proposal

MAX_EXPLANATION = 4096
CHOICE_KEYS = ("decision", "task_id")
ALLOWED_KEYS = frozenset(("decision", "task_id", "explanation"))
DECISIONS = frozenset(("SELECT", "PARK"))


@dataclass(frozen=True)
class DecisionCandidate:
    """Choice separated from explanatory text; immutable once validated."""

    decision: str
    task_id: str | None
    explanation: str = ""

    def __post_init__(self) -> None:
        if type(self.decision) is not str or self.decision not in DECISIONS:
            raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
        if self.decision == "PARK":
            if self.task_id is not None:
                raise Refusal("ROUNDTRIP_INVALID_CHOICE")
        elif type(self.task_id) is not str or not self.task_id:
            raise Refusal("ROUNDTRIP_INVALID_CHOICE")
        if (
            type(self.explanation) is not str
            or len(self.explanation) > MAX_EXPLANATION
        ):
            raise Refusal("ROUNDTRIP_EXPLANATION_TOO_LONG")

    @property
    def choice(self) -> dict:
        """Exact input shape accepted by ``jarvis.model.validate_proposal``."""
        return {"decision": self.decision, "task_id": self.task_id}


def decision_from_json(payload, candidates) -> DecisionCandidate:
    """Decode JSON (str/bytes) or a dict into a validated typed candidate.

    The choice half is validated by the real ``validate_proposal``; the
    explanation half is bounded text that never reaches catalog validation.
    """
    if isinstance(payload, str) or isinstance(payload, (bytes, bytearray)):
        value = strict_json(payload)
    elif isinstance(payload, dict):
        value = payload
    else:
        raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
    if not isinstance(value, dict):
        # Valid JSON that is not an object: array, string, number, null.
        raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
    if "decision" not in value:
        raise Refusal("ROUNDTRIP_EXPLANATION_ONLY")
    unknown = set(value) - ALLOWED_KEYS
    if unknown:
        raise Refusal("ROUNDTRIP_UNEXPECTED_FIELD")
    decision = value["decision"]
    if decision is not None and type(decision) is not str:
        raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
    if "task_id" in value:
        task_id = value["task_id"]
        if task_id is not None and type(task_id) is not str:
            raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
    explanation = value.get("explanation", "")
    if type(explanation) is not str:
        raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
    if len(explanation) > MAX_EXPLANATION:
        raise Refusal("ROUNDTRIP_EXPLANATION_TOO_LONG")
    choice = {key: value[key] for key in CHOICE_KEYS if key in value}
    # Reuse the versioned contract: catalog admission + exact proposal shape.
    validated = validate_proposal(choice, candidates)
    return DecisionCandidate(
        validated["decision"], validated["task_id"], explanation
    )


def decision_to_json(candidate: DecisionCandidate) -> str:
    """Canonical encoding: exact choice keys, explanation appended only if any."""
    if not isinstance(candidate, DecisionCandidate):
        raise Refusal("ROUNDTRIP_UNEXPECTED_TYPE")
    value = {"decision": candidate.decision, "task_id": candidate.task_id}
    if candidate.explanation:
        value["explanation"] = candidate.explanation
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


__all__ = [
    "ALLOWED_KEYS",
    "CHOICE_KEYS",
    "DECISIONS",
    "DecisionCandidate",
    "MAX_EXPLANATION",
    "candidates_checked",
    "decision_from_json",
    "decision_to_json",
    "validate_proposal",
]
