"""Rollback-safe source freshness watermark and argument lineage recovery.

Synthetic local DEV candidate for M02 (refs PRODUCT:F07, PRODUCT:F08,
PRODUCT:F09), sitting beside ``source_freshness`` and
``preflight1/argument_lineage`` and following their conventions: fail-closed
reason codes, bounded inputs, immutable dataclasses, explicit timezone-aware
UTC timestamps and no wall clock, filesystem, network or external process.

Three boundaries are deliberately explicit:

* ``plan_append`` is an all-or-nothing transaction over an immutable
  ``FreshnessStore``.  Any rejected proposal returns the *exact store the
  caller supplied*, so a stale-source or clock-skew rejection structurally
  restores the prior freshness watermark and the prior lineage record chain.
  Nothing is mutated, so no half-advanced state can exist.

* Every committed lineage record is a self-verifying journal line
  (``encode_lineage_entry``): a canonical JSON payload terminated by ``\x1e``
  and suffixed with the SHA-256 digest recomputed from that canonical payload.
  A truncated, re-encoded or edited line can never re-verify.

* ``recover`` trusts only the longest valid prefix of a journal.  The first
  failure and everything after it are quarantined with a reason and are never
  admitted as provenance, never advance the freshness watermark, and never
  extend the lineage chain.  Sequence gaps, prev-digest mismatches, duplicate
  sequence numbers, non-monotonic observations, tampered digests, corrupt or
  malformed payloads and (when a reference time is supplied) future
  observations are all fail-closed quarantines.

The freshness watermark is the observation time of the newest committed
lineage record; it advances only through an accepted ``plan_append`` or a
recovery prefix that itself passed the monotonic and optional reference-time
guards.  Like ``source_freshness``, the caller supplies the reference time;
this module never reads a clock.

Scope: pure standard library, no I/O, no model, no authority granted.  A
recovered store is a value a separate admitted integration may consume; it is
not a production or runtime qualification.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import islice
from typing import TypeAlias

SCHEMA_VERSION = "jarvis.rollback-freshness-lineage.v27"

COMMITTED = "COMMITTED"
REJECTED_ROLLED_BACK = "REJECTED_ROLLED_BACK"

MAX_IDENTIFIER_LENGTH = 128
MAX_TIMESTAMP_LENGTH = 64
MAX_PROPOSALS_PER_APPEND = 64
MAX_LINEAGE_ENTRIES = 256
MAX_JOURNAL_LINES = MAX_LINEAGE_ENTRIES + MAX_PROPOSALS_PER_APPEND

TimeInput: TypeAlias = datetime | str | None

_RECORD_TERMINATOR = "\x1e"
_ENTRY_KEYS = frozenset(
    {"seq", "source", "revision", "digest", "observed_at", "prev_digest"}
)
_STATUSES = frozenset({COMMITTED, REJECTED_ROLLED_BACK})
_DIGEST_HEX = frozenset("0123456789abcdef")


def _validate_token(name: str, value: object, limit: int) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > limit
        or value != value.strip()
    ):
        raise ValueError(
            f"{name} must be a non-empty, trimmed string of at most {limit} chars"
        )


def _is_digest(value: object) -> bool:
    return (
        type(value) is str
        and len(value) == 64
        and all(character in _DIGEST_HEX for character in value)
    )


def _parse_time(value: TimeInput, field_name: str) -> datetime | None:
    """Normalize an explicit timezone-aware time to UTC; ``None`` stays None."""

    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        if type(value) is not str or not value or len(value) > MAX_TIMESTAMP_LENGTH:
            raise ValueError(f"invalid {field_name}")
        text = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"invalid {field_name}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field_name} requires an explicit timezone")
    return parsed.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class FreshnessProposal:
    """One offered source observation; content and authority stay upstream."""

    source: str
    revision: str
    digest: str
    observed_at: TimeInput

    def __post_init__(self) -> None:
        _validate_token("source", self.source, MAX_IDENTIFIER_LENGTH)
        _validate_token("revision", self.revision, MAX_IDENTIFIER_LENGTH)
        if not _is_digest(self.digest):
            raise ValueError("digest must be 64 lowercase hex characters")


@dataclass(frozen=True)
class LineageRecord:
    """A committed journal entry whose digest seals its exact canonical form."""

    seq: int
    source: str
    revision: str
    digest: str
    observed_at: str
    prev_digest: str | None
    record_digest: str

    def __post_init__(self) -> None:
        if type(self.seq) is not int or self.seq < 1:
            raise ValueError("seq must be a positive integer")
        _validate_token("source", self.source, MAX_IDENTIFIER_LENGTH)
        _validate_token("revision", self.revision, MAX_IDENTIFIER_LENGTH)
        if not _is_digest(self.digest):
            raise ValueError("digest must be 64 lowercase hex characters")
        if self.prev_digest is not None and not _is_digest(self.prev_digest):
            raise ValueError("prev_digest must be None or 64 lowercase hex characters")
        _validate_token("observed_at", self.observed_at, MAX_TIMESTAMP_LENGTH)
        if _parse_time(self.observed_at, "observed_at") is None:
            raise ValueError("observed_at is required")
        if not _is_digest(self.record_digest) or (
            self.record_digest != compute_record_digest(self)
        ):
            raise ValueError("record_digest does not seal this lineage record")


def _entry_payload(record: LineageRecord) -> dict:
    return {
        "seq": record.seq,
        "source": record.source,
        "revision": record.revision,
        "digest": record.digest,
        "observed_at": record.observed_at,
        "prev_digest": record.prev_digest,
    }


def _canonical_json(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def compute_record_digest(record: LineageRecord) -> str:
    """Deterministic seal over the canonical entry payload of one record."""

    canonical = _canonical_json(_entry_payload(record))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_lineage_record(
    *,
    seq: int,
    source: str,
    revision: str,
    digest: str,
    observed_at: TimeInput,
    prev_digest: str | None,
) -> LineageRecord:
    """Validate inputs, normalize the observation to UTC and seal the record."""

    normalized = _parse_time(observed_at, "observed_at")
    if normalized is None:
        raise ValueError("observed_at is required")
    provisional = LineageRecord.__new__(LineageRecord)
    object.__setattr__(provisional, "seq", seq)
    object.__setattr__(provisional, "source", source)
    object.__setattr__(provisional, "revision", revision)
    object.__setattr__(provisional, "digest", digest)
    object.__setattr__(provisional, "observed_at", _format_time(normalized))
    object.__setattr__(provisional, "prev_digest", prev_digest)
    object.__setattr__(provisional, "record_digest", compute_record_digest(provisional))
    provisional.__post_init__()
    return provisional


@dataclass(frozen=True)
class FreshnessStore:
    """Immutable watermark + committed lineage; every state is fully valid."""

    watermark: str | None
    lineage: tuple[LineageRecord, ...] = ()

    def __post_init__(self) -> None:
        if type(self.lineage) is not tuple:
            raise TypeError("lineage must be a tuple of LineageRecord")
        if len(self.lineage) > MAX_LINEAGE_ENTRIES:
            raise ValueError(f"at most {MAX_LINEAGE_ENTRIES} lineage entries are kept")
        if self.watermark is not None:
            _validate_token("watermark", self.watermark, MAX_TIMESTAMP_LENGTH)
        expected_seq = 1
        expected_prev: str | None = None
        previous: datetime | None = None
        for record in self.lineage:
            if not isinstance(record, LineageRecord):
                raise TypeError("lineage must contain only LineageRecord instances")
            if record.seq != expected_seq:
                raise ValueError("lineage sequence must be contiguous and start at 1")
            if record.prev_digest != expected_prev:
                raise ValueError("lineage prev_digest chain is broken")
            observed = _parse_time(record.observed_at, "observed_at")
            if previous is not None and observed <= previous:
                raise ValueError("lineage observations must strictly increase")
            previous = observed
            expected_seq += 1
            expected_prev = record.record_digest
        last = self.lineage[-1].observed_at if self.lineage else None
        if self.watermark != last:
            raise ValueError("watermark must match the newest committed lineage record")

    @classmethod
    def genesis(cls) -> "FreshnessStore":
        return cls(watermark=None, lineage=())

    @property
    def head_digest(self) -> str | None:
        return self.lineage[-1].record_digest if self.lineage else None

    @property
    def next_seq(self) -> int:
        return self.lineage[-1].seq + 1 if self.lineage else 1


@dataclass(frozen=True)
class FreshnessCommit:
    """Outcome of one append attempt; a rejection carries the untouched store."""

    status: str
    store: FreshnessStore
    records: tuple[LineageRecord, ...] = ()
    reason: str | None = None
    rejected_index: int | None = None

    def __post_init__(self) -> None:
        if self.status not in _STATUSES:
            raise ValueError("status must be COMMITTED or REJECTED_ROLLED_BACK")
        if not isinstance(self.store, FreshnessStore):
            raise TypeError("store must be a FreshnessStore")
        if type(self.records) is not tuple or any(
            not isinstance(record, LineageRecord) for record in self.records
        ):
            raise TypeError("records must be a tuple of LineageRecord")
        if self.status is REJECTED_ROLLED_BACK:
            if self.records:
                raise ValueError("a rolled-back commit must carry no records")
            if self.reason is None:
                raise ValueError("a rolled-back commit must carry a reason")


def _rejected(
    store: FreshnessStore, reason: str, rejected_index: int | None = None
) -> FreshnessCommit:
    return FreshnessCommit(
        status=REJECTED_ROLLED_BACK,
        store=store,
        reason=reason,
        rejected_index=rejected_index,
    )


def plan_append(
    store: FreshnessStore,
    proposals: Iterable[FreshnessProposal],
    *,
    reference_time: TimeInput,
) -> FreshnessCommit:
    """Attempt one all-or-nothing freshness/lineage append.

    The caller supplies the explicit reference time (this module never reads a
    wall clock).  Every proposal must carry a timezone-aware observation that
    is neither beyond the reference time (clock skew guard: a future
    timestamp can never advance the watermark) nor at/behind the current
    watermark (a stale source can never re-advance it).  The first failure
    aborts the whole batch and the returned store is exactly the store passed
    in, so the prior freshness watermark and lineage records are restored.
    """

    if not isinstance(store, FreshnessStore):
        raise TypeError("store must be a FreshnessStore")
    try:
        reference = _parse_time(reference_time, "reference_time")
    except ValueError:
        return _rejected(store, "INVALID_REFERENCE_TIME")
    if reference is None:
        return _rejected(store, "MISSING_REFERENCE_TIME")

    batch = tuple(islice(iter(proposals), MAX_PROPOSALS_PER_APPEND + 1))
    if len(batch) > MAX_PROPOSALS_PER_APPEND:
        raise ValueError(f"at most {MAX_PROPOSALS_PER_APPEND} proposals per append")
    if any(not isinstance(proposal, FreshnessProposal) for proposal in batch):
        raise TypeError("proposals must contain only FreshnessProposal instances")

    work = _parse_time(store.watermark, "watermark")
    for index, proposal in enumerate(batch):
        try:
            observed = _parse_time(proposal.observed_at, "observed_at")
        except ValueError:
            return _rejected(store, "INVALID_OBSERVATION_TIME", index)
        if observed is None:
            return _rejected(store, "MISSING_OBSERVATION_TIME", index)
        if observed > reference:
            return _rejected(store, "FUTURE_OBSERVATION", index)
        if work is not None and observed <= work:
            return _rejected(store, "STALE_OBSERVATION", index)
        work = observed

    if len(store.lineage) + len(batch) > MAX_LINEAGE_ENTRIES:
        return _rejected(store, "LINEAGE_CAPACITY_EXCEEDED")

    records: list[LineageRecord] = []
    seq = store.next_seq
    prev = store.head_digest
    for proposal in batch:
        observed = _parse_time(proposal.observed_at, "observed_at")
        record = build_lineage_record(
            seq=seq,
            source=proposal.source,
            revision=proposal.revision,
            digest=proposal.digest,
            observed_at=observed,
            prev_digest=prev,
        )
        records.append(record)
        seq += 1
        prev = record.record_digest

    advanced = FreshnessStore(
        watermark=records[-1].observed_at if records else store.watermark,
        lineage=store.lineage + tuple(records),
    )
    return FreshnessCommit(status=COMMITTED, store=advanced, records=tuple(records))


def encode_lineage_entry(record: LineageRecord) -> str:
    """Serialize one committed record as a self-verifying journal line."""

    if not isinstance(record, LineageRecord):
        raise TypeError("record must be a LineageRecord")
    return (
        _canonical_json(_entry_payload(record))
        + _RECORD_TERMINATOR
        + record.record_digest
    )


def encode_append_lines(commit: FreshnessCommit) -> tuple[str, ...]:
    """Journal lines for an accepted commit; a rolled-back commit has none."""

    if not isinstance(commit, FreshnessCommit):
        raise TypeError("commit must be a FreshnessCommit")
    if commit.status is not COMMITTED:
        raise ValueError("a rolled-back commit has no journal lines")
    return tuple(encode_lineage_entry(record) for record in commit.records)


@dataclass(frozen=True)
class Quarantine:
    """One journal line refused admission; index locates it in the journal."""

    index: int
    reason: str

    def __post_init__(self) -> None:
        if type(self.index) is not int or self.index < 0:
            raise ValueError("index must be a non-negative integer")
        _validate_token("reason", self.reason, 64)


@dataclass(frozen=True)
class RecoveryReport:
    """Recovered store plus the complete quarantine accounting for one journal."""

    store: FreshnessStore
    committed: tuple[LineageRecord, ...]
    quarantined: tuple[Quarantine, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.store, FreshnessStore):
            raise TypeError("store must be a FreshnessStore")
        if type(self.committed) is not tuple or any(
            not isinstance(record, LineageRecord) for record in self.committed
        ):
            raise TypeError("committed must be a tuple of LineageRecord")
        if type(self.quarantined) is not tuple or any(
            not isinstance(item, Quarantine) for item in self.quarantined
        ):
            raise TypeError("quarantined must be a tuple of Quarantine")

    @property
    def fully_recovered(self) -> bool:
        return not self.quarantined


def _classify_line(
    line: str,
    *,
    expected_seq: int,
    head: str | None,
    watermark: datetime | None,
    reference: datetime | None,
) -> tuple[LineageRecord | None, str | None]:
    terminator = line.find(_RECORD_TERMINATOR)
    if terminator < 0:
        return None, "TRUNCATED_ENTRY"
    payload_text, tail = line[:terminator], line[terminator + 1 :]
    if not _is_digest(tail):
        return None, "TRUNCATED_ENTRY"
    try:
        payload = json.loads(payload_text)
    except ValueError:
        return None, "CORRUPT_ENTRY"
    if type(payload) is not dict or set(payload) != _ENTRY_KEYS:
        return None, "MALFORMED_ENTRY"
    seq = payload["seq"]
    if type(seq) is not int or seq < 1:
        return None, "MALFORMED_ENTRY"
    if seq != expected_seq:
        return None, "SEQ_DISCONTINUITY"
    if payload["prev_digest"] != head:
        return None, "PREV_DIGEST_MISMATCH"
    try:
        record = build_lineage_record(
            seq=seq,
            source=payload["source"],
            revision=payload["revision"],
            digest=payload["digest"],
            observed_at=payload["observed_at"],
            prev_digest=payload["prev_digest"],
        )
    except (TypeError, ValueError):
        return None, "MALFORMED_ENTRY"
    if _canonical_json(_entry_payload(record)) != payload_text:
        return None, "CORRUPT_ENTRY"
    if hashlib.sha256(payload_text.encode("utf-8")).hexdigest() != tail:
        return None, "TAMPERED_RECORD"
    observed = _parse_time(record.observed_at, "observed_at")
    if reference is not None and observed > reference:
        return None, "FUTURE_BEYOND_REFERENCE"
    if watermark is not None and observed <= watermark:
        return None, "NON_MONOTONIC_WATERMARK"
    return record, None


def recover(
    raw_lines: Iterable[str],
    *,
    base: FreshnessStore | None = None,
    reference_time: TimeInput = None,
) -> RecoveryReport:
    """Re-admit the longest valid journal prefix after a restart.

    Lines are consumed in order.  A complete line re-verifies its canonical
    payload against its digest suffix and must continue the sequence, the
    prev-digest chain and the strictly increasing observations.  When
    ``reference_time`` is supplied, a line beyond it is quarantined, so clock
    skew that slipped into a journal still cannot advance the watermark.

    The first failing line and every later line are quarantined and never
    become provenance: they are absent from the recovered lineage, watermark
    and chain.  ``base`` lets recovery continue an already-known prefix;
    passing it means the journal holds only the suffix written after it.
    An invalid ``reference_time`` raises instead of silently skipping the
    clock guard.
    """

    lines = tuple(raw_lines)
    if any(type(line) is not str for line in lines):
        raise TypeError("journal lines must be strings")
    if len(lines) > MAX_JOURNAL_LINES:
        raise ValueError(f"at most {MAX_JOURNAL_LINES} journal lines are accepted")
    if base is None:
        base = FreshnessStore.genesis()
    elif not isinstance(base, FreshnessStore):
        raise TypeError("base must be a FreshnessStore or None")
    reference = _parse_time(reference_time, "reference_time")

    expected_seq = base.next_seq
    head = base.head_digest
    watermark = _parse_time(base.watermark, "watermark")
    committed: list[LineageRecord] = []
    quarantined: list[Quarantine] = []
    broken = False

    for index, line in enumerate(lines):
        if broken:
            quarantined.append(Quarantine(index, "AFTER_DISCONTINUITY"))
            continue
        record, reason = _classify_line(
            line,
            expected_seq=expected_seq,
            head=head,
            watermark=watermark,
            reference=reference,
        )
        if reason is not None or record is None:
            broken = True
            quarantined.append(Quarantine(index, reason or "UNCLASSIFIED_ENTRY"))
            continue
        committed.append(record)
        expected_seq += 1
        head = record.record_digest
        watermark = _parse_time(record.observed_at, "observed_at")

    store = FreshnessStore(
        watermark=_format_time(watermark) if watermark is not None else None,
        lineage=base.lineage + tuple(committed),
    )
    return RecoveryReport(
        store=store,
        committed=tuple(committed),
        quarantined=tuple(quarantined),
    )


__all__ = [
    "COMMITTED",
    "FreshnessCommit",
    "FreshnessProposal",
    "FreshnessStore",
    "LineageRecord",
    "MAX_IDENTIFIER_LENGTH",
    "MAX_JOURNAL_LINES",
    "MAX_LINEAGE_ENTRIES",
    "MAX_PROPOSALS_PER_APPEND",
    "Quarantine",
    "REJECTED_ROLLED_BACK",
    "RecoveryReport",
    "SCHEMA_VERSION",
    "TimeInput",
    "build_lineage_record",
    "compute_record_digest",
    "encode_append_lines",
    "encode_lineage_entry",
    "plan_append",
    "recover",
]
