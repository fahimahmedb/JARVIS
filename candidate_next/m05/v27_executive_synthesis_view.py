"""M05 DEV candidate (V27) - mobile executive synthesis projector R13-R20.

Answers one executive question from a ledger/roadmap telemetry snapshot:
"what is verified, what is only an isolated candidate, what is pending, and
what is UNKNOWN right now?" Nothing else. The produced view keeps four
strictly separated sections - verified facts, isolated candidates, pending
items, UNKNOWN states - and is meant for the private M05 mobile surface
(``deploy/conversation`` family: ``app.js`` renders plain text lines,
``roadmap.json`` lists the R13-R20 criteria for M05). Reference surfaces are
read-only here: nothing in this module renders HTML, opens a route, mutates
production or serves anything.

Hard rules taken from the acceptance criteria (fail closed):

  * Isolated candidates are never merged into production-qualified counters:
    the counters are declared telemetry, each declared value must equal the
    derived per-section count, and a request to fold candidates into verified
    counts (``merge_candidates_into_verified`` / item ``count_as_verified``
    or ``production_qualified``) is refused with ``MERGE_NOT_ADMITTED``.
  * Exact timestamps and source SHAs are preserved verbatim: every rendered
    line echoes the original ``observed_at`` literal and the full
    ``source_sha`` exactly as supplied. A demoted UNKNOWN line keeps the
    original timestamp too.
  * Zero fabricated ETA or completion percentages: the view has no ETA or
    percentage field at all, snapshot-level or item-level fields such as
    ``eta`` / ``completion_percent`` are refused with
    ``FABRICATION_NOT_ADMITTED``, and no scaffold line ever contains a
    percentage or a forecast. Only source-supplied item text passes through.
  * Stale-data warnings can never be dropped: a snapshot requesting
    suppression (``suppress_stale_warnings``) is refused; when any entry
    exceeds the freshness bound, a warning line is rendered by construction.
  * Explicit UNKNOWN: entries whose telemetry timestamp exceeds the freshness
    bound, whose timestamp is missing or unreadable, or whose verified source
    SHA is missing are rendered in the UNKNOWN section with the original
    status noted; a declared counters section missing a category renders that
    counter as ``UNKNOWN`` instead of a fabricated number.

Out of scope (documented, not implemented): model inference, scheduling,
network, persistence, authentication, roadmap/ledger production. DEV
candidate only; pure standard library; deterministic (shuffled item order
renders identically).

Refusals (``Refusal.reason``), judged in this documented precedence order,
the first reason raised being the reported one:

  1. ``INPUT_INVALID``                 - malformed snapshot, item or bound,
  2. ``MERGE_NOT_ADMITTED``            - request to fold candidates into
                                          production-qualified counters,
  3. ``STALE_SUPPRESSION_NOT_ADMITTED``- request to drop stale warnings,
  4. ``FABRICATION_NOT_ADMITTED``      - request to carry ETA/completion
                                          percentages,
  5. ``MISMATCH``                      - declared counters contradict the
                                          derived section counts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
import re

SCHEMA = "V27-M05-EXECUTIVE-SYNTHESIS-VIEW/1"

CRITERIA = tuple(f"R{n}" for n in range(13, 21))
CRITERION_INDEX = {name: i for i, name in enumerate(CRITERIA)}

KIND_VERIFIED = "verified"
KIND_CANDIDATE = "candidate"
KIND_PENDING = "pending"
ADMITTED_KINDS = (KIND_VERIFIED, KIND_CANDIDATE, KIND_PENDING)

UNKNOWN_REASON_STALE = "télémétrie périmée"
UNKNOWN_REASON_NO_TIME = "horodatage absent"
UNKNOWN_REASON_BAD_TIME = "horodatage illisible"
UNKNOWN_REASON_NO_SHA = "SHA source absent"

INPUT_INVALID = "INPUT_INVALID"
MERGE_NOT_ADMITTED = "MERGE_NOT_ADMITTED"
STALE_SUPPRESSION_NOT_ADMITTED = "STALE_SUPPRESSION_NOT_ADMITTED"
FABRICATION_NOT_ADMITTED = "FABRICATION_NOT_ADMITTED"
MISMATCH = "MISMATCH"
REASONS = (
    INPUT_INVALID,
    MERGE_NOT_ADMITTED,
    STALE_SUPPRESSION_NOT_ADMITTED,
    FABRICATION_NOT_ADMITTED,
    MISMATCH,
)

DEFAULT_FRESHNESS_SECONDS = 86400
MAX_ITEMS = 64
MAX_TEXT = 300
EPOCH_BOUND = 10 ** 17

SNAPSHOT_KEYS = frozenset(
    {"snapshot_id", "source_sha", "freshness_seconds", "items", "counts"}
)
ITEM_KEYS = frozenset({"criterion", "kind", "text", "observed_at", "source_sha"})
COUNT_KEYS = frozenset({KIND_VERIFIED, KIND_CANDIDATE, KIND_PENDING})

# Named-but-forbidden fields get their specific refusal reason instead of a
# generic unknown-key INPUT_INVALID, so the consumer learns the exact rule.
SNAPSHOT_FORBIDDEN = {
    "merge_candidates_into_verified": MERGE_NOT_ADMITTED,
    "merge_into_verified": MERGE_NOT_ADMITTED,
    "count_as_verified": MERGE_NOT_ADMITTED,
    "suppress_stale_warnings": STALE_SUPPRESSION_NOT_ADMITTED,
    "ignore_staleness": STALE_SUPPRESSION_NOT_ADMITTED,
    "eta": FABRICATION_NOT_ADMITTED,
    "eta_minutes": FABRICATION_NOT_ADMITTED,
    "completion_percent": FABRICATION_NOT_ADMITTED,
}
ITEM_FORBIDDEN = {
    "production_qualified": MERGE_NOT_ADMITTED,
    "merge_into_verified": MERGE_NOT_ADMITTED,
    "count_as_verified": MERGE_NOT_ADMITTED,
    "suppress_stale_warnings": STALE_SUPPRESSION_NOT_ADMITTED,
    "ignore_staleness": STALE_SUPPRESSION_NOT_ADMITTED,
    "eta": FABRICATION_NOT_ADMITTED,
    "completion_percent": FABRICATION_NOT_ADMITTED,
}

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SHA_FULL = re.compile(r"[a-f0-9]{40}|[a-f0-9]{64}")
CRITERION_SHAPE = re.compile(r"[A-Za-z0-9_.-]{1,8}")

SECTION_FACTS = "Faits vérifiés"
SECTION_CANDIDATES = "Candidats isolés (non qualifiés production)"
SECTION_PENDING = "En attente"
SECTION_UNKNOWN = "UNKNOWN"
UNKNOWN_LABEL = "UNKNOWN"


class Refusal(Exception):
    """A snapshot the projector must not synthesize, with the first reason."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Line:
    """One rendered entry: category, criterion, verbatim payload fields."""

    category: str
    criterion: str
    text: str
    kind: str
    observed_at: str  # original literal rendered verbatim, "" when absent
    source_sha: str  # full sha verbatim, "" when absent
    unknown_reason: str = ""

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "criterion": self.criterion,
            "kind": self.kind,
            "text": self.text,
            "observed_at": self.observed_at or None,
            "source_sha": self.source_sha or None,
            "unknown_reason": self.unknown_reason or None,
        }


@dataclass(frozen=True)
class View:
    """Deterministic executive summary over one snapshot."""

    snapshot_id: str
    source_sha: str
    generated_at: str
    freshness_seconds: int
    facts: tuple
    candidates: tuple
    pending: tuple
    unknowns: tuple
    out_of_range: int
    counters: dict  # category -> int or "UNKNOWN" (declared telemetry only)
    warnings: tuple
    text: str

    def render(self) -> str:
        return self.text

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA,
            "snapshot_id": self.snapshot_id,
            "source_sha": self.source_sha or None,
            "generated_at": self.generated_at,
            "freshness_seconds": self.freshness_seconds,
            "counters": dict(self.counters),
            "out_of_range": self.out_of_range,
            "facts": [line.to_dict() for line in self.facts],
            "candidates": [line.to_dict() for line in self.candidates],
            "pending": [line.to_dict() for line in self.pending],
            "unknowns": [line.to_dict() for line in self.unknowns],
            "warnings": list(self.warnings),
            "text": self.text,
        }


def _invalid() -> Refusal:
    return Refusal(INPUT_INVALID)


def _parse_epoch(value) -> float | None:
    """Epoch seconds for an admitted timestamp literal, else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return float(value) if abs(value) <= EPOCH_BOUND else None
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value) or abs(value) > EPOCH_BOUND:
            return None
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text or len(text) > 64:
            return None
        candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    return None


def _render_raw(value) -> str:
    """Verbatim rendering of an admitted timestamp literal."""
    if isinstance(value, str):
        return value
    return repr(value) if isinstance(value, float) else str(value)


def _check_text(value) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_TEXT:
        raise _invalid()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise _invalid()
    return value


def _scan_forbidden(obj: dict, table: dict) -> None:
    for key, reason in table.items():
        if key in obj:
            raise Refusal(reason)


def _validate_item(raw) -> dict:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw, ITEM_FORBIDDEN)
    if set(raw) - ITEM_KEYS:
        raise _invalid()
    if "criterion" not in raw or "kind" not in raw or "text" not in raw:
        raise _invalid()
    criterion = raw["criterion"]
    if not isinstance(criterion, str) or not CRITERION_SHAPE.fullmatch(criterion):
        raise _invalid()
    if raw["kind"] not in ADMITTED_KINDS:
        raise _invalid()
    text = _check_text(raw["text"])
    observed_at = raw.get("observed_at")
    if observed_at is not None and isinstance(observed_at, bool):
        raise _invalid()
    source_sha = raw.get("source_sha")
    if source_sha is not None and (
        not isinstance(source_sha, str) or not SHA_FULL.fullmatch(source_sha)
    ):
        raise _invalid()
    return {
        "criterion": criterion,
        "kind": raw["kind"],
        "text": text,
        "observed_at": observed_at,
        "source_sha": source_sha,
    }


def _validate_snapshot(snapshot) -> tuple:
    if not isinstance(snapshot, dict):
        raise _invalid()
    if "items" not in snapshot or not isinstance(snapshot["items"], list):
        raise _invalid()
    # Named-but-forbidden fields next: the consumer gets the exact rule.
    _scan_forbidden(snapshot, SNAPSHOT_FORBIDDEN)
    if set(snapshot) - SNAPSHOT_KEYS:
        raise _invalid()
    snapshot_id = snapshot.get("snapshot_id", "sans-identifiant")
    if not isinstance(snapshot_id, str) or not IDENT.fullmatch(snapshot_id):
        raise _invalid()
    source_sha = snapshot.get("source_sha")
    if source_sha is not None and (
        not isinstance(source_sha, str) or not SHA_FULL.fullmatch(source_sha)
    ):
        raise _invalid()
    freshness = snapshot.get("freshness_seconds", DEFAULT_FRESHNESS_SECONDS)
    if isinstance(freshness, bool) or not isinstance(freshness, int) \
            or not 1 <= freshness <= 10 ** 9:
        raise _invalid()
    items = snapshot["items"]
    if len(items) > MAX_ITEMS:
        raise _invalid()
    validated = [_validate_item(item) for item in items]
    return snapshot_id, source_sha or "", freshness, validated, snapshot.get("counts")


def _sort_key(line: Line):
    return (
        CRITERION_INDEX.get(line.criterion, len(CRITERIA)),
        line.criterion,
        line.text,
        line.observed_at,
        line.source_sha,
        line.kind,
    )


def _counters_display(counts, derived: dict) -> dict:
    if counts is None:
        return {kind: UNKNOWN_LABEL for kind in ADMITTED_KINDS}
    if not isinstance(counts, dict) or set(counts) - COUNT_KEYS:
        raise _invalid()
    display = {}
    for kind in ADMITTED_KINDS:
        value = counts.get(kind)
        if kind not in counts or value is None:
            display[kind] = UNKNOWN_LABEL
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise _invalid()
        if value != derived[kind]:
            # e.g. an inflated "verified" counter folding in candidates.
            raise Refusal(MISMATCH)
        display[kind] = value
    return display


def _line_suffix(observed_at: str, source_sha: str) -> str:
    suffix = ""
    suffix += " · horodatage " + observed_at if observed_at else " · horodatage absent"
    if source_sha:
        suffix += " · SHA " + source_sha
    return suffix


def project(snapshot, now, freshness_seconds: int | None = None) -> View:
    """Project one ledger/roadmap snapshot into an executive view.

    ``now`` is the caller's reference instant (epoch number or ISO-8601
    string); it is mandatory because staleness must be judged against a
    declared instant, never guessed. ``freshness_seconds`` overrides the
    snapshot-declared bound when given.
    """
    snapshot_id, source_sha, freshness, items, counts = _validate_snapshot(snapshot)
    if freshness_seconds is not None:
        if isinstance(freshness_seconds, bool) or not isinstance(freshness_seconds, int) \
                or not 1 <= freshness_seconds <= 10 ** 9:
            raise _invalid()
        freshness = freshness_seconds
    now_epoch = _parse_epoch(now)
    if now_epoch is None:
        raise _invalid()
    now_raw = _render_raw(now)

    facts, candidates, pending, unknowns = [], [], [], []
    out_of_range = 0
    stale_count = 0
    for item in items:
        criterion = item["criterion"]
        observed_at = item["observed_at"]
        observed_raw = "" if observed_at is None else _render_raw(observed_at)
        sha = item["source_sha"] or ""
        if criterion not in CRITERION_INDEX:
            # Never silently dropped: counted and surfaced as a note.
            out_of_range += 1
            continue
        epoch = None if observed_at is None else _parse_epoch(observed_at)
        reason = ""
        if item["kind"] == KIND_VERIFIED and not sha:
            reason = UNKNOWN_REASON_NO_SHA
        elif observed_at is None:
            reason = UNKNOWN_REASON_NO_TIME
        elif epoch is None:
            reason = UNKNOWN_REASON_BAD_TIME
        elif now_epoch - epoch > freshness:
            reason = UNKNOWN_REASON_STALE
        if reason == UNKNOWN_REASON_STALE:
            stale_count += 1
        if reason:
            unknowns.append(
                Line(
                    category=SECTION_UNKNOWN,
                    criterion=criterion,
                    text=item["text"],
                    kind=item["kind"],
                    observed_at=observed_raw,
                    source_sha=sha,
                    unknown_reason=reason,
                )
            )
            continue
        target = {
            KIND_VERIFIED: facts,
            KIND_CANDIDATE: candidates,
            KIND_PENDING: pending,
        }[item["kind"]]
        target.append(
            Line(
                category={
                    KIND_VERIFIED: SECTION_FACTS,
                    KIND_CANDIDATE: SECTION_CANDIDATES,
                    KIND_PENDING: SECTION_PENDING,
                }[item["kind"]],
                criterion=criterion,
                text=item["text"],
                kind=item["kind"],
                observed_at=observed_raw,
                source_sha=sha,
            )
        )
    facts.sort(key=_sort_key)
    candidates.sort(key=_sort_key)
    pending.sort(key=_sort_key)
    unknowns.sort(key=_sort_key)

    counters = _counters_display(
        counts,
        {
            KIND_VERIFIED: len(facts),
            KIND_CANDIDATE: len(candidates),
            KIND_PENDING: len(pending),
        },
    )

    warnings = []
    if stale_count:
        warnings.append(
            f"ATTENTION · {stale_count} entrée(s) au-delà de la fraîcheur "
            f"({freshness} s) : rendues UNKNOWN, jamais fusionnées avec les faits "
            "vérifiés."
        )

    lines = [
        f"Synthèse dirigeant {CRITERIA[0]}–{CRITERIA[-1]} · instantané {snapshot_id}",
        f"Établie le {now_raw} · fenêtre de fraîcheur {freshness} s · révision "
        f"source {source_sha or 'non fournie'}",
    ]
    for section, group, entry_suffix in (
        (SECTION_FACTS, facts, lambda l: _line_suffix(l.observed_at, l.source_sha)),
        (
            SECTION_CANDIDATES,
            candidates,
            lambda l: " · candidat isolé, non qualifié production"
            + _line_suffix(l.observed_at, l.source_sha),
        ),
        (
            SECTION_PENDING,
            pending,
            lambda l: " · en attente" + _line_suffix(l.observed_at, l.source_sha),
        ),
    ):
        lines.append(section)
        if not group:
            lines.append("  aucun")
        for line in group:
            lines.append(f"  {line.criterion} · {line.text}{entry_suffix(line)}")
    lines.append(SECTION_UNKNOWN)
    if not unknowns:
        lines.append("  aucun")
    for line in unknowns:
        origin = "horodatage d'origine : " + (
            line.observed_at if line.observed_at else "absent"
        )
        suffix = f" · statut d'origine {line.kind} · {origin}"
        if line.source_sha:
            suffix += " · SHA " + line.source_sha
        lines.append(
            f"  {line.criterion} · {UNKNOWN_LABEL} ({line.unknown_reason}) · "
            f"{line.text}{suffix}"
        )
    counters_text = " · ".join(
        f"{label} {counters[kind]}"
        for kind, label in (
            (KIND_VERIFIED, "faits vérifiés"),
            (KIND_CANDIDATE, "candidats isolés"),
            (KIND_PENDING, "en attente"),
        )
    )
    lines.append(f"Compteurs (télémétrie déclarée) · {counters_text}")
    for warning in warnings:
        lines.append(warning)
    if out_of_range:
        lines.append(
            f"Note · {out_of_range} entrée(s) hors {CRITERIA[0]}–{CRITERIA[-1]} non "
            "projetée(s), aucune supprimée en silence."
        )

    return View(
        snapshot_id=snapshot_id,
        source_sha=source_sha,
        generated_at=now_raw,
        freshness_seconds=freshness,
        facts=tuple(facts),
        candidates=tuple(candidates),
        pending=tuple(pending),
        unknowns=tuple(unknowns),
        out_of_range=out_of_range,
        counters=counters,
        warnings=tuple(warnings),
        text="\n".join(lines),
    )
