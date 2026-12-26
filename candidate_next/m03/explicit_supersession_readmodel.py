"""Pure read model of explicit user correction and supersession (DEV candidate).

Scope: authorized conversation/project decision records held in memory by the
caller. The model only *reads* those records: it never writes data, never
overwrites history, never invents memory and never recomputes advice. The
current view returns an explicit replacement only when the replacement points
at the same scoped subject, the same actor, a strictly newer ordered revision
and a source that still has current authority. Anything else is reported with
a discriminated status and the original record stays current.

Distinct boundaries (no overlap by design):
  - B42  freshness: no clock, staleness or liveness notion here.
  - B114 lexical recall: no search, scoring or retrieval here.
  - B26  readback: no presentation or round-trip encoding here.
  - B64  Atelier memory handoff: no transfer, storage or handoff here.

Statuses distinguish: CORRECTION, CHANGING_PREFERENCE, SCOPE_DIFFERENCE,
CONFLICT, UNRELATED, UNRESOLVED_PENDING, plus NO_SUPERSESSION with a precise
reason when an explicit link is refused (stale revision, revoked source,
duplicate revision, identical duplicate).
"""
from __future__ import annotations

from dataclasses import dataclass, field

DISTINCT_FROM = {
    "B42": "freshness (no time or liveness evaluation in this read model)",
    "B114": "lexical recall (no search, scoring or retrieval)",
    "B26": "readback (no presentation or encoding round trip)",
    "B64": "Atelier memory handoff (no transfer, storage or handoff)",
}

# Record kinds that may carry an explicit supersession link.
KIND_CORRECTION = "correction"
KIND_PREFERENCE_CHANGE = "preference_change"
SUPERSEDING_KINDS = (KIND_CORRECTION, KIND_PREFERENCE_CHANGE)

# Reported statuses.
CORRECTION = "CORRECTION"
CHANGING_PREFERENCE = "CHANGING_PREFERENCE"
SCOPE_DIFFERENCE = "SCOPE_DIFFERENCE"
CONFLICT = "CONFLICT"
UNRELATED = "UNRELATED"
UNRESOLVED_PENDING = "UNRESOLVED_PENDING"
NO_SUPERSESSION = "NO_SUPERSESSION"

# Precise reasons for a refused explicit link.
REASON_STALE_REVISION = "STALE_REVISION"
REASON_SOURCE_REVOKED = "SOURCE_REVOKED"
REASON_DUPLICATE_REVISION = "DUPLICATE_REVISION"
REASON_IDENTICAL_DUPLICATE = "IDENTICAL_DUPLICATE"
REASON_INCOMPLETE_IDENTITY = "INCOMPLETE_IDENTITY"
REASON_NOT_LINKED = "NOT_LINKED"
REASON_ORDER_INVALID = "ORDER_INVALID"

SOURCE_CURRENT = "current"
SOURCE_REVOKED = "revoked"

_FIELDS = ("record_id", "project", "subject", "actor", "kind", "revision",
           "order", "source_id", "supersedes", "text")


class Refusal(ValueError):
    """Input record rejected before it can enter the read model."""


class ReadOnlyModel(TypeError):
    """A write was attempted on a read-only model."""


def _identity(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise Refusal("INVALID_%s" % name.upper())
    return value


@dataclass(frozen=True)
class Record:
    """One authorized conversation/project decision record, kept verbatim."""
    record_id: str
    project: str
    subject: str
    actor: str
    kind: str
    revision: int
    order: int
    source_id: str
    supersedes: str | None
    text: str


def record(record_id, project, subject, actor, kind, revision, order,
           source_id, supersedes=None, text=""):
    """Validate and freeze one record. An incomplete identity is refused
    here only for structural shape; semantic incompleteness (missing actor
    marker) is reported as UNRESOLVED_PENDING by the model itself."""
    for name, value in (("record_id", record_id), ("project", project),
                        ("subject", subject), ("kind", kind),
                        ("source_id", source_id)):
        _identity(value, name)
    if type(actor) is not str or not 0 <= len(actor) <= 256:
        raise Refusal("INVALID_ACTOR")
    if not isinstance(kind, str) or not kind:
        raise Refusal("INVALID_KIND")
    if type(revision) is not int or revision < 0:
        raise Refusal("INVALID_REVISION")
    if type(order) is not int or order < 0:
        raise Refusal("INVALID_ORDER")
    if supersedes is not None and (not isinstance(supersedes, str) or not supersedes):
        raise Refusal("INVALID_SUPERSEDES")
    if not isinstance(text, str):
        raise Refusal("INVALID_TEXT")
    return Record(record_id=record_id, project=project, subject=subject,
                  actor=actor, kind=kind, revision=revision, order=order,
                  source_id=source_id, supersedes=supersedes, text=text)


@dataclass(frozen=True)
class Resolution:
    """Read-only answer for one base record's explicit replacement question."""
    base_id: str
    status: str
    reason: str
    current_id: str
    current_text: str
    candidates: tuple = ()
    detail: dict = field(default_factory=dict)


def _complete_identity(rec):
    """Same scoped subject and actor must be explicitly identifiable."""
    return bool(rec.actor.strip()) and rec.actor == rec.actor.strip()


def _relation(base, replacement):
    if base.kind == KIND_PREFERENCE_CHANGE or replacement.kind == KIND_PREFERENCE_CHANGE:
        return CHANGING_PREFERENCE
    return CORRECTION


class SupersessionReadModel:
    """Immutable view over explicit supersession links.

    Construction copies the records; nothing on this object mutates them.
    """

    def __init__(self, records, sources):
        if not isinstance(records, (list, tuple)) or not all(isinstance(r, Record) for r in records):
            raise Refusal("INVALID_RECORDS")
        if not isinstance(sources, dict) or not sources:
            raise Refusal("INVALID_SOURCES")
        seen = set()
        frozen = []
        for rec in records:
            if rec.record_id in seen:
                raise Refusal("DUPLICATE_RECORD_ID")
            seen.add(rec.record_id)
            frozen.append(rec)
        self._records = tuple(sorted(frozen, key=lambda r: (r.order, r.record_id)))
        object.__setattr__(self, "_by_id", {r.record_id: r for r in self._records})
        object.__setattr__(self, "_sources", dict(sources))
        object.__setattr__(self, "_index", self._build())

    # -- read-only surface -------------------------------------------------
    def history(self):
        """Original historical records in admitted order, text verbatim."""
        return self._records

    def history_text(self, record_id):
        return self._by_id[record_id].text

    def sources(self):
        return dict(self._sources)

    def bases(self):
        """Record ids that received at least one explicit supersession link."""
        return tuple(sorted(self._index))

    def resolve(self, base_id):
        return self._index.get(base_id) or self._resolve(base_id, ())

    def current_views(self):
        return tuple(self.resolve(base) for base in self.bases())

    def __setattr__(self, name, value):
        if hasattr(self, "_records"):
            raise ReadOnlyModel(name)
        object.__setattr__(self, name, value)

    # -- pure computation --------------------------------------------------
    def _build(self):
        linked = {}
        for rec in self._records:
            if rec.supersedes is not None:
                linked.setdefault(rec.supersedes, []).append(rec)
        return {base: self._resolve(base, tuple(cands))
                for base, cands in sorted(linked.items())}

    def _resolve(self, base_id, candidates):
        base = self._by_id.get(base_id)
        if base is None:
            return Resolution(base_id, UNRESOLVED_PENDING, REASON_NOT_LINKED,
                              base_id, "", ())
        admitted = []
        refused = []
        for cand in candidates:
            status, reason = self._admit(base, cand)
            if status is None:
                admitted.append(cand)
            else:
                refused.append((cand.record_id, status, reason))
        if not candidates:
            return Resolution(base_id, NO_SUPERSESSION, REASON_NOT_LINKED,
                              base.record_id, base.text, ())
        if not _complete_identity(base) or any(not _complete_identity(c) for c in candidates):
            return Resolution(base_id, UNRESOLVED_PENDING, REASON_INCOMPLETE_IDENTITY,
                              base.record_id, base.text,
                              tuple(c.record_id for c in candidates),
                              {"refused": tuple(refused)})
        if not admitted:
            status, reason = refused[0][1], refused[0][2]
            return Resolution(base_id, status, reason,
                              base.record_id, base.text,
                              tuple(c.record_id for c in candidates),
                              {"refused": tuple(refused)})
        if len({c.revision for c in admitted}) < len(admitted):
            return Resolution(base_id, CONFLICT, REASON_DUPLICATE_REVISION,
                              base.record_id, base.text,
                              tuple(sorted(c.record_id for c in admitted)),
                              {"refused": tuple(refused)})
        if len({c.text for c in admitted}) < len(admitted):
            return Resolution(base_id, CONFLICT, REASON_IDENTICAL_DUPLICATE,
                              base.record_id, base.text,
                              tuple(sorted(c.record_id for c in admitted)),
                              {"refused": tuple(refused)})
        if len(admitted) > 1:
            # Competing concurrent corrections: no replacement is chosen.
            return Resolution(base_id, CONFLICT, REASON_ORDER_INVALID,
                              base.record_id, base.text,
                              tuple(sorted(c.record_id for c in admitted)),
                              {"refused": tuple(refused)})
        winner = admitted[0]
        return Resolution(base_id, _relation(base, winner), "",
                          winner.record_id, winner.text,
                          (winner.record_id,), {"refused": tuple(refused)})

    def _admit(self, base, cand):
        """Return (None, None) when the explicit link may be honoured."""
        if cand.kind not in SUPERSEDING_KINDS:
            return UNRELATED, REASON_NOT_LINKED
        if base.project != cand.project:
            return UNRELATED, REASON_NOT_LINKED
        if base.subject != cand.subject:
            return SCOPE_DIFFERENCE, REASON_NOT_LINKED
        if base.actor != cand.actor:
            return SCOPE_DIFFERENCE, REASON_NOT_LINKED
        if self._sources.get(cand.source_id) != SOURCE_CURRENT:
            return NO_SUPERSESSION, REASON_SOURCE_REVOKED
        if self._sources.get(base.source_id) == SOURCE_REVOKED:
            return NO_SUPERSESSION, REASON_SOURCE_REVOKED
        if cand.revision <= base.revision or cand.order <= base.order:
            return NO_SUPERSESSION, REASON_STALE_REVISION
        return None, None
