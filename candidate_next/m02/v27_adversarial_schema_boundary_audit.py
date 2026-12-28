"""Adversarial schema-boundary audit for intent and freshness inputs (V27 M02).

This module sits in front of two already-shipped strict components and adds
the adversarial layer around them:

* ``structured_intent_schema.validate_structured_intent`` for intent
  proposals and their grant/authority envelope;
* ``source_freshness.judge_source_freshness`` for source-evidence freshness.

It performs three pure, deterministic jobs:

* transport: strict JSON decoding that rejects duplicate keys, non-finite
  constants and non-object roots instead of silently keeping the last value
  or coercing tokens;
* boundary: bounded depth, container sizes, string lengths and integer
  ranges over the raw payload.  Anything violating the boundary is reported
  with its own code and is never handed to the validator, so malformed or
  out-of-range input cannot be coerced into a valid intent;
* freshness classification: per requested identity, the audit distinguishes
  current, stale, missing, conflicting and inaccessible evidence by isolating
  the authoritative judge per identity (its grouping is exact per identity).
  Nothing that is not explicitly current is admissible, and no parameter can
  waive or default a stale or conflicting verdict away.

``ArgumentLineage`` records each audited verdict with its rejection reasons
verbatim so a later audit replay reads the same reasons that were produced
when the rejection happened; records are detached copies and never mutate.

No I/O, no network, no model, no wall clock, no secrets.  Every result keeps
the execution boundary explicit: ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted is False``.  Scope: local DEV candidate component for
M02; not a product or model qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

_SIBLING_MODULES = ("source_freshness", "structured_intent_schema")


def _sibling_layout_importable() -> bool:
    """True when both reference modules resolve as plain sibling names here.

    ``unittest`` from the repository root puts the repo root on ``sys.path``
    too, so the package path is importable as well.  Siblings must win:
    importing the references twice under different names would create two
    ``SourceRef`` classes and make the judge reject valid sibling instances.
    """

    import importlib.util

    for name in _SIBLING_MODULES:
        try:
            spec = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            return False
        if spec is None or not spec.origin:
            return False
        from os.path import dirname, realpath

        if dirname(realpath(spec.origin)) != dirname(realpath(__file__)):
            return False
    return True


if _sibling_layout_importable():  # sibling layout (test discovery, direct runs)
    from source_freshness import (
        CONFLICTING as _SRC_CONFLICTING,
        CURRENT as _SRC_CURRENT,
        INACCESSIBLE as _SRC_INACCESSIBLE,
        STALE as _SRC_STALE,
        SourceRef,
        judge_source_freshness,
    )
    from structured_intent_schema import (
        ValidationResult as _SchemaValidationResult,
        validate_structured_intent as _validate_structured_intent,
    )
else:  # repository-root import (package layout)
    from candidate_next.m02.source_freshness import (
        CONFLICTING as _SRC_CONFLICTING,
        CURRENT as _SRC_CURRENT,
        INACCESSIBLE as _SRC_INACCESSIBLE,
        STALE as _SRC_STALE,
        SourceRef,
        judge_source_freshness,
    )
    from candidate_next.m02.structured_intent_schema import (
        ValidationResult as _SchemaValidationResult,
        validate_structured_intent as _validate_structured_intent,
    )

BOUNDARY_VERSION = "jarvis.adversarial-schema-boundary.v1"

MAX_DEPTH = 8
MAX_CONTAINER_ITEMS = 128
MAX_STRING_LENGTH = 2048
INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1
MAX_IDENTITY_LENGTH = 128

NOT_EXECUTED = "NOT_EXECUTED"

CURRENT = _SRC_CURRENT
STALE = _SRC_STALE
CONFLICTING = _SRC_CONFLICTING
INACCESSIBLE = _SRC_INACCESSIBLE
MISSING = "missing"

LINEAGE_STAGES = ("INTENT", "FRESHNESS")
ACCEPTED_VERDICT = "ACCEPTED"
REJECTED_VERDICT = "REJECTED"


class BoundaryFinding:
    """One stable, machine-readable boundary/audit observation."""

    __slots__ = ("stage", "code", "path", "message")

    def __init__(self, stage: str, code: str, path: str, message: str) -> None:
        self.stage = stage
        self.code = code
        self.path = path
        self.message = message

    def as_dict(self) -> Dict[str, str]:
        return {
            "stage": self.stage,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }

    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        return f"BoundaryFinding({self.code!r}, {self.path!r})"


class _StrictReject(Exception):
    """Internal signal that the strict JSON reader refused a token."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def parse_strict_json(text: Any) -> Tuple[Any, Tuple[BoundaryFinding, ...]]:
    """Decode JSON text without coercion: no duplicate keys, no NaN/Infinity.

    Returns ``(value, findings)``; findings is non-empty exactly when the
    text is refused, in which case value is ``None``.
    """

    if type(text) is not str:
        return None, (
            _finding("TRANSPORT", "MALFORMED_JSON", "$", "Input text must be a str."),
        )

    def _pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
        seen: set = set()
        for key, _ in pairs:
            if key in seen:
                raise _StrictReject(
                    "AMBIGUOUS_DUPLICATE_KEY", f"Duplicate object key {key!r}."
                )
            seen.add(key)
        return dict(pairs)

    def _constant(name: str) -> Any:
        raise _StrictReject(
            "NON_FINITE_CONSTANT", f"JSON constant {name!r} is refused."
        )

    def _float(raw: str) -> float:
        value = float(raw)
        if not math.isfinite(value):
            raise _StrictReject(
                "NON_FINITE_NUMBER", f"Numeric literal {raw!r} is not finite."
            )
        return value

    try:
        value = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_constant=_constant,
            parse_float=_float,
        )
    except _StrictReject as exc:
        return None, (_finding("TRANSPORT", exc.code, "$", exc.detail),)
    except RecursionError:
        return None, (
            _finding(
                "TRANSPORT",
                "DEPTH_OUT_OF_RANGE",
                "$",
                "JSON nesting exceeds the parser's safe limit.",
            ),
        )
    except ValueError:
        return None, (
            _finding("TRANSPORT", "MALFORMED_JSON", "$", "Text is not valid JSON."),
        )
    return value, ()


def _finding(stage: str, code: str, path: str, message: str) -> BoundaryFinding:
    return BoundaryFinding(stage, code, path, message)


def _preflight(value: Any, path: str, depth: int) -> List[BoundaryFinding]:
    """Walk the decoded payload; every violation is a finding, never a fix."""

    if depth > MAX_DEPTH:
        return [
            _finding(
                "BOUNDARY",
                "DEPTH_OUT_OF_RANGE",
                path,
                f"Nesting exceeds the maximum depth of {MAX_DEPTH}.",
            )
        ]
    if type(value) is str:
        if len(value) > MAX_STRING_LENGTH:
            return [
                _finding(
                    "BOUNDARY",
                    "STRING_OUT_OF_RANGE",
                    path,
                    f"String exceeds the maximum length of {MAX_STRING_LENGTH}.",
                )
            ]
        return []
    if value is None or type(value) is bool:
        return []
    if type(value) is int:
        if not INT64_MIN <= value <= INT64_MAX:
            return [
                _finding(
                    "BOUNDARY",
                    "INTEGER_OUT_OF_RANGE",
                    path,
                    "Integer is outside the signed 64-bit boundary.",
                )
            ]
        return []
    if type(value) is float:
        if not math.isfinite(value):
            return [
                _finding(
                    "BOUNDARY",
                    "NON_FINITE_NUMBER",
                    path,
                    "Non-finite numbers are refused, not clamped.",
                )
            ]
        return []
    if type(value) is list:
        if len(value) > MAX_CONTAINER_ITEMS:
            return [
                _finding(
                    "BOUNDARY",
                    "CONTAINER_OUT_OF_RANGE",
                    path,
                    f"Array exceeds the maximum of {MAX_CONTAINER_ITEMS} items.",
                )
            ]
        findings: List[BoundaryFinding] = []
        for index, item in enumerate(value):
            findings.extend(_preflight(item, f"{path}[{index}]", depth + 1))
        return findings
    if type(value) is dict:
        findings = []
        if len(value) > MAX_CONTAINER_ITEMS:
            return [
                _finding(
                    "BOUNDARY",
                    "CONTAINER_OUT_OF_RANGE",
                    path,
                    f"Object exceeds the maximum of {MAX_CONTAINER_ITEMS} keys.",
                )
            ]
        for key, item in value.items():
            if type(key) is not str:
                findings.append(
                    _finding(
                        "BOUNDARY",
                        "NON_STRING_KEY",
                        path,
                        "Object keys must be strings; ambiguous keys are not coerced.",
                    )
                )
                continue
            findings.extend(_preflight(item, f"{path}.{key}", depth + 1))
        return findings
    return [
        _finding(
            "BOUNDARY",
            "UNSUPPORTED_VALUE_TYPE",
            path,
            f"Value of type {type(value).__name__} is outside the JSON boundary.",
        )
    ]


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _ambiguity_findings(proposal: Any) -> List[BoundaryFinding]:
    """Same claim under two identities, or two claims under one id."""

    if type(proposal) is not dict or type(proposal.get("intents")) is not list:
        return []
    findings: List[BoundaryFinding] = []

    claims_by_id: Dict[str, List[Tuple[int, str]]] = {}
    ids_by_identity: Dict[Tuple[str, str, str, str], List[Tuple[int, str]]] = {}
    for index, intent in enumerate(proposal["intents"]):
        if type(intent) is not dict:
            continue
        path = f"$.intents[{index}]"
        intent_id = intent.get("intent_id")
        identity_parts = tuple(
            intent.get(name) for name in ("intent", "source", "revision", "right")
        )
        if type(intent_id) is str and intent_id:
            claims_by_id.setdefault(intent_id, []).append((index, _canonical(intent)))
        if all(type(part) is str and part for part in identity_parts):
            ids_by_identity.setdefault(identity_parts, []).append(
                (index, intent_id if type(intent_id) is str else "")
            )

    for intent_id, claims in sorted(claims_by_id.items()):
        if len({payload for _, payload in claims}) > 1:
            indexes = ", ".join(str(index) for index, _ in claims)
            findings.append(
                _finding(
                    "BOUNDARY",
                    "AMBIGUOUS_DUPLICATE_INTENT_CLAIM",
                    f"$.intents[{claims[-1][0]}]",
                    f"intent_id {intent_id!r} appears on intent {indexes} with "
                    "different payloads; the contradiction is not resolved.",
                )
            )
    for identity, entries in sorted(ids_by_identity.items()):
        if len({intent_id for _, intent_id in entries}) > 1:
            indexes = ", ".join(str(index) for index, _ in entries)
            findings.append(
                _finding(
                    "BOUNDARY",
                    "AMBIGUOUS_INTENT_IDENTITY",
                    f"$.intents[{entries[-1][0]}]",
                    "Identity " + "/".join(identity) + " is claimed by intents "
                    f"{indexes} under different intent_ids.",
                )
            )
    return findings


@dataclass(frozen=True)
class IntentBoundaryResult:
    """Verdict of the adversarial intent boundary; inputs stay untouched."""

    stage: str
    findings: Tuple[BoundaryFinding, ...]
    intent_count: int
    original_receipt: Any = None

    @property
    def accepted(self) -> bool:
        return self.stage == "SUPPORTED" and not self.findings

    @property
    def verdict(self) -> str:
        return ACCEPTED_VERDICT if self.accepted else REJECTED_VERDICT

    @property
    def reason_codes(self) -> Tuple[str, ...]:
        return tuple(finding.code for finding in self.findings)

    @property
    def conceptual_only(self) -> bool:
        return True

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def lineage_reasons(self) -> Tuple[Dict[str, str], ...]:
        return tuple(finding.as_dict() for finding in self.findings)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "boundary_version": BOUNDARY_VERSION,
            "accepted": self.accepted,
            "verdict": self.verdict,
            "stage": self.stage,
            "conceptual_only": self.conceptual_only,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "intent_count": self.intent_count,
            "findings": [finding.as_dict() for finding in self.findings],
            "original_receipt": deepcopy(self.original_receipt),
        }


def _raw_intent_count(value: Any) -> int:
    if type(value) is dict and type(value.get("intents")) is list:
        return len(value["intents"])
    return 0


def audit_intent_input(raw: Any, envelope: Any) -> IntentBoundaryResult:
    """Audit one raw intent submission without repairing or coercing it.

    ``raw`` may be strict-JSON text or an already decoded JSON-like object.
    Transport or boundary failure stops before validation: the payload is
    never partially normalized so that the validator could accept it.
    """

    if type(raw) is str:
        value, findings = parse_strict_json(raw)
        if findings:
            return IntentBoundaryResult("TRANSPORT", findings, 0, None)
    else:
        value = raw

    boundary_findings = _preflight(value, "$", 1)
    if boundary_findings:
        return IntentBoundaryResult("BOUNDARY", tuple(boundary_findings), 0, None)

    ambiguous = _ambiguity_findings(value)
    if ambiguous:
        return IntentBoundaryResult(
            "BOUNDARY", tuple(ambiguous), _raw_intent_count(value), None
        )

    result: _SchemaValidationResult = _validate_structured_intent(value, envelope)
    findings = tuple(
        _finding("VALIDATOR", error.code, error.path, error.message)
        for error in result.errors
    )
    if findings:
        return IntentBoundaryResult(
            "VALIDATOR", findings, result.intent_count, result.original_receipt
        )
    return IntentBoundaryResult(
        "SUPPORTED", (), result.intent_count, result.original_receipt
    )


@dataclass(frozen=True)
class FreshnessStatus:
    """Per-identity freshness classification with its preserved reason."""

    identity: str
    status: str
    reason: str

    def as_dict(self) -> Dict[str, str]:
        return {"identity": self.identity, "status": self.status, "reason": self.reason}


@dataclass(frozen=True)
class FreshnessBoundaryResult:
    """Classification of requested identities; only current is admissible."""

    statuses: Tuple[FreshnessStatus, ...]
    findings: Tuple[BoundaryFinding, ...]
    reference_time: Optional[str]

    @property
    def verdict(self) -> str:
        return ACCEPTED_VERDICT if self.fully_admissible else REJECTED_VERDICT

    @property
    def fully_admissible(self) -> bool:
        if self.findings:
            return False
        return bool(self.statuses) and all(
            status.status == CURRENT for status in self.statuses
        )

    @property
    def admissible_identities(self) -> Tuple[str, ...]:
        if self.findings:
            return ()
        return tuple(
            status.identity for status in self.statuses if status.status == CURRENT
        )

    @property
    def status_by_identity(self) -> Dict[str, str]:
        return {status.identity: status.status for status in self.statuses}

    @property
    def reason_codes(self) -> Tuple[str, ...]:
        codes = [status.reason for status in self.statuses if status.status != CURRENT]
        codes.extend(finding.code for finding in self.findings)
        return tuple(codes)

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def lineage_reasons(self) -> Tuple[Dict[str, str], ...]:
        records = [status.as_dict() for status in self.statuses if status.status != CURRENT]
        records.extend(finding.as_dict() for finding in self.findings)
        return tuple(records)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "boundary_version": BOUNDARY_VERSION,
            "verdict": self.verdict,
            "fully_admissible": self.fully_admissible,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "reference_time": self.reference_time,
            "statuses": [status.as_dict() for status in self.statuses],
            "admissible_identities": list(self.admissible_identities),
            "findings": [finding.as_dict() for finding in self.findings],
        }


def _check_requested(requested: Iterable[Any]) -> List[BoundaryFinding]:
    findings: List[BoundaryFinding] = []
    seen: set = set()
    for index, identity in enumerate(requested):
        path = f"requested[{index}]"
        if (
            type(identity) is not str
            or not identity
            or len(identity) > MAX_IDENTITY_LENGTH
            or identity != identity.strip()
        ):
            findings.append(
                _finding(
                    "BOUNDARY",
                    "INVALID_IDENTITY",
                    path,
                    "Requested identity must be a non-empty trimmed string.",
                )
            )
            continue
        if identity in seen:
            findings.append(
                _finding(
                    "BOUNDARY",
                    "DUPLICATE_REQUESTED_IDENTITY",
                    path,
                    f"Identity {identity!r} is requested more than once.",
                )
            )
            continue
        seen.add(identity)
    if not seen and not findings:
        findings.append(
            _finding(
                "BOUNDARY",
                "EMPTY_REQUEST",
                "requested",
                "At least one identity must be requested for an admission verdict.",
            )
        )
    return findings


def _classify_identity(
    identity: str,
    sources: Iterable[SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> FreshnessStatus:
    if identity not in current_versions:
        return FreshnessStatus(identity, MISSING, "REGISTRY_IDENTITY_UNKNOWN")
    own_sources = [ref for ref in sources if ref.identity == identity]
    if not own_sources:
        return FreshnessStatus(identity, MISSING, "SOURCE_NOT_PROVIDED")
    judgment = judge_source_freshness(
        own_sources,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    if judgment.references:
        return FreshnessStatus(identity, CURRENT, "CURRENT_EVIDENCE")
    rejection = judgment.rejections[0] if judgment.rejections else None
    if rejection is None:  # pragma: no cover - defensive, judge always rejects
        return FreshnessStatus(identity, CONFLICTING, "UNCLASSIFIED_REJECTION")
    return FreshnessStatus(identity, rejection.status, rejection.reason)


def audit_freshness_input(
    sources: Iterable[SourceRef],
    *,
    requested_identities: Iterable[str],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> FreshnessBoundaryResult:
    """Classify each requested identity as current/stale/missing/conflicting.

    There is deliberately no waiver, default TTL, or "accept last known"
    option: the verdict comes from the authoritative judge per identity, and
    a missing reference time stays conflicting rather than assuming a clock.
    Malformed registry/ACL mappings raise, exactly as the judge does.
    """

    requested = list(requested_identities)
    findings = _check_requested(requested)
    if not isinstance(current_versions, Mapping) or not isinstance(current_acl, Mapping):
        raise TypeError("current_versions and current_acl must be mappings")
    refs = list(sources)

    unique = [identity for identity in dict.fromkeys(requested) if
              type(identity) is str and identity and identity == identity.strip()]

    # Bound and authoritative full pass first: oversize or mixed inputs fail
    # exactly like the judge, before any per-identity classification.
    reference_judgment = judge_source_freshness(
        refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )

    statuses = tuple(
        _classify_identity(
            identity, refs, current_versions, current_acl, reference_time
        )
        for identity in sorted(unique)
    )
    return FreshnessBoundaryResult(
        statuses=statuses,
        findings=tuple(findings),
        reference_time=reference_judgment.reference_time,
    )


def _digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _canonical_records(records: Tuple[Dict[str, str], ...]) -> Tuple[Tuple[Tuple[str, str], ...], ...]:
    return tuple(
        tuple(sorted(record.items(), key=lambda item: item[0])) for record in records
    )


@dataclass(frozen=True)
class LineageEntry:
    """One immutable lineage record preserving rejection reasons verbatim."""

    entry_id: str
    stage: str
    verdict: str
    parent_entry_id: Optional[str]
    reason_records: Tuple[Tuple[Tuple[str, str], ...], ...]
    digest: str

    def reasons(self) -> Tuple[Dict[str, str], ...]:
        return tuple(dict(record) for record in self.reason_records)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "stage": self.stage,
            "verdict": self.verdict,
            "parent_entry_id": self.parent_entry_id,
            "reason_records": [dict(record) for record in self.reason_records],
            "digest": self.digest,
        }


class ArgumentLineage:
    """Append-only recorder so audit replay reads the original reasons.

    A record captures the audited verdict and its full reason detail as a
    detached copy at record time.  ``replay`` returns an equal entry from the
    stored detail; later records never rewrite or re-interpret earlier ones.
    """

    def __init__(self) -> None:
        self._entries: Dict[str, LineageEntry] = {}
        self._order: List[str] = []

    def __len__(self) -> int:
        return len(self._entries)

    def record(
        self,
        stage: str,
        result: Any,
        parent_entry_id: Optional[str] = None,
    ) -> LineageEntry:
        if stage not in LINEAGE_STAGES:
            raise ValueError(f"stage must be one of {LINEAGE_STAGES}")
        if parent_entry_id is not None and parent_entry_id not in self._entries:
            raise KeyError(f"unknown parent entry {parent_entry_id!r}")
        if not hasattr(result, "verdict") or not hasattr(result, "lineage_reasons"):
            raise TypeError("result must expose verdict and lineage_reasons()")

        verdict = result.verdict
        if verdict not in (ACCEPTED_VERDICT, REJECTED_VERDICT):
            raise ValueError("result verdict is not auditable")

        records = _canonical_records(
            tuple(deepcopy(record) for record in result.lineage_reasons())
        )
        parent_digest = (
            None if parent_entry_id is None else self._entries[parent_entry_id].digest
        )
        entry_id = f"L{len(self._entries) + 1:03d}"
        digest = _digest(
            _canonical(
                {
                    "stage": stage,
                    "verdict": verdict,
                    "parent_digest": parent_digest,
                    "reason_records": [[list(r) for r in records]],
                }
            )
        )
        entry = LineageEntry(
            entry_id=entry_id,
            stage=stage,
            verdict=verdict,
            parent_entry_id=parent_entry_id,
            reason_records=records,
            digest=digest,
        )
        self._entries[entry_id] = entry
        self._order.append(entry_id)
        return entry

    def entry(self, entry_id: str) -> LineageEntry:
        if entry_id not in self._entries:
            raise KeyError(f"unknown lineage entry {entry_id!r}")
        return self._entries[entry_id]

    def replay(self, entry_id: str) -> LineageEntry:
        """Return the recorded entry unchanged for audit replay."""

        return self.entry(entry_id)

    def replay_matches(self, entry_id: str, result: Any) -> bool:
        """True when a fresh audit reproduces the recorded verdict and reasons."""

        recorded = self.entry(entry_id)
        if recorded.verdict != result.verdict:
            return False
        return _canonical_records(
            tuple(deepcopy(r) for r in result.lineage_reasons())
        ) == recorded.reason_records

    def ids(self) -> Tuple[str, ...]:
        return tuple(self._order)


__all__ = [
    "ArgumentLineage",
    "BOUNDARY_VERSION",
    "BoundaryFinding",
    "CONFLICTING",
    "CURRENT",
    "FreshnessBoundaryResult",
    "FreshnessStatus",
    "INACCESSIBLE",
    "INT64_MAX",
    "INT64_MIN",
    "IntentBoundaryResult",
    "LineageEntry",
    "MISSING",
    "NOT_EXECUTED",
    "REJECTED_VERDICT",
    "STALE",
    "ACCEPTED_VERDICT",
    "audit_freshness_input",
    "audit_intent_input",
    "parse_strict_json",
]
