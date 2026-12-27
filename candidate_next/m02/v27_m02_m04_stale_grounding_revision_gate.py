"""M02→M04 stale grounding revision rejection gate (PRODUCT:F02, PRODUCT:F04).

Contract
--------
* **M02 emission** — every grounding item leaves M02 retrieval carrying the
  source revision it was retrieved at (``source_revision``) and the SHA-256
  content hash of the retrieved text (``content_hash``); see
  ``emit_grounding_item``.
* **M04 acceptance gate** — before any item is accepted, M04 re-verifies it
  against the live source registry (``evaluate_grounding_item``,
  ``accept_after_gate``):
    - missing, malformed or internally inconsistent provenance ⇒ ``ABSTAINED``
      — M04 abstains instead of silently accepting;
    - a revision or content hash that no longer matches the live source ⇒
      ``REJECTED`` — a stale citation is refused before acceptance;
    - only an exact match of *both* the revision and the content hash ⇒
      ``ACCEPTED``.
* **Connected chat journey** — ``run_chat_journey`` walks M02 retrieval items
  through the M04 gate, records one provenance decision per item, and reports
  a measurable ``regression_count`` of the current candidate against the live
  source (0 exactly when every item is accepted).
* **No waiver** — ``attempt`` (a retry) and ``cached_provenance`` (a previously
  recorded decision) are recorded in the provenance decision but never honored:
  a stale citation cannot be waived by retry or by cached provenance.  Every
  call re-verifies live, and frozen records cannot be rewritten.

Pure standard library, no I/O, no network, no wall clock, no model call, no
authority grant, no production mutation.  All inputs are bounded and every
unverifiable value fails closed.  Scope: isolated M02 DEV candidate for local
decision metadata — not a product qualification claim.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
import re
from itertools import islice
from typing import TypeAlias

GATE_SCHEMA_VERSION = "v27-m02-m04-stale-grounding-revision-gate"

# Decisions recorded by the M04 gate.
ACCEPTED = "accepted"
REJECTED = "rejected"
ABSTAINED = "abstained"

# Provenance decision reasons.
REASON_FRESH = "REVISION_AND_HASH_MATCH_LIVE_SOURCE"
REASON_STALE_REVISION = "SOURCE_REVISION_NO_LONGER_MATCHES_LIVE_SOURCE"
REASON_STALE_HASH = "CONTENT_HASH_NO_LONGER_MATCHES_LIVE_SOURCE"
REASON_MISSING_REVISION = "MISSING_SOURCE_REVISION"
REASON_MISSING_HASH = "MISSING_CONTENT_HASH"
REASON_MISSING_CONTENT = "MISSING_CONTENT"
REASON_MALFORMED_REVISION = "MALFORMED_SOURCE_REVISION"
REASON_MALFORMED_HASH = "MALFORMED_CONTENT_HASH"
REASON_MALFORMED_CONTENT = "MALFORMED_CONTENT"
REASON_INVALID_SOURCE_ID = "INVALID_SOURCE_ID"
REASON_LIVE_SOURCE_UNKNOWN = "LIVE_SOURCE_NOT_REGISTERED"
REASON_INCONSISTENT_HASH = "CONTENT_HASH_INCONSISTENT_WITH_CONTENT"

# Bounds.  Nothing outside them is ever evaluated.
MAX_GROUNDING_ITEMS = 32
MAX_LIVE_SOURCES = 128
MAX_ID_LENGTH = 128
MAX_REVISION_LENGTH = 128
MAX_CONTENT_BYTES = 65536

_HEX_DIGEST = re.compile(r"[0-9a-f]{64}")

DecisionInput: TypeAlias = "ProvenanceRecord | None"


@dataclass(frozen=True)
class GroundingItem:
    """M02 grounding claim: revision + content hash bound to retrieved content.

    Deliberately unvalidated: M02 emission produces well-formed items, but the
    M04 gate must be able to *see* missing or malformed fields from an
    untrusted producer and turn them into abstention instead of a constructor
    exception.  Frozen so a recorded claim cannot be rewritten after the gate.
    """

    source_id: str | None = None
    source_revision: str | None = None
    content_hash: str | None = None
    content: str | None = None


@dataclass(frozen=True)
class LiveSource:
    """Trusted current state of one source: revision and content SHA-256.

    Strictly validated at construction: the live side is the authority the gate
    compares against, so it never carries malformed provenance itself.
    """

    source_id: str
    revision: str
    content_sha256: str

    def __post_init__(self) -> None:
        _require_id(self.source_id, "source_id")
        _require_revision(self.revision, "revision")
        if (
            type(self.content_sha256) is not str
            or not _HEX_DIGEST.fullmatch(self.content_sha256)
        ):
            raise ValueError("content_sha256 must be a 64-char lowercase hex digest")


@dataclass(frozen=True)
class ProvenanceRecord:
    """One recorded M04 provenance decision for one grounding item."""

    decision: str
    reason: str
    source_id: str | None
    item_revision: str | None
    item_hash: str | None
    live_revision: str | None
    live_hash: str | None
    attempt: int
    cached_waiver_ignored: bool

    @property
    def accepted(self) -> bool:
        return self.decision == ACCEPTED

    @property
    def rejected(self) -> bool:
        return self.decision == REJECTED

    @property
    def abstained(self) -> bool:
        return self.decision == ABSTAINED


@dataclass(frozen=True)
class JourneyReport:
    """Connected chat journey result: provenance decisions + regression count.

    ``regression_count`` is measurable and live-sourced: every item the gate
    could not accept against the current live source (stale citation or
    unverifiable provenance) counts as one regression of the current
    candidate.  A fresh candidate reports exactly 0.
    """

    records: tuple[ProvenanceRecord, ...]
    attempt: int

    @property
    def accepted_count(self) -> int:
        return sum(1 for record in self.records if record.decision == ACCEPTED)

    @property
    def rejected_count(self) -> int:
        return sum(1 for record in self.records if record.decision == REJECTED)

    @property
    def abstained_count(self) -> int:
        return sum(1 for record in self.records if record.decision == ABSTAINED)

    @property
    def regression_count(self) -> int:
        return len(self.records) - self.accepted_count

    @property
    def fresh(self) -> bool:
        return self.regression_count == 0

    @property
    def waivers_ignored(self) -> int:
        return sum(1 for record in self.records if record.cached_waiver_ignored)


# ---------------------------------------------------------------------------
# Strict helpers for trusted construction (M02 emission / live registry).
# ---------------------------------------------------------------------------


def _require_id(value: object, name: str = "source_id") -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a str")
    if (
        not value
        or value != value.strip()
        or len(value) > MAX_ID_LENGTH
    ):
        raise ValueError(
            f"{name} must be a non-empty, trimmed string of at most {MAX_ID_LENGTH} chars"
        )


def _require_revision(value: object, name: str = "source_revision") -> None:
    if type(value) is not str:
        raise TypeError(f"{name} must be a str")
    if (
        not value
        or value != value.strip()
        or len(value) > MAX_REVISION_LENGTH
    ):
        raise ValueError(
            f"{name} must be a non-empty, trimmed string of at most {MAX_REVISION_LENGTH} chars"
        )


def _require_content(value: object) -> None:
    if type(value) is not str:
        raise TypeError("content must be a str")
    if not value.strip():
        raise ValueError("content must not be empty")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise ValueError("content must be valid UTF-8") from exc
    if size > MAX_CONTENT_BYTES:
        raise ValueError(f"content exceeds {MAX_CONTENT_BYTES} bytes")


def content_digest(content: str) -> str:
    """SHA-256 of the UTF-8 bytes of ``content``, lowercase hex."""

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def emit_grounding_item(
    *, source_id: str, source_revision: str, content: str
) -> GroundingItem:
    """M02 side: bind retrieved content to its source revision and hash.

    Every emitted item carries both provenance fields required by the M04
    acceptance gate.  Strict: malformed input is a programming error here,
    while the same malformed *claim* seen by the gate becomes abstention.
    """

    _require_id(source_id)
    _require_revision(source_revision)
    _require_content(content)
    return GroundingItem(
        source_id=source_id,
        source_revision=source_revision,
        content_hash=content_digest(content),
        content=content,
    )


def make_live_source(*, source_id: str, revision: str, content: str) -> LiveSource:
    """Trusted registry entry for the current state of one source."""

    _require_id(source_id)
    _require_revision(revision, "revision")
    _require_content(content)
    return LiveSource(
        source_id=source_id,
        revision=revision,
        content_sha256=content_digest(content),
    )


# ---------------------------------------------------------------------------
# M04 acceptance gate.
# ---------------------------------------------------------------------------


def _validate_live_sources(live_sources: object) -> None:
    if not isinstance(live_sources, Mapping):
        raise TypeError("live_sources must be a mapping")
    if len(live_sources) > MAX_LIVE_SOURCES:
        raise ValueError(f"at most {MAX_LIVE_SOURCES} live sources are accepted")


def _validate_attempt(attempt: object) -> None:
    if type(attempt) is not int or attempt < 1:
        raise ValueError("attempt must be an integer >= 1")


def _validate_cached(cached_provenance: object) -> None:
    if cached_provenance is None:
        return
    if not isinstance(cached_provenance, ProvenanceRecord):
        raise TypeError("cached_provenance must be a ProvenanceRecord or None")


def _bounded(value: object, limit: int) -> str | None:
    if type(value) is str and 0 < len(value) <= limit:
        return value
    return None


def _record(
    decision: str,
    reason: str,
    item: GroundingItem,
    live: LiveSource | None,
    attempt: int,
    cached_provenance: ProvenanceRecord | None,
) -> ProvenanceRecord:
    claimed_hash = item.content_hash
    return ProvenanceRecord(
        decision=decision,
        reason=reason,
        source_id=_bounded(item.source_id, MAX_ID_LENGTH),
        item_revision=_bounded(item.source_revision, MAX_REVISION_LENGTH),
        item_hash=(
            claimed_hash
            if type(claimed_hash) is str and _HEX_DIGEST.fullmatch(claimed_hash)
            else None
        ),
        live_revision=live.revision if live is not None else None,
        live_hash=live.content_sha256 if live is not None else None,
        attempt=attempt,
        cached_waiver_ignored=cached_provenance is not None,
    )


def evaluate_grounding_item(
    item: GroundingItem,
    live_sources: Mapping[str, LiveSource],
    *,
    attempt: int = 1,
    cached_provenance: DecisionInput = None,
) -> ProvenanceRecord:
    """M04 gate: verify one grounding item against the live source, fail closed.

    Structural provenance problems abstain (missing revision/hash/content,
    malformed fields, internally inconsistent hash, unregistered source).  A
    structurally sound claim whose revision or content hash no longer matches
    the live source is rejected as stale — before any acceptance.  Only an
    exact match of both is accepted.  ``attempt`` and ``cached_provenance`` are
    recorded but never change the decision.
    """

    if not isinstance(item, GroundingItem):
        raise TypeError("item must be a GroundingItem")
    _validate_live_sources(live_sources)
    _validate_attempt(attempt)
    _validate_cached(cached_provenance)

    def answer(
        decision: str, reason: str, live: LiveSource | None = None
    ) -> ProvenanceRecord:
        return _record(decision, reason, item, live, attempt, cached_provenance)

    source_id = item.source_id
    if (
        type(source_id) is not str
        or not source_id
        or source_id != source_id.strip()
        or len(source_id) > MAX_ID_LENGTH
    ):
        return answer(ABSTAINED, REASON_INVALID_SOURCE_ID)

    live = live_sources.get(source_id)
    if not isinstance(live, LiveSource):
        # Fail closed: a source outside the trusted live registry is unknown,
        # never silently absent.
        return answer(ABSTAINED, REASON_LIVE_SOURCE_UNKNOWN)

    # --- structural provenance: missing/malformed ⇒ abstention ------------
    revision = item.source_revision
    if revision is None or revision == "":
        return answer(ABSTAINED, REASON_MISSING_REVISION, live)
    if (
        type(revision) is not str
        or revision != revision.strip()
        or len(revision) > MAX_REVISION_LENGTH
    ):
        return answer(ABSTAINED, REASON_MALFORMED_REVISION, live)

    content = item.content
    if content is None or content == "":
        return answer(ABSTAINED, REASON_MISSING_CONTENT, live)
    if type(content) is not str:
        return answer(ABSTAINED, REASON_MALFORMED_CONTENT, live)
    if not content.strip():
        return answer(ABSTAINED, REASON_MISSING_CONTENT, live)
    try:
        size = len(content.encode("utf-8"))
    except UnicodeEncodeError:
        return answer(ABSTAINED, REASON_MALFORMED_CONTENT, live)
    if size > MAX_CONTENT_BYTES:
        return answer(ABSTAINED, REASON_MALFORMED_CONTENT, live)

    claimed_hash = item.content_hash
    if claimed_hash is None or claimed_hash == "":
        return answer(ABSTAINED, REASON_MISSING_HASH, live)
    if type(claimed_hash) is not str or not _HEX_DIGEST.fullmatch(claimed_hash):
        return answer(ABSTAINED, REASON_MALFORMED_HASH, live)
    if content_digest(content) != claimed_hash:
        # The claim is not even self-consistent; comparing it further could
        # turn a fabricated citation into evidence.
        return answer(ABSTAINED, REASON_INCONSISTENT_HASH, live)

    # --- semantic freshness against the live source -----------------------
    if revision != live.revision:
        return answer(REJECTED, REASON_STALE_REVISION, live)
    if claimed_hash != live.content_sha256:
        return answer(REJECTED, REASON_STALE_HASH, live)

    return answer(ACCEPTED, REASON_FRESH, live)


# ---------------------------------------------------------------------------
# Connected chat journey: M02 retrieval → M04 acceptance.
# ---------------------------------------------------------------------------


def run_chat_journey(
    items: Iterable[GroundingItem],
    live_sources: Mapping[str, LiveSource],
    *,
    attempt: int = 1,
    cached_provenance: Mapping[str, ProvenanceRecord] | None = None,
) -> JourneyReport:
    """Walk M02 retrieval items through the M04 gate and record every decision.

    Acceptance happens only after each item's gate decision is recorded, so a
    stale or unverifiable item is rejected before acceptance and shows up in
    ``regression_count``.  ``cached_provenance`` (previously accepted records,
    keyed by source id) is accepted as input and ignored as authority.
    """

    _validate_attempt(attempt)
    _validate_live_sources(live_sources)
    if cached_provenance is not None and not isinstance(cached_provenance, Mapping):
        raise TypeError("cached_provenance must be a mapping or None")
    cached = cached_provenance or {}
    if any(
        type(key) is not str or not isinstance(value, ProvenanceRecord)
        for key, value in cached.items()
    ):
        raise TypeError(
            "cached_provenance must map source ids to ProvenanceRecords"
        )

    raw = tuple(islice(iter(items), MAX_GROUNDING_ITEMS + 1))
    if len(raw) > MAX_GROUNDING_ITEMS:
        raise ValueError(f"at most {MAX_GROUNDING_ITEMS} grounding items are accepted")
    if any(not isinstance(entry, GroundingItem) for entry in raw):
        raise TypeError("items must contain only GroundingItem instances")

    records = tuple(
        evaluate_grounding_item(
            entry,
            live_sources,
            attempt=attempt,
            cached_provenance=cached.get(
                entry.source_id if type(entry.source_id) is str else None
            ),
        )
        for entry in raw
    )
    return JourneyReport(records=records, attempt=attempt)


def accept_after_gate(
    items: Iterable[GroundingItem],
    live_sources: Mapping[str, LiveSource],
    *,
    attempt: int = 1,
    cached_provenance: Mapping[str, ProvenanceRecord] | None = None,
) -> tuple[tuple[GroundingItem, ...], JourneyReport]:
    """M04 acceptance: only gate-passed items, always with their decisions.

    Returns ``(accepted_items, report)``.  The accepted tuple preserves input
    order and contains exactly the items whose recorded decision is
    ``ACCEPTED``; everything else was refused *before* acceptance.
    """

    materialized = tuple(islice(iter(items), MAX_GROUNDING_ITEMS + 1))
    report = run_chat_journey(
        materialized,
        live_sources,
        attempt=attempt,
        cached_provenance=cached_provenance,
    )
    accepted = tuple(
        entry
        for entry, record in zip(materialized, report.records)
        if record.accepted
    )
    return accepted, report


__all__ = [
    "ACCEPTED",
    "ABSTAINED",
    "GATE_SCHEMA_VERSION",
    "GroundingItem",
    "JourneyReport",
    "LiveSource",
    "MAX_CONTENT_BYTES",
    "MAX_GROUNDING_ITEMS",
    "MAX_ID_LENGTH",
    "MAX_LIVE_SOURCES",
    "MAX_REVISION_LENGTH",
    "ProvenanceRecord",
    "REASON_FRESH",
    "REASON_INVALID_SOURCE_ID",
    "REASON_LIVE_SOURCE_UNKNOWN",
    "REASON_INCONSISTENT_HASH",
    "REASON_MALFORMED_CONTENT",
    "REASON_MALFORMED_HASH",
    "REASON_MALFORMED_REVISION",
    "REASON_MISSING_CONTENT",
    "REASON_MISSING_HASH",
    "REASON_MISSING_REVISION",
    "REASON_STALE_HASH",
    "REASON_STALE_REVISION",
    "REJECTED",
    "accept_after_gate",
    "content_digest",
    "emit_grounding_item",
    "evaluate_grounding_item",
    "make_live_source",
    "run_chat_journey",
]
