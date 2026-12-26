"""Schema boundary rejection matrix for adversarial intent and freshness inputs.

This module is the fail-closed classification layer between a raw, untrusted
intent submission and any accepted intent state (V27 F08-F13).  It answers
one question for every input: *accepted, or rejected under which stable matrix
row and error code?*  Five ordered stages are evaluated and the first failing
stage stops evaluation, so no later stage ever observes input that an earlier
boundary already refused:

1. transport     strict JSON only: UTF-8 text, bounded size, duplicate-key and
                 non-finite-constant rejection, object-only root;
2. boundary      bounded nesting depth, container sizes and value sizes over
                 the payload *and* the caller envelope;
3. schema        the strict structured-intent validator
                 (``structured_intent_schema.validate_structured_intent``):
                 missing fields, unknown fields, type-confused values,
                 duplicates, grants and rights;
4. freshness     ``source_freshness.judge_source_freshness``: the
                 ``(source, revision)`` pair of every intent must be current,
                 ACL-authorized evidence at the explicit reference time;
5. lineage       ``preflight1.argument_lineage.evaluate``: when the caller
                 supplies the reasoning lineage backing the submission, every
                 node must be SUPPORTED; stale, contradictory, missing,
                 revoked or unknown lineage is rejected rather than normalized
                 into an accepted intent.

Every emitted code is published in ``REJECTION_MATRIX`` together with its
category (``MALFORMED``, ``OVERSIZED``, ``MISSING``, ``TYPE_CONFUSION``,
``UNKNOWN_FIELD``, ``DEPTH_OVERFLOW``, ``STALE``, ``CONTRADICTORY``,
``UNAUTHORIZED``, ``UNSUPPORTED``), so callers get stable, machine-readable
rejection reasons instead of prose.

``SchemaBoundaryMatrix`` adds an idempotent, restartable ledger: the first
submission under a replay identifier is evaluated and its decision — accepted
*or rejected* — is recorded forever; every later submission with that
identifier returns the recorded decision without re-evaluation, mutation or
state change.  ``export_journal``/``from_journal`` persist those decisions
across a restart, so replaying a previously rejected payload remains rejected
after restart.

No I/O, no network, no model, no wall clock, no secrets.  Inputs are never
mutated, invalid input is a result rather than an exception, and every result
keeps the execution boundary explicit (``execution_status == "NOT_EXECUTED"``,
``execution_admitted is False``).  Scope: local DEV candidate component for
M02; not a product, model or runtime qualification.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum
import hashlib
import json
import math
from types import MappingProxyType
from typing import Any, Dict, Iterable, Optional, Tuple

try:  # repository-root import (namespace package layout)
    from candidate_next.m02.preflight1 import argument_lineage as _lineage_mod
    from candidate_next.m02.source_freshness import SourceRef, judge_source_freshness
    from candidate_next.m02.structured_intent_schema import validate_structured_intent
except ImportError:  # sibling layout (unittest discovery inserts this directory)
    from preflight1 import argument_lineage as _lineage_mod
    from source_freshness import SourceRef, judge_source_freshness
    from structured_intent_schema import validate_structured_intent

InvalidLineage = _lineage_mod.InvalidLineage
evaluate_lineage = _lineage_mod.evaluate

MATRIX_SCHEMA_VERSION = "jarvis.schema-boundary-matrix.v1"

MAX_PAYLOAD_BYTES = 65536
MAX_VALUE_LENGTH = 2048
MAX_CONTAINER_ITEMS = 128
MAX_DEPTH = 8
MAX_NUMBER_DIGITS = 32
MAX_REPLAY_ID_LENGTH = 128

NOT_EXECUTED = "NOT_EXECUTED"

CHECK_TRANSPORT = "transport"
CHECK_BOUNDARY = "boundary"
CHECK_SCHEMA = "schema"
CHECK_FRESHNESS = "freshness"
CHECK_LINEAGE = "lineage"
CHECKS = (
    CHECK_TRANSPORT,
    CHECK_BOUNDARY,
    CHECK_SCHEMA,
    CHECK_FRESHNESS,
    CHECK_LINEAGE,
)


class RejectionCategory(str, Enum):
    """Matrix rows: the stable defect class behind an error code."""

    MALFORMED = "MALFORMED"
    OVERSIZED = "OVERSIZED"
    MISSING = "MISSING"
    TYPE_CONFUSION = "TYPE_CONFUSION"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    DEPTH_OVERFLOW = "DEPTH_OVERFLOW"
    STALE = "STALE"
    CONTRADICTORY = "CONTRADICTORY"
    UNAUTHORIZED = "UNAUTHORIZED"
    UNSUPPORTED = "UNSUPPORTED"
    UNCLASSIFIED = "UNCLASSIFIED"


_MALFORMED = RejectionCategory.MALFORMED.value
_OVERSIZED = RejectionCategory.OVERSIZED.value
_MISSING = RejectionCategory.MISSING.value
_TYPE_CONFUSION = RejectionCategory.TYPE_CONFUSION.value
_UNKNOWN_FIELD = RejectionCategory.UNKNOWN_FIELD.value
_DEPTH_OVERFLOW = RejectionCategory.DEPTH_OVERFLOW.value
_STALE = RejectionCategory.STALE.value
_CONTRADICTORY = RejectionCategory.CONTRADICTORY.value
_UNAUTHORIZED = RejectionCategory.UNAUTHORIZED.value
_UNSUPPORTED = RejectionCategory.UNSUPPORTED.value
_UNCLASSIFIED = RejectionCategory.UNCLASSIFIED.value

# The published matrix: every code this boundary can emit, with its category.
# Codes from future validators fall back to UNCLASSIFIED (see category_of);
# rejection itself never depends on the classification succeeding.
REJECTION_MATRIX = MappingProxyType(
    {
        # transport
        "MALFORMED_PAYLOAD": _MALFORMED,
        "MALFORMED_JSON": _MALFORMED,
        "PAYLOAD_TOO_LARGE": _OVERSIZED,
        # size / depth / envelope boundary
        "DEPTH_OVERFLOW": _DEPTH_OVERFLOW,
        "CONTAINER_TOO_LARGE": _OVERSIZED,
        "OVERSIZED_VALUE": _OVERSIZED,
        "NON_FINITE_NUMBER": _MALFORMED,
        "NON_JSON_VALUE": _TYPE_CONFUSION,
        "MALFORMED_ENVELOPE": _MALFORMED,
        # structured-intent schema conformance
        "UNSUPPORTED_FIELD": _UNKNOWN_FIELD,
        "MISSING_FIELD": _MISSING,
        "INVALID_FIELD_VALUE": _TYPE_CONFUSION,
        "MALFORMED_PROPOSAL": _TYPE_CONFUSION,
        "MALFORMED_INTENT": _TYPE_CONFUSION,
        "MALFORMED_ALLOWED_INTENT": _TYPE_CONFUSION,
        "MALFORMED_CURRENT_RIGHT": _TYPE_CONFUSION,
        "EMPTY_INTENT_LIST": _MALFORMED,
        "UNSUPPORTED_SCHEMA_VERSION": _MALFORMED,
        "DUPLICATE_INTENT": _MALFORMED,
        "DUPLICATE_ALLOWED_INTENT": _MALFORMED,
        "DUPLICATE_EVIDENCE_NEED": _MALFORMED,
        "DUPLICATE_SOURCE_REVISION": _MALFORMED,
        "UNGRANTED_EVIDENCE_ENVELOPE": _UNSUPPORTED,
        "MISSING_EVIDENCE_ENVELOPE": _MISSING,
        "INTENT_OUTSIDE_GRANT": _UNSUPPORTED,
        "MINIMAL_EVIDENCE_NEED_MISSING": _MISSING,
        # semantic support (grants, rights, declared effect)
        "UNKNOWN_SOURCE": _MISSING,
        "UNKNOWN_REVISION": _MISSING,
        "UNKNOWN_CURRENT_RIGHT": _MISSING,
        "RIGHT_REVOKED": _UNAUTHORIZED,
        "RIGHT_NOT_ACTIVE": _UNAUTHORIZED,
        "RIGHT_SCOPE_MISMATCH": _CONTRADICTORY,
        "UNSUPPORTED_ACTUAL_EFFECT": _UNSUPPORTED,
        # source freshness
        "EVIDENCE_ABSENT": _MISSING,
        "STALE_SOURCE_EVIDENCE": _STALE,
        # argument lineage
        "MISSING_LINEAGE_CONTEXT": _MISSING,
        "STALE_LINEAGE": _STALE,
        "CONTRADICTORY_LINEAGE": _CONTRADICTORY,
        "MISSING_LINEAGE": _MISSING,
        "REVOKED_LINEAGE": _UNAUTHORIZED,
        "UNKNOWN_LINEAGE": _UNSUPPORTED,
        "LINEAGE_MALFORMED_ENVELOPE": _MALFORMED,
        "LINEAGE_MALFORMED_EVIDENCE": _MALFORMED,
        "LINEAGE_MALFORMED_NODE": _MALFORMED,
        "LINEAGE_DUPLICATE_IDENTITY": _MALFORMED,
        "LINEAGE_PREMISE_CANNOT_INFER": _TYPE_CONFUSION,
        "LINEAGE_DERIVED_CANNOT_OBSERVE": _TYPE_CONFUSION,
        "LINEAGE_DISCONNECTED_SUPPORT": _MALFORMED,
        "LINEAGE_CYCLE": _MALFORMED,
        "LINEAGE_DIGEST_MISMATCH": _CONTRADICTORY,
        "LINEAGE_FALSE_COMPLETE_CONCLUSION": _UNSUPPORTED,
        # replay ledger
        "INVALID_REPLAY_ID": _MALFORMED,
    }
)

# Premise/derived lineage status -> stable rejection code.  Anything that is
# not SUPPORTED fails closed; nothing is normalized into an accepted intent.
_LINEAGE_STATUS_CODES = {
    "STALE": "STALE_LINEAGE",
    "CONFLICTING": "CONTRADICTORY_LINEAGE",
    "MISSING": "MISSING_LINEAGE",
    "REVOKED": "REVOKED_LINEAGE",
    "UNKNOWN": "UNKNOWN_LINEAGE",
}

_LINEAGE_STATUS_MESSAGES = {
    "STALE": "Lineage cites a revision that is no longer the attested current revision.",
    "CONFLICTING": "Lineage asserts one claim from distinct evidence bindings.",
    "MISSING": "Lineage cites a source absent from the current evidence registry.",
    "REVOKED": "Lineage relies on evidence whose rights are revoked.",
    "UNKNOWN": "Lineage revision was attested without a verifiable digest or is indeterminate.",
}


def category_of(code: Any) -> str:
    """Map an error code to its published matrix row.

    An unknown code (from a future validator) classifies as UNCLASSIFIED:
    classification degrades, rejection never does.
    """

    if type(code) is not str:
        return _UNCLASSIFIED
    return REJECTION_MATRIX.get(code, _UNCLASSIFIED)


def _reject(code: str, path: str, message: str) -> "Rejection":
    return Rejection(category_of(code), code, path, message)


@dataclass(frozen=True)
class Rejection:
    """One deterministic, machine-readable rejection reason."""

    category: str
    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {
            "category": self.category,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }


@dataclass(frozen=True)
class FreshnessDiagnostic:
    """Aggregate, non-identifying freshness rejection reason (no identities)."""

    status: str
    reason: str
    count: int

    def as_dict(self) -> Dict[str, Any]:
        return {"status": self.status, "reason": self.reason, "count": self.count}


@dataclass(frozen=True)
class MatrixResult:
    """Verdict of one submission; invalid input is a result, never an exception."""

    accepted: bool
    replay_id: Optional[str]
    replay: bool
    checks_passed: Tuple[str, ...]
    rejections: Tuple[Rejection, ...]
    intent_state: Optional[Dict[str, Any]] = None
    freshness_rejections: Tuple[FreshnessDiagnostic, ...] = ()

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(rejection.code for rejection in self.rejections)

    @property
    def categories(self) -> Tuple[str, ...]:
        return tuple(rejection.category for rejection in self.rejections)

    @property
    def decision(self) -> Tuple[bool, Tuple[str, ...]]:
        """The idempotency key: replaying equal inputs must equal this."""

        return (self.accepted, self.error_codes)

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "matrix_schema": MATRIX_SCHEMA_VERSION,
            "accepted": self.accepted,
            "replay_id": self.replay_id,
            "replay": self.replay,
            "checks_passed": list(self.checks_passed),
            "rejections": [rejection.as_dict() for rejection in self.rejections],
            "freshness_rejections": [
                diagnostic.as_dict() for diagnostic in self.freshness_rejections
            ],
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "intent_state": deepcopy(self.intent_state),
        }

    @classmethod
    def from_dict(cls, data: Any) -> "MatrixResult":
        """Rebuild a result from its JSON-safe form (journal restore)."""

        if type(data) is not dict:
            raise ValueError("journal result entry must be an object")
        if type(data.get("accepted")) is not bool:
            raise ValueError("journal result entry must carry a boolean verdict")
        rejections = []
        for item in data.get("rejections", ()):
            if type(item) is not dict or type(item.get("code")) is not str:
                raise ValueError("journal rejections must carry a stable code")
            rejections.append(
                _reject(
                    item["code"],
                    str(item.get("path", "")),
                    str(item.get("message", "")),
                )
            )
        rejections = tuple(rejections)
        freshness = tuple(
            FreshnessDiagnostic(
                item.get("status", ""),
                item.get("reason", ""),
                item.get("count", 0),
            )
            for item in data.get("freshness_rejections", ())
            if type(item) is dict
        )
        checks = tuple(
            check for check in data.get("checks_passed", ()) if check in CHECKS
        )
        state = data.get("intent_state")
        return cls(
            accepted=data["accepted"],
            replay_id=data.get("replay_id"),
            replay=bool(data.get("replay", False)),
            checks_passed=checks,
            rejections=rejections,
            intent_state=None if state is None else deepcopy(state),
            freshness_rejections=freshness,
        )


def _result(
    accepted: bool,
    checks: Iterable[str],
    rejections: Iterable[Rejection],
    intent_state: Optional[Dict[str, Any]] = None,
    freshness: Iterable[FreshnessDiagnostic] = (),
) -> MatrixResult:
    return MatrixResult(
        accepted,
        None,
        False,
        tuple(checks),
        tuple(rejections),
        intent_state,
        tuple(freshness),
    )


# --- stage 1: transport ---------------------------------------------------


def _object_without_duplicates(pairs):
    seen = set()
    for key, _value in pairs:
        if key in seen:
            raise ValueError(f"duplicate object key {key!r}")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value!r}")


def _stage_transport(raw: Any) -> Tuple[Optional[Dict[str, Any]], Tuple[Rejection, ...]]:
    """Strictly decode raw input; nothing is repaired, trimmed or coerced."""

    if type(raw) is str:
        text = raw
    elif type(raw) is bytes:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, (_reject("MALFORMED_JSON", "$", "Payload bytes are not valid UTF-8."),)
    else:
        return None, (_reject("MALFORMED_PAYLOAD", "$", "Payload must be str or bytes."),)

    if len(text) > MAX_PAYLOAD_BYTES:
        return None, (
            _reject(
                "PAYLOAD_TOO_LARGE",
                "$",
                f"Payload exceeds {MAX_PAYLOAD_BYTES} characters.",
            ),
        )

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except (ValueError, RecursionError):
        return None, (
            _reject("MALFORMED_JSON", "$", "Payload is not strict, well-formed JSON."),
        )

    if type(payload) is not dict:
        return None, (
            _reject("MALFORMED_PAYLOAD", "$", "Payload root must be a JSON object."),
        )
    return payload, ()


# --- stage 2: size / depth boundary ---------------------------------------


def _walk_boundaries(value: Any, path: str, depth: int, problems) -> None:
    if depth > MAX_DEPTH:
        problems.append(
            _reject(
                "DEPTH_OVERFLOW",
                path,
                f"Maximum nesting depth of {MAX_DEPTH} exceeded.",
            )
        )
        return
    if value is None or type(value) is bool:
        return
    if type(value) is str:
        if len(value) > MAX_VALUE_LENGTH:
            problems.append(
                _reject(
                    "OVERSIZED_VALUE",
                    path,
                    f"String exceeds {MAX_VALUE_LENGTH} characters.",
                )
            )
        return
    if type(value) is int:
        if len(str(abs(value))) > MAX_NUMBER_DIGITS:
            problems.append(
                _reject(
                    "OVERSIZED_VALUE",
                    path,
                    f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
                )
            )
        return
    if type(value) is float:
        if not math.isfinite(value):
            problems.append(
                _reject("NON_FINITE_NUMBER", path, "Number must be finite.")
            )
        return
    if type(value) is dict:
        if len(value) > MAX_CONTAINER_ITEMS:
            problems.append(
                _reject(
                    "CONTAINER_TOO_LARGE",
                    path,
                    f"Object exceeds {MAX_CONTAINER_ITEMS} members.",
                )
            )
            return
        for key, item in value.items():
            _walk_boundaries(item, f"{path}.{key}", depth + 1, problems)
        return
    if type(value) is list:
        if len(value) > MAX_CONTAINER_ITEMS:
            problems.append(
                _reject(
                    "CONTAINER_TOO_LARGE",
                    path,
                    f"Array exceeds {MAX_CONTAINER_ITEMS} items.",
                )
            )
            return
        for index, item in enumerate(value):
            _walk_boundaries(item, f"{path}[{index}]", depth + 1, problems)
        return
    problems.append(
        _reject(
            "NON_JSON_VALUE",
            path,
            "Value type is outside the JSON data model.",
        )
    )


def _stage_boundaries(payload: Mapping[str, Any], envelope: Any) -> Tuple[Rejection, ...]:
    problems = []
    _walk_boundaries(payload, "$", 0, problems)
    if type(envelope) is not dict:
        problems.append(
            _reject("MALFORMED_ENVELOPE", "envelope", "Envelope must be an object.")
        )
    else:
        _walk_boundaries(envelope, "envelope", 0, problems)
    return tuple(problems)


# --- stage 4: source freshness --------------------------------------------


def _stage_freshness(
    payload: Mapping[str, Any],
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> Tuple[Tuple[Rejection, ...], Tuple[FreshnessDiagnostic, ...]]:
    if not isinstance(source_refs, Mapping):
        raise TypeError("source_refs must be a mapping of source to SourceRef")
    refs = tuple(source_refs.values())
    for ref in refs:
        if not isinstance(ref, SourceRef):
            raise TypeError("source_refs must contain only SourceRef instances")

    judgment = judge_source_freshness(
        refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    diagnostics = tuple(
        FreshnessDiagnostic(item.status, item.reason, item.count)
        for item in judgment.rejections
    )
    current = {(ref.identity, ref.version) for ref in judgment.references}
    known_identities = {ref.identity for ref in refs}

    problems = []
    for index, intent in enumerate(payload["intents"]):
        path = f"$.intents[{index}]"
        source = intent["source"]
        revision = intent["revision"]
        if source not in known_identities:
            problems.append(
                _reject(
                    "EVIDENCE_ABSENT",
                    f"{path}.source",
                    "No provenance reference was supplied for this source.",
                )
            )
        elif (source, revision) not in current:
            problems.append(
                _reject(
                    "STALE_SOURCE_EVIDENCE",
                    f"{path}.revision",
                    "Source evidence is not current, ACL-authorized evidence "
                    "at the reference time.",
                )
            )
    return tuple(problems), diagnostics


# --- stage 5: argument lineage --------------------------------------------


def _stage_lineage(
    lineage: Any, evidence: Any
) -> Optional[Tuple[Rejection, ...]]:
    """Return rejections, or ``None`` when no lineage context was supplied."""

    if lineage is None and evidence is None:
        return None
    if lineage is None or evidence is None:
        return (
            _reject(
                "MISSING_LINEAGE_CONTEXT",
                "lineage",
                "Lineage and evidence must be supplied together.",
            ),
        )

    try:
        output = evaluate_lineage(lineage, evidence)
    except InvalidLineage as exc:
        return (
            _reject(
                f"LINEAGE_{exc.reason}",
                "lineage",
                str(exc),
            ),
        )

    problems = []
    for node in output["nodes"]:
        status = node["status"]
        normalized = status[: -len("_SUPPORT")] if status.endswith("_SUPPORT") else status
        if normalized == "SUPPORTED":
            continue
        code = _LINEAGE_STATUS_CODES.get(normalized, "UNKNOWN_LINEAGE")
        problems.append(
            _reject(
                code,
                f"lineage.nodes.{node['id']}",
                _LINEAGE_STATUS_MESSAGES.get(normalized, "Lineage node is not supported."),
            )
        )
    return tuple(problems)


# --- one full evaluation ---------------------------------------------------


def evaluate_intent_matrix(
    raw: Any,
    envelope: Any,
    *,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
    lineage: Any = None,
    evidence: Any = None,
) -> MatrixResult:
    """Evaluate one raw submission through every boundary stage, fail closed.

    Stages run in order and stop at the first failing stage, so unknown fields
    or depth overflow are always rejected before freshness, lineage or any
    downstream state change.  ``lineage``/``evidence`` are optional context: the
    lineage stage runs only when at least one is supplied, and a lone half is
    itself a rejection.  Pure function: inputs are never mutated, no I/O, no
    model, no execution.
    """

    checks = []

    payload, problems = _stage_transport(raw)
    if problems:
        return _result(False, checks, problems)
    checks.append(CHECK_TRANSPORT)

    problems = _stage_boundaries(payload, envelope)
    if problems:
        return _result(False, checks, problems)
    checks.append(CHECK_BOUNDARY)

    validation = validate_structured_intent(payload, envelope)
    if not validation.accepted:
        return _result(
            False,
            checks,
            (
                _reject(error.code, error.path, error.message)
                for error in validation.errors
            ),
        )
    checks.append(CHECK_SCHEMA)

    problems, diagnostics = _stage_freshness(
        payload,
        source_refs=source_refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    if problems:
        return _result(False, checks, problems, freshness=diagnostics)
    checks.append(CHECK_FRESHNESS)

    problems = _stage_lineage(lineage, evidence)
    if problems is not None:
        if problems:
            return _result(False, checks, problems, freshness=diagnostics)
        checks.append(CHECK_LINEAGE)

    return _result(
        True,
        checks,
        (),
        intent_state={
            "schema_version": payload["schema_version"],
            "intents": deepcopy(payload["intents"]),
            "execution_status": NOT_EXECUTED,
            "execution_admitted": False,
        },
        freshness=diagnostics,
    )


# --- idempotent, restartable ledger ---------------------------------------


def _replay_id_issue(replay_id: Any) -> Optional[Rejection]:
    if (
        type(replay_id) is not str
        or not replay_id
        or replay_id != replay_id.strip()
        or len(replay_id) > MAX_REPLAY_ID_LENGTH
    ):
        return _reject(
            "INVALID_REPLAY_ID",
            "replay_id",
            f"Replay id must be a non-empty, trimmed string of at most "
            f"{MAX_REPLAY_ID_LENGTH} characters.",
        )
    return None


def _digest(raw: Any) -> str:
    if type(raw) is bytes:
        data = raw
    elif type(raw) is str:
        data = raw.encode("utf-8", "surrogatepass")
    else:
        data = repr(raw).encode("utf-8", "replace")
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class _LedgerEntry:
    payload_digest: str
    result: MatrixResult


class SchemaBoundaryMatrix:
    """Restartable single-decision ledger keyed by replay identifier.

    The first submission under a replay identifier is evaluated and its
    decision — accepted *or rejected* — is recorded permanently.  Every later
    submission carrying the same identifier (including after a restart from
    an exported journal) returns the recorded decision with ``replay=True``
    and performs no evaluation, no state change and no side effect; the
    recorded decision therefore never changes, so a previously rejected
    payload remains rejected.  An invalid replay identifier is rejected
    without entering the ledger.  The verdict belongs to the identifier:
    later payloads under the same identifier cannot overwrite it.

    Distinct from ``IntentReplayGate`` (V27 F12): rejected verdicts are
    persisted too, and decisions survive a restart through ``export_journal``
    / ``from_journal``.
    """

    def __init__(self, journal: Iterable[Mapping[str, Any]] = ()) -> None:
        self._entries: Dict[str, _LedgerEntry] = {}
        self._evaluations = 0
        self._replays = 0
        for entry in journal:
            self._ingest(entry)

    @classmethod
    def from_journal(cls, journal: Iterable[Mapping[str, Any]]) -> "SchemaBoundaryMatrix":
        """Rebuild the ledger (including rejected decisions) after a restart."""

        return cls(journal)

    def _ingest(self, entry: Mapping[str, Any]) -> None:
        if not isinstance(entry, Mapping):
            raise ValueError("journal entries must be mappings")
        replay_id = entry.get("replay_id")
        if _replay_id_issue(replay_id) is not None:
            raise ValueError("journal entries require a valid replay id")
        if replay_id in self._entries:
            raise ValueError(f"duplicate journal replay id {replay_id!r}")
        digest = entry.get("payload_digest")
        if type(digest) is not str:
            raise ValueError("journal entries require a payload digest")
        result = MatrixResult.from_dict(entry.get("result"))
        self._entries[replay_id] = _LedgerEntry(
            digest, replace(result, replay=False, intent_state=deepcopy(result.intent_state))
        )

    @property
    def evaluation_count(self) -> int:
        """Number of first-time evaluations (never increased by replay)."""

        return self._evaluations

    @property
    def replay_count(self) -> int:
        return self._replays

    @property
    def replay_ids(self) -> Tuple[str, ...]:
        """Identifiers holding a recorded decision, accepted or rejected."""

        return tuple(sorted(self._entries))

    @property
    def accepted_count(self) -> int:
        return sum(1 for entry in self._entries.values() if entry.result.accepted)

    @property
    def rejected_count(self) -> int:
        return sum(1 for entry in self._entries.values() if not entry.result.accepted)

    def decision_for(self, replay_id: Any) -> Optional[Tuple[bool, Tuple[str, ...]]]:
        """Recorded decision for an identifier, or ``None`` if never seen."""

        entry = self._entries.get(replay_id)
        if entry is None:
            return None
        return entry.result.decision

    def export_journal(self) -> Tuple[Dict[str, Any], ...]:
        """JSON-safe, deterministic snapshot of every recorded decision."""

        return tuple(
            {
                "matrix_schema": MATRIX_SCHEMA_VERSION,
                "replay_id": replay_id,
                "payload_digest": self._entries[replay_id].payload_digest,
                "result": self._entries[replay_id].result.as_dict(),
            }
            for replay_id in sorted(self._entries)
        )

    def submit(
        self,
        replay_id: Any,
        raw: Any,
        envelope: Any,
        *,
        source_refs: Mapping[str, SourceRef],
        current_versions: Mapping[str, str],
        current_acl: Mapping[str, bool],
        reference_time: Any,
        lineage: Any = None,
        evidence: Any = None,
    ) -> MatrixResult:
        """Evaluate or replay one submission; side-effect free either way."""

        issue = _replay_id_issue(replay_id)
        if issue is not None:
            return _result(False, (), (issue,))

        entry = self._entries.get(replay_id)
        if entry is not None:
            self._replays += 1
            return replace(
                entry.result,
                replay=True,
                intent_state=deepcopy(entry.result.intent_state),
            )

        self._evaluations += 1
        result = evaluate_intent_matrix(
            raw,
            envelope,
            source_refs=source_refs,
            current_versions=current_versions,
            current_acl=current_acl,
            reference_time=reference_time,
            lineage=lineage,
            evidence=evidence,
        )
        result = replace(result, replay_id=replay_id)
        self._entries[replay_id] = _LedgerEntry(
            _digest(raw),
            replace(result, intent_state=deepcopy(result.intent_state)),
        )
        return result


__all__ = [
    "CHECK_BOUNDARY",
    "CHECK_FRESHNESS",
    "CHECK_LINEAGE",
    "CHECK_SCHEMA",
    "CHECK_TRANSPORT",
    "CHECKS",
    "FreshnessDiagnostic",
    "MAX_CONTAINER_ITEMS",
    "MAX_DEPTH",
    "MAX_NUMBER_DIGITS",
    "MAX_PAYLOAD_BYTES",
    "MAX_REPLAY_ID_LENGTH",
    "MAX_VALUE_LENGTH",
    "MATRIX_SCHEMA_VERSION",
    "NOT_EXECUTED",
    "REJECTION_MATRIX",
    "Rejection",
    "RejectionCategory",
    "SchemaBoundaryMatrix",
    "SourceRef",
    "MatrixResult",
    "category_of",
    "evaluate_intent_matrix",
]
