"""Pure, fail-closed freshness judgments for synthetic evidence references.

This adapter is deliberately upstream of fact aggregation.  It does not read
source content, reconcile fact values, emit alerts, or promote learning.

``valid_at`` is the inclusive validity cutoff attested by the source authority
(valid-through time), not a timestamp from which a TTL is inferred.  The
caller supplies the current version registry, the *current* ACL and the
explicit reference time.  Missing or contradictory provenance never becomes
fresh evidence.

Only accepted references are identifiable in the result.  Rejections contain
aggregate status/reason counts, so a revoked source's identity and timestamps
are not disclosed.  All inputs are bounded and no wall clock or I/O is used.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import islice
from typing import TypeAlias

MAX_SOURCE_REFS = 128
MAX_IDENTITY_LENGTH = 128
MAX_VERSION_LENGTH = 128
MAX_TIMESTAMP_LENGTH = 64

CURRENT = "current"
STALE = "stale"
CONFLICTING = "conflicting"
INACCESSIBLE = "inaccessible"

TimeInput: TypeAlias = datetime | str | None


@dataclass(frozen=True)
class SourceRef:
    """Untrusted provenance metadata; source content is intentionally absent."""

    identity: str
    version: str
    valid_at: TimeInput
    observed_at: TimeInput
    superseded: bool = False

    def __post_init__(self) -> None:
        _validate_token("identity", self.identity, MAX_IDENTITY_LENGTH)
        _validate_token("version", self.version, MAX_VERSION_LENGTH)
        if type(self.superseded) is not bool:
            raise TypeError("superseded must be a bool")


@dataclass(frozen=True)
class EvidenceRef:
    """Current, ACL-authorized reference with normalized UTC provenance."""

    identity: str
    version: str
    valid_at: str
    observed_at: str

    @property
    def status(self) -> str:
        return CURRENT


@dataclass(frozen=True)
class Rejection:
    """Aggregate rejection metadata, deliberately without a source identity."""

    status: str
    reason: str
    count: int


@dataclass(frozen=True)
class FreshnessJudgment:
    """References plus non-identifying diagnostics for rejected identities."""

    reference_time: str | None
    references: tuple[EvidenceRef, ...]
    rejections: tuple[Rejection, ...]

    @property
    def rejected_count(self) -> int:
        return sum(item.count for item in self.rejections)


@dataclass(frozen=True)
class _ParsedRef:
    ref: SourceRef
    valid_at: datetime | None
    observed_at: datetime | None
    error: str | None

    @property
    def signature(self) -> tuple[datetime | None, datetime | None, bool, str | None]:
        return (self.valid_at, self.observed_at, self.ref.superseded, self.error)


def _validate_token(name: str, value: object, limit: int) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > limit
        or value != value.strip()
    ):
        raise ValueError(f"{name} must be a non-empty, trimmed string of at most {limit} chars")


def _parse_time(value: TimeInput, field: str) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        if type(value) is not str or not value or len(value) > MAX_TIMESTAMP_LENGTH:
            raise ValueError(f"invalid {field}")
        text = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"invalid {field}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} requires an explicit timezone")
    return parsed.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_ref(ref: SourceRef) -> _ParsedRef:
    valid_at = None
    observed_at = None
    error = None
    try:
        valid_at = _parse_time(ref.valid_at, "valid_at")
    except ValueError:
        error = "INVALID_VALIDITY_CUTOFF"
    try:
        observed_at = _parse_time(ref.observed_at, "observed_at")
    except ValueError:
        error = error or "INVALID_OBSERVATION_TIME"
    return _ParsedRef(ref, valid_at, observed_at, error)


def _bounded_inputs(
    sources: Iterable[SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
) -> tuple[SourceRef, ...]:
    if not isinstance(current_versions, Mapping) or not isinstance(current_acl, Mapping):
        raise TypeError("current_versions and current_acl must be mappings")
    refs = tuple(islice(iter(sources), MAX_SOURCE_REFS + 1))
    if (
        len(refs) > MAX_SOURCE_REFS
        or len(current_versions) > MAX_SOURCE_REFS
        or len(current_acl) > MAX_SOURCE_REFS
    ):
        raise ValueError(f"at most {MAX_SOURCE_REFS} references/registry entries are accepted")
    if any(not isinstance(ref, SourceRef) for ref in refs):
        raise TypeError("sources must contain only SourceRef instances")
    return refs


def judge_source_freshness(
    sources: Iterable[SourceRef],
    *,
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: TimeInput,
) -> FreshnessJudgment:
    """Select current evidence using trusted registries and an explicit cutoff.

    The current ACL is allow-by-explicit-``True``.  A version mismatch is stale;
    there is no attempt to infer a latest version from labels or timestamps.
    Two non-identical records for the same identity *and* version conflict and
    suppress that identity.  Distinct historical versions are permitted.

    ``conflicting`` also covers malformed or underspecified provenance.  It is
    a fail-closed decision, not a claim that two sources actively disagree.
    """

    refs = _bounded_inputs(sources, current_versions, current_acl)
    try:
        reference = _parse_time(reference_time, "reference_time")
        reference_error = "MISSING_REFERENCE_TIME" if reference is None else None
    except ValueError:
        reference = None
        reference_error = "INVALID_REFERENCE_TIME"

    grouped: dict[str, list[SourceRef]] = {}
    for ref in refs:
        grouped.setdefault(ref.identity, []).append(ref)

    accepted: list[EvidenceRef] = []
    rejected: Counter[tuple[str, str]] = Counter()

    for identity in sorted(grouped):
        group = grouped[identity]

        # Authorization is checked before parsing or comparing source claims.
        if current_acl.get(identity) is not True:
            rejected[(INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED")] += 1
            continue
        if reference_error is not None:
            rejected[(CONFLICTING, reference_error)] += 1
            continue

        parsed_by_version: dict[str, list[_ParsedRef]] = {}
        for ref in group:
            parsed_by_version.setdefault(ref.version, []).append(_parse_ref(ref))

        if any(
            len({candidate.signature for candidate in candidates}) > 1
            for candidates in parsed_by_version.values()
        ):
            rejected[(CONFLICTING, "CONTRADICTORY_SAME_ID_VERSION")] += 1
            continue

        current_version = current_versions.get(identity)
        if (
            type(current_version) is not str
            or not current_version
            or len(current_version) > MAX_VERSION_LENGTH
            or current_version != current_version.strip()
        ):
            rejected[(CONFLICTING, "CURRENT_VERSION_UNKNOWN")] += 1
            continue

        candidates = parsed_by_version.get(current_version)
        if not candidates:
            rejected[(STALE, "CURRENT_VERSION_NOT_PRESENT")] += 1
            continue

        candidate = candidates[0]
        if candidate.error is not None:
            rejected[(CONFLICTING, candidate.error)] += 1
            continue
        if candidate.ref.superseded:
            rejected[(STALE, "EXPLICITLY_SUPERSEDED")] += 1
            continue
        if candidate.valid_at is None:
            rejected[(STALE, "MISSING_VALIDITY_CUTOFF")] += 1
            continue
        if candidate.observed_at is None:
            rejected[(CONFLICTING, "MISSING_OBSERVATION_TIME")] += 1
            continue
        if candidate.observed_at > reference:
            rejected[(CONFLICTING, "FUTURE_OBSERVATION")] += 1
            continue
        if candidate.valid_at < reference:
            rejected[(STALE, "VALIDITY_CUTOFF_PASSED")] += 1
            continue

        accepted.append(
            EvidenceRef(
                identity=identity,
                version=current_version,
                valid_at=_format_time(candidate.valid_at),
                observed_at=_format_time(candidate.observed_at),
            )
        )

    diagnostics = tuple(
        Rejection(status, reason, count)
        for (status, reason), count in sorted(rejected.items())
    )
    return FreshnessJudgment(
        reference_time=None if reference is None else _format_time(reference),
        references=tuple(accepted),
        rejections=diagnostics,
    )


def select_current_evidence(
    sources: Iterable[SourceRef],
    *,
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: TimeInput,
) -> tuple[EvidenceRef, ...]:
    """Convenience boundary whose entire output is authorized evidence refs."""

    return judge_source_freshness(
        sources,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    ).references


__all__ = [
    "CONFLICTING",
    "CURRENT",
    "EvidenceRef",
    "FreshnessJudgment",
    "INACCESSIBLE",
    "MAX_SOURCE_REFS",
    "Rejection",
    "STALE",
    "SourceRef",
    "judge_source_freshness",
    "select_current_evidence",
]
