"""Schema-strict, idempotent replay for lineage/abstention decisions.

The guard consumes the already-admitted output shape of ``argument_lineage``
and the candidate shape of ``v27_adaptive_abstention_rubric``.  It does not
retrieve evidence, establish truth, verify the echoed authorization marker, or
execute an answer.  Its sole decision is a deterministic abstention evaluation
bound to an ordered lineage receipt.

A delivery is committed under one ``delivery_id``.  An identical replay returns
the exact original decision bytes and ``should_emit=False``; it never appends a
second record.  The same identifier with any different validated payload raises
``ReplayConflict`` and leaves the original record untouched.  Only new,
well-formed deliveries are evaluated.  The single dictionary assignment that
commits a record is the crash boundary: once a result can have escaped, the
record already exists.  ``recover`` rebuilds a guard from its immutable committed
records and deterministically verifies every decision.

All inputs are bounded, strictly typed JSON-like objects.  Validation is
fail-closed, object key order is canonicalized, and array order is never sorted.
The module is pure Python, performs no I/O, and grants no execution authority.
This is a local M02 candidate, not a product or model qualification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import re
from typing import Any, Iterable

try:  # repository-root import
    from candidate_next.m02.v27_adaptive_abstention_rubric import (
        ABSTAIN,
        CONFLICTING,
        CURRENT,
        EXPIRED,
        INACCESSIBLE,
        MISSING,
        STALE,
        AbstentionDecision,
        CandidateAnswer,
        EvidenceItem,
        evaluate_candidate_answer,
    )
except ImportError:  # sibling import during direct test discovery
    from v27_adaptive_abstention_rubric import (
        ABSTAIN,
        CONFLICTING,
        CURRENT,
        EXPIRED,
        INACCESSIBLE,
        MISSING,
        STALE,
        AbstentionDecision,
        CandidateAnswer,
        EvidenceItem,
        evaluate_candidate_answer,
    )

REQUEST_SCHEMA_VERSION = "jarvis.lineage-abstention-replay.v1"
DECISION_SCHEMA_VERSION = "jarvis.lineage-abstention-decision.v1"
LINEAGE_ADMITTED = "LINEAGE_ADMITTED"
NOT_EXECUTED = "NOT_EXECUTED"
COMMITTED = "COMMITTED"
REPLAYED = "REPLAYED"

MAX_DELIVERY_ID_LENGTH = 128
MAX_LINEAGE_NODES = 64
MAX_SUPPORTS = 8
MAX_EVIDENCE_ITEMS = 128
MAX_CANDIDATE_TEXT_LENGTH = 8192
MAX_LINEAGE_VALUE_LENGTH = 8192
MAX_NUMBER_DIGITS = 32
MAX_REQUEST_BYTES = 262144
MAX_REPLAY_RECORDS = 10000

_PREMISE = "PREMISE"
_DERIVED_KINDS = frozenset(("SUBCLAIM", "INFERENCE", "CONCLUSION"))
_NODE_KINDS = frozenset((_PREMISE,)) | _DERIVED_KINDS
_OBSERVED = "OBSERVED"
_INFERRED = "INFERRED"
_REVOKED = "REVOKED"
_PREMISE_STATUSES = frozenset(
    ("SUPPORTED", "MISSING", "CONFLICTING", "STALE", "REVOKED", "UNKNOWN")
)
_DERIVED_STATUSES = frozenset(
    (
        "SUPPORTED",
        "MISSING_SUPPORT",
        "CONFLICTING_SUPPORT",
        "STALE_SUPPORT",
        "REVOKED_SUPPORT",
        "UNKNOWN_SUPPORT",
    )
)
_EVIDENCE_STATUSES = frozenset(
    (CURRENT, STALE, CONFLICTING, INACCESSIBLE, EXPIRED, MISSING)
)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_REQUEST_KEYS = frozenset(("schema_version", "delivery_id", "lineage", "candidate"))
_LINEAGE_KEYS = frozenset(
    (
        "status",
        "authorization",
        "nodes",
        "supported_conclusions",
        "non_supported_conclusions",
        "authority_granted",
    )
)
_PREMISE_KEYS = frozenset(
    (
        "id",
        "kind",
        "fact",
        "claim",
        "status",
        "masked",
        "source",
        "revision",
        "digest",
        "value",
    )
)
_DERIVED_KEYS = frozenset(
    ("id", "kind", "fact", "status", "established", "asserts_complete", "supports")
)
_CANDIDATE_KEYS = frozenset(("text", "confidence", "evidence_coverage", "evidence"))
_EVIDENCE_KEYS = frozenset(
    ("source_id", "status", "critical", "contradicts", "supports_answer")
)


class ReplayGuardError(ValueError):
    """Base deterministic refusal with a stable code and schema path."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


class SchemaError(ReplayGuardError):
    """The request does not conform to the bounded replay schema."""


class ReplayConflict(ReplayGuardError):
    """A committed delivery id was reused for a different payload."""

    def __init__(self, delivery_id: str, expected_digest: str, actual_digest: str) -> None:
        super().__init__(
            "REPLAY_CONFLICT",
            "delivery_id",
            "Delivery id is already committed to a different payload.",
        )
        self.delivery_id = delivery_id
        self.expected_digest = expected_digest
        self.actual_digest = actual_digest


class ReplayCapacityError(ReplayGuardError):
    """A new record would exceed the bounded in-memory ledger."""


class ReplayRecoveryError(ReplayGuardError):
    """Committed recovery records are inconsistent or non-deterministic."""


def _reject(code: str, path: str, message: str) -> None:
    raise SchemaError(code, path, message)


def _object(
    value: Any,
    path: str,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    if type(value) is not dict:
        _reject("INVALID_TYPE", path, "Expected an object.")
    if any(type(key) is not str for key in value):
        _reject("INVALID_TYPE", path, "Object keys must be strings.")
    keys = set(value)
    missing = sorted(required - keys)
    if missing:
        _reject("MISSING_FIELD", f"{path}.{missing[0]}", "Required field is absent.")
    unknown = sorted(keys - required - optional)
    if unknown:
        _reject(
            "UNSUPPORTED_FIELD",
            f"{path}.{unknown[0]}",
            "Field is not part of this schema.",
        )
    return value


def _text(
    value: Any,
    path: str,
    limit: int,
    *,
    identifier: bool = False,
) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a string.")
    if not value:
        _reject("EMPTY_FIELD", path, "String must not be empty.")
    if len(value) > limit:
        _reject("OVERSIZED_FIELD", path, f"String exceeds {limit} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _reject("INVALID_ENCODING", path, "String must contain Unicode scalar values.")
    if value != value.strip():
        _reject("INVALID_FIELD_VALUE", path, "String must be trimmed.")
    if identifier and _IDENTIFIER.fullmatch(value) is None:
        _reject("INVALID_FIELD_VALUE", path, "String is not a valid identifier.")
    return value


def _boolean(value: Any, path: str) -> bool:
    if type(value) is not bool:
        _reject("INVALID_TYPE", path, "Expected a boolean.")
    return value


def _enum(value: Any, path: str, allowed: frozenset[str]) -> str:
    if type(value) is not str:
        _reject("INVALID_TYPE", path, "Expected a string enum value.")
    if value not in allowed:
        _reject("INVALID_FIELD_VALUE", path, "Value is outside the allowed enum.")
    return value


def _probability(value: Any, path: str) -> float:
    if type(value) not in (int, float):
        _reject("INVALID_TYPE", path, "Expected an int or float probability.")
    if type(value) is float and not math.isfinite(value):
        _reject("INVALID_FIELD_VALUE", path, "Probability must be finite.")
    if value < 0 or value > 1:
        _reject("INVALID_FIELD_VALUE", path, "Probability must be between 0 and 1.")
    return float(value)


def _scalar(value: Any, path: str) -> Any:
    if value is None or type(value) is bool:
        return value
    if type(value) is str:
        if len(value) > MAX_LINEAGE_VALUE_LENGTH:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"String exceeds {MAX_LINEAGE_VALUE_LENGTH} characters.",
            )
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            _reject("INVALID_ENCODING", path, "String must contain Unicode scalar values.")
        return value
    if type(value) is int:
        if len(str(abs(value))) > MAX_NUMBER_DIGITS:
            _reject(
                "OVERSIZED_FIELD",
                path,
                f"Integer exceeds {MAX_NUMBER_DIGITS} digits.",
            )
        return value
    if type(value) is float:
        if not math.isfinite(value):
            _reject("INVALID_FIELD_VALUE", path, "Number must be finite.")
        return value
    _reject("INVALID_TYPE", path, "Expected a finite scalar or null.")


def _identifier_list(value: Any, path: str, *, nonempty: bool, limit: int) -> list[str]:
    if type(value) is not list:
        _reject("INVALID_TYPE", path, "Expected an array of identifiers.")
    if nonempty and not value:
        _reject("EMPTY_FIELD", path, "Array must not be empty.")
    if len(value) > limit:
        _reject("OVERSIZED_FIELD", path, f"Array exceeds {limit} entries.")
    result = [
        _text(item, f"{path}[{index}]", MAX_DELIVERY_ID_LENGTH, identifier=True)
        for index, item in enumerate(value)
    ]
    if len(set(result)) != len(result):
        _reject("DUPLICATE_FIELD_VALUE", path, "Identifiers must be unique.")
    return result


def _validate_premise(raw: Any, path: str) -> dict[str, Any]:
    node = _object(raw, path, _PREMISE_KEYS)
    node_id = _text(node["id"], f"{path}.id", MAX_DELIVERY_ID_LENGTH, identifier=True)
    if _enum(node["kind"], f"{path}.kind", _NODE_KINDS) != _PREMISE:
        _reject("INVALID_FIELD_VALUE", f"{path}.kind", "Expected PREMISE.")
    if _enum(node["fact"], f"{path}.fact", frozenset((_OBSERVED, _INFERRED))) != _OBSERVED:
        _reject("INVALID_FIELD_VALUE", f"{path}.fact", "A premise must be OBSERVED.")
    claim = _text(node["claim"], f"{path}.claim", MAX_DELIVERY_ID_LENGTH, identifier=True)
    status = _enum(node["status"], f"{path}.status", _PREMISE_STATUSES)
    masked = _boolean(node["masked"], f"{path}.masked")
    if masked != (status == _REVOKED):
        _reject(
            "INVALID_FIELD_VALUE",
            f"{path}.masked",
            "Masking is required exactly for REVOKED premises.",
        )
    if masked:
        for key in ("source", "revision", "digest", "value"):
            if node[key] is not None:
                _reject(
                    "INVALID_FIELD_VALUE",
                    f"{path}.{key}",
                    "Revoked premise details must be null.",
                )
        source = revision = digest = value = None
    else:
        source = _text(
            node["source"], f"{path}.source", MAX_DELIVERY_ID_LENGTH, identifier=True
        )
        revision = _text(
            node["revision"], f"{path}.revision", MAX_DELIVERY_ID_LENGTH, identifier=True
        )
        digest = node["digest"]
        if type(digest) is not str:
            _reject("INVALID_TYPE", f"{path}.digest", "Expected a sha256 string.")
        if _SHA256.fullmatch(digest) is None:
            _reject(
                "INVALID_FIELD_VALUE",
                f"{path}.digest",
                "Digest must be lowercase sha256 hex.",
            )
        value = _scalar(node["value"], f"{path}.value")
    return {
        "id": node_id,
        "kind": _PREMISE,
        "fact": _OBSERVED,
        "claim": claim,
        "status": status,
        "masked": masked,
        "source": source,
        "revision": revision,
        "digest": digest,
        "value": value,
    }


def _validate_derived(raw: Any, path: str) -> dict[str, Any]:
    node = _object(raw, path, _DERIVED_KEYS)
    node_id = _text(node["id"], f"{path}.id", MAX_DELIVERY_ID_LENGTH, identifier=True)
    kind = _enum(node["kind"], f"{path}.kind", _DERIVED_KINDS)
    if _enum(node["fact"], f"{path}.fact", frozenset((_OBSERVED, _INFERRED))) != _INFERRED:
        _reject("INVALID_FIELD_VALUE", f"{path}.fact", "A derived node must be INFERRED.")
    return {
        "id": node_id,
        "kind": kind,
        "fact": _INFERRED,
        "status": _enum(node["status"], f"{path}.status", _DERIVED_STATUSES),
        "established": _boolean(node["established"], f"{path}.established"),
        "asserts_complete": _boolean(
            node["asserts_complete"], f"{path}.asserts_complete"
        ),
        "supports": _identifier_list(
            node["supports"], f"{path}.supports", nonempty=True, limit=MAX_SUPPORTS
        ),
    }


def _validate_lineage(value: Any) -> dict[str, Any]:
    lineage = _object(value, "lineage", _LINEAGE_KEYS)
    status = lineage["status"]
    if type(status) is not str:
        _reject("INVALID_TYPE", "lineage.status", "Expected a status string.")
    if status != LINEAGE_ADMITTED:
        _reject(
            "INVALID_FIELD_VALUE",
            "lineage.status",
            "Only an already-admitted lineage can be replayed.",
        )
    authorization = _text(
        lineage["authorization"],
        "lineage.authorization",
        MAX_DELIVERY_ID_LENGTH,
        identifier=True,
    )
    if _boolean(lineage["authority_granted"], "lineage.authority_granted"):
        _reject(
            "INVALID_FIELD_VALUE",
            "lineage.authority_granted",
            "A replay receipt cannot carry granted authority.",
        )

    raw_nodes = lineage["nodes"]
    if type(raw_nodes) is not list:
        _reject("INVALID_TYPE", "lineage.nodes", "Expected an array of nodes.")
    if not raw_nodes:
        _reject("EMPTY_FIELD", "lineage.nodes", "At least one node is required.")
    if len(raw_nodes) > MAX_LINEAGE_NODES:
        _reject(
            "OVERSIZED_FIELD",
            "lineage.nodes",
            f"Array exceeds {MAX_LINEAGE_NODES} nodes.",
        )

    nodes: list[dict[str, Any]] = []
    identities: set[str] = set()
    for index, raw in enumerate(raw_nodes):
        path = f"lineage.nodes[{index}]"
        if type(raw) is not dict:
            _reject("INVALID_TYPE", path, "Expected a node object.")
        kind = raw.get("kind")
        if kind == _PREMISE:
            node = _validate_premise(raw, path)
        elif kind in _DERIVED_KINDS:
            node = _validate_derived(raw, path)
        elif type(kind) is not str:
            _reject("INVALID_TYPE", f"{path}.kind", "Expected a node kind string.")
        else:
            _reject("INVALID_FIELD_VALUE", f"{path}.kind", "Unknown node kind.")
        if node["id"] in identities:
            _reject(
                "DUPLICATE_FIELD_VALUE",
                f"{path}.id",
                "Node identifiers must be unique.",
            )
        identities.add(node["id"])
        nodes.append(node)

    for index, node in enumerate(nodes):
        if node["kind"] == _PREMISE:
            continue
        for support_index, support in enumerate(node["supports"]):
            if support not in identities:
                _reject(
                    "INVALID_FIELD_VALUE",
                    f"lineage.nodes[{index}].supports[{support_index}]",
                    "Support references an unknown node.",
                )

    supported = _identifier_list(
        lineage["supported_conclusions"],
        "lineage.supported_conclusions",
        nonempty=False,
        limit=MAX_LINEAGE_NODES,
    )
    non_supported = _identifier_list(
        lineage["non_supported_conclusions"],
        "lineage.non_supported_conclusions",
        nonempty=False,
        limit=MAX_LINEAGE_NODES,
    )
    conclusions = {node["id"] for node in nodes if node["kind"] == "CONCLUSION"}
    if any(identity not in conclusions for identity in supported):
        _reject(
            "INVALID_FIELD_VALUE",
            "lineage.supported_conclusions",
            "Every entry must identify a CONCLUSION node.",
        )
    if any(identity not in conclusions for identity in non_supported):
        _reject(
            "INVALID_FIELD_VALUE",
            "lineage.non_supported_conclusions",
            "Every entry must identify a CONCLUSION node.",
        )
    if set(supported) & set(non_supported):
        _reject(
            "DUPLICATE_FIELD_VALUE",
            "lineage.non_supported_conclusions",
            "Conclusion partitions must be disjoint.",
        )
    if set(supported) | set(non_supported) != conclusions:
        _reject(
            "INVALID_FIELD_VALUE",
            "lineage",
            "Conclusion partitions must cover every CONCLUSION exactly once.",
        )

    return {
        "status": LINEAGE_ADMITTED,
        "authorization": authorization,
        "nodes": nodes,
        "supported_conclusions": supported,
        "non_supported_conclusions": non_supported,
        "authority_granted": False,
    }


def _validate_candidate(value: Any) -> dict[str, Any]:
    candidate = _object(value, "candidate", _CANDIDATE_KEYS)
    raw_evidence = candidate["evidence"]
    if type(raw_evidence) is not list:
        _reject("INVALID_TYPE", "candidate.evidence", "Expected an array.")
    if len(raw_evidence) > MAX_EVIDENCE_ITEMS:
        _reject(
            "OVERSIZED_FIELD",
            "candidate.evidence",
            f"Array exceeds {MAX_EVIDENCE_ITEMS} entries.",
        )
    evidence: list[dict[str, Any]] = []
    source_ids: set[str] = set()
    for index, raw in enumerate(raw_evidence):
        path = f"candidate.evidence[{index}]"
        item = _object(raw, path, _EVIDENCE_KEYS)
        source_id = _text(
            item["source_id"], f"{path}.source_id", MAX_DELIVERY_ID_LENGTH
        )
        if source_id in source_ids:
            _reject(
                "DUPLICATE_FIELD_VALUE",
                f"{path}.source_id",
                "Evidence source identifiers must be unique.",
            )
        source_ids.add(source_id)
        evidence.append(
            {
                "source_id": source_id,
                "status": _enum(item["status"], f"{path}.status", _EVIDENCE_STATUSES),
                "critical": _boolean(item["critical"], f"{path}.critical"),
                "contradicts": _boolean(item["contradicts"], f"{path}.contradicts"),
                "supports_answer": _boolean(
                    item["supports_answer"], f"{path}.supports_answer"
                ),
            }
        )
    return {
        "text": _text(candidate["text"], "candidate.text", MAX_CANDIDATE_TEXT_LENGTH),
        "confidence": _probability(candidate["confidence"], "candidate.confidence"),
        "evidence_coverage": _probability(
            candidate["evidence_coverage"], "candidate.evidence_coverage"
        ),
        "evidence": evidence,
    }


def validate_envelope(envelope: Any) -> dict[str, Any]:
    """Return a detached normalized request or raise ``SchemaError``.

    Required fields are explicit: wire defaults are not silently introduced.
    Validation order and error paths are deterministic, including for objects
    whose insertion order differs.
    """

    request = _object(envelope, "$", _REQUEST_KEYS)
    schema_version = _text(request["schema_version"], "schema_version", 128)
    if schema_version != REQUEST_SCHEMA_VERSION:
        _reject(
            "INVALID_FIELD_VALUE",
            "schema_version",
            f"Expected {REQUEST_SCHEMA_VERSION}.",
        )
    return {
        "schema_version": schema_version,
        "delivery_id": _text(
            request["delivery_id"],
            "delivery_id",
            MAX_DELIVERY_ID_LENGTH,
            identifier=True,
        ),
        "lineage": _validate_lineage(request["lineage"]),
        "candidate": _validate_candidate(request["candidate"]),
    }


def _json_bytes(value: Any, path: str) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (UnicodeEncodeError, ValueError, TypeError) as exc:
        raise SchemaError(
            "INVALID_ENCODING", path, "Value is not canonical UTF-8 JSON data."
        ) from exc


def _prepare(envelope: Any) -> tuple[bytes, str, dict[str, Any]]:
    normalized = validate_envelope(envelope)
    request_bytes = _json_bytes(normalized, "$")
    if len(request_bytes) > MAX_REQUEST_BYTES:
        _reject(
            "OVERSIZED_FIELD",
            "$",
            f"Canonical request exceeds {MAX_REQUEST_BYTES} bytes.",
        )
    return request_bytes, hashlib.sha256(request_bytes).hexdigest(), normalized


def canonicalize_envelope(envelope: Any) -> bytes:
    """Validate and return the canonical request bytes used for replay identity."""

    return _prepare(envelope)[0]


def envelope_from_candidate(
    delivery_id: Any, lineage: Any, candidate: CandidateAnswer
) -> dict[str, Any]:
    """Adapt the real rubric dataclass to this module's explicit wire schema."""

    if not isinstance(candidate, CandidateAnswer):
        raise TypeError("candidate must be a CandidateAnswer")
    return validate_envelope(
        {
            "schema_version": REQUEST_SCHEMA_VERSION,
            "delivery_id": delivery_id,
            "lineage": lineage,
            "candidate": {
                "text": candidate.text,
                "confidence": candidate.confidence,
                "evidence_coverage": candidate.evidence_coverage,
                "evidence": [
                    {
                        "source_id": item.source_id,
                        "status": item.status,
                        "critical": item.critical,
                        "contradicts": item.contradicts,
                        "supports_answer": item.supports_answer,
                    }
                    for item in candidate.evidence
                ],
            },
        }
    )


def _candidate_object(candidate: dict[str, Any]) -> CandidateAnswer:
    return CandidateAnswer(
        text=candidate["text"],
        confidence=candidate["confidence"],
        evidence_coverage=candidate["evidence_coverage"],
        evidence=tuple(
            EvidenceItem(
                source_id=item["source_id"],
                status=item["status"],
                critical=item["critical"],
                contradicts=item["contradicts"],
                supports_answer=item["supports_answer"],
            )
            for item in candidate["evidence"]
        ),
    )


def _decision_bytes(
    normalized: dict[str, Any], request_digest: str
) -> tuple[bytes, str, tuple[str, ...]]:
    decision = evaluate_candidate_answer(_candidate_object(normalized["candidate"]))
    if not isinstance(decision, AbstentionDecision):
        raise AssertionError("rubric returned an unexpected decision type")
    lineage = normalized["lineage"]
    node_order = tuple(node["id"] for node in lineage["nodes"])
    payload = {
        "schema_version": DECISION_SCHEMA_VERSION,
        "delivery_id": normalized["delivery_id"],
        "input_digest": request_digest,
        "lineage": {
            "authorization": lineage["authorization"],
            "nodes": [
                {"id": node["id"], "kind": node["kind"], "status": node["status"]}
                for node in lineage["nodes"]
            ],
            "supported_conclusions": list(lineage["supported_conclusions"]),
            "non_supported_conclusions": list(lineage["non_supported_conclusions"]),
        },
        "abstention": decision.as_dict(),
        "execution_status": NOT_EXECUTED,
        "authority_granted": False,
    }
    return _json_bytes(payload, "decision"), decision.verdict, node_order


def evaluate_envelope(envelope: Any) -> bytes:
    """Statelessly evaluate one valid envelope and return canonical decision bytes."""

    _request, digest, normalized = _prepare(envelope)
    return _decision_bytes(normalized, digest)[0]


@dataclass(frozen=True)
class ReplayRecord:
    """One immutable committed delivery; request bytes are omitted from repr."""

    sequence: int
    delivery_id: str
    request_digest: str
    decision_bytes: bytes
    verdict: str
    node_order: tuple[str, ...]
    request_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class ReplayResult:
    """A committed or replayed result; only a new commit requests emission."""

    status: str
    delivery_id: str
    request_digest: str
    decision_bytes: bytes
    sequence: int

    @property
    def duplicate(self) -> bool:
        return self.status == REPLAYED

    @property
    def should_emit(self) -> bool:
        return self.status == COMMITTED

    @property
    def committed(self) -> bool:
        return self.status == COMMITTED


class ReplayGuard:
    """Bounded single-commit ledger with conflict detection and crash recovery."""

    def __init__(self) -> None:
        self._records: dict[str, ReplayRecord] = {}

    @property
    def records(self) -> tuple[ReplayRecord, ...]:
        return tuple(sorted(self._records.values(), key=lambda record: record.sequence))

    @property
    def record_count(self) -> int:
        return len(self._records)

    @property
    def decision_count(self) -> int:
        return len(self._records)

    @property
    def abstention_count(self) -> int:
        return sum(record.verdict == ABSTAIN for record in self._records.values())

    def submit(self, envelope: Any) -> ReplayResult:
        """Commit once, replay identical bytes, or reject a conflicting payload."""

        request_bytes, digest, normalized = _prepare(envelope)
        delivery_id = normalized["delivery_id"]
        recorded = self._records.get(delivery_id)
        if recorded is not None:
            if recorded.request_digest != digest:
                raise ReplayConflict(delivery_id, recorded.request_digest, digest)
            return ReplayResult(
                REPLAYED,
                delivery_id,
                digest,
                recorded.decision_bytes,
                recorded.sequence,
            )

        if len(self._records) >= MAX_REPLAY_RECORDS:
            raise ReplayCapacityError(
                "REPLAY_CAPACITY",
                "delivery_id",
                f"At most {MAX_REPLAY_RECORDS} committed records are accepted.",
            )
        decision_bytes, verdict, node_order = _decision_bytes(normalized, digest)
        record = ReplayRecord(
            sequence=len(self._records),
            delivery_id=delivery_id,
            request_digest=digest,
            decision_bytes=decision_bytes,
            verdict=verdict,
            node_order=node_order,
            request_bytes=request_bytes,
        )
        # Commit precedes returning a result: a crash after this point is replay-safe.
        self._records[delivery_id] = record
        return ReplayResult(
            COMMITTED, delivery_id, digest, decision_bytes, record.sequence
        )

    deliver = submit

    @classmethod
    def recover(cls, records: Iterable[ReplayRecord]) -> "ReplayGuard":
        """Rebuild and verify a ledger after a simulated crash/restart.

        Recovery is intentionally from immutable committed records rather than
        from an acknowledgement: an acknowledgement may have been lost.  Every
        request is re-evaluated and every complete record must match exactly.
        """

        if type(records) not in (list, tuple):
            raise TypeError("records must be a list or tuple of ReplayRecord instances")
        if len(records) > MAX_REPLAY_RECORDS:
            raise ReplayRecoveryError(
                "RECOVERY_FAILED", "records", "Too many committed records."
            )
        guard = cls()
        for expected_sequence, record in enumerate(records):
            if type(record) is not ReplayRecord:
                raise TypeError("records must contain only ReplayRecord instances")
            if type(record.sequence) is not int or record.sequence != expected_sequence:
                raise ReplayRecoveryError(
                    "RECOVERY_FAILED",
                    f"records[{expected_sequence}].sequence",
                    "Committed sequence is not contiguous.",
                )
            try:
                envelope = json.loads(
                    record.request_bytes.decode("utf-8"),
                    object_pairs_hook=_object_without_duplicate_keys,
                    parse_constant=_reject_json_constant,
                )
                result = guard.submit(envelope)
                actual = guard._records.get(record.delivery_id)
                if result.status != COMMITTED or actual != record:
                    raise ReplayRecoveryError(
                        "RECOVERY_FAILED",
                        f"records[{expected_sequence}]",
                        "Recovered request, decision, or ordering differs.",
                    )
            except ReplayRecoveryError:
                raise
            except (ValueError, TypeError, UnicodeError, AttributeError) as exc:
                raise ReplayRecoveryError(
                    "RECOVERY_FAILED",
                    f"records[{expected_sequence}]",
                    "Committed record cannot be deterministically recovered.",
                ) from exc
        return guard


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


__all__ = [
    "ABSTAIN",
    "COMMITTED",
    "DECISION_SCHEMA_VERSION",
    "LINEAGE_ADMITTED",
    "MAX_CANDIDATE_TEXT_LENGTH",
    "MAX_DELIVERY_ID_LENGTH",
    "MAX_EVIDENCE_ITEMS",
    "MAX_LINEAGE_NODES",
    "MAX_LINEAGE_VALUE_LENGTH",
    "MAX_NUMBER_DIGITS",
    "MAX_REPLAY_RECORDS",
    "MAX_REQUEST_BYTES",
    "MAX_SUPPORTS",
    "NOT_EXECUTED",
    "REPLAYED",
    "REQUEST_SCHEMA_VERSION",
    "ReplayCapacityError",
    "ReplayConflict",
    "ReplayGuard",
    "ReplayGuardError",
    "ReplayRecord",
    "ReplayRecoveryError",
    "ReplayResult",
    "SchemaError",
    "canonicalize_envelope",
    "envelope_from_candidate",
    "evaluate_envelope",
    "validate_envelope",
]
