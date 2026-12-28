"""Cross-turn provenance gate for merged grounded conversations (M04-M02)."""
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional, Sequence, Tuple

Span = Tuple[int, int]


class ProvenanceViolation(ValueError):
    """Raised when merged citations violate turn/span provenance."""


@dataclass(frozen=True)
class Citation:
    turn_id: str
    span: Span
    text: str = ""

    def key(self) -> Tuple[str, Span]:
        return (self.turn_id, self.span)


@dataclass(frozen=True)
class Turn:
    turn_id: str
    spans: Tuple[Span, ...]
    citations: Tuple[Citation, ...]


@dataclass(frozen=True)
class MergeReport:
    citations: Tuple[Citation, ...]
    cross_turn_bleed: int
    dropped_citations: int


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _span(value: Any) -> Span:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ProvenanceViolation("span must be a two-item start/end pair")
    start, end = value
    if isinstance(start, bool) or isinstance(end, bool):
        raise ProvenanceViolation("span coordinates must be integers")
    if not isinstance(start, int) or not isinstance(end, int):
        raise ProvenanceViolation("span coordinates must be integers")
    if start < 0 or end < start:
        raise ProvenanceViolation("invalid span coordinates")
    return (start, end)


def _citation(raw: Any) -> Citation:
    turn_id = _field(raw, "turn_id")
    if not isinstance(turn_id, str) or not turn_id.strip():
        raise ProvenanceViolation("citation dropped turn attribution")
    span_raw = _field(raw, "span")
    if span_raw is None:
        raise ProvenanceViolation("citation dropped span attribution")
    text = _field(raw, "text", _field(raw, "quote", "")) or ""
    if not isinstance(text, str):
        raise ProvenanceViolation("citation text must be a string")
    return Citation(turn_id, _span(span_raw), text)


def _turns(raw_turns: Iterable[Any]) -> Tuple[dict, dict]:
    ownership, originals = {}, {}
    for raw in raw_turns:
        turn_id = _field(raw, "turn_id")
        if not isinstance(turn_id, str) or not turn_id.strip():
            raise ProvenanceViolation("turn id is required")
        if turn_id in ownership:
            raise ProvenanceViolation("duplicate turn id: %s" % turn_id)
        raw_citations = _field(raw, "citations", ()) or ()
        citations = tuple(_citation(c) for c in raw_citations)
        raw_spans = _field(raw, "spans", None)
        if raw_spans is None:
            spans = {c.span for c in citations}
        else:
            spans = {_span(s) for s in raw_spans}
        originals[turn_id] = {c.key() for c in citations}
        for c in citations:
            if c.span not in spans:
                raise ProvenanceViolation("source citation span is not owned by its turn")
        ownership[turn_id] = spans
    return ownership, originals


def cross_turn_citation_bleed(raw_turns: Iterable[Any], raw_citations: Iterable[Any]) -> int:
    """Count citations attributed to a turn that does not own their span."""
    ownership, _ = _turns(raw_turns)
    bleed = 0
    for raw in raw_citations:
        try:
            c = _citation(raw)
        except ProvenanceViolation:
            bleed += 1
            continue
        if c.turn_id not in ownership or c.span not in ownership[c.turn_id]:
            bleed += 1
    return bleed


def assert_zero_cross_turn_bleed(raw_turns: Iterable[Any], raw_citations: Iterable[Any]) -> bool:
    """Regression guard callable from a chat path; rejects any cross-turn bleed."""
    count = cross_turn_citation_bleed(raw_turns, raw_citations)
    if count:
        raise ProvenanceViolation("cross-turn citation bleed detected: %d" % count)
    return True


def merge_grounded_turns(raw_turns: Iterable[Any], merged_citations: Optional[Sequence[Any]] = None) -> MergeReport:
    """Validate and merge citations while preserving every original turn/span pair."""
    turns = tuple(raw_turns)
    ownership, originals = _turns(turns)
    original_flat = tuple(c for t in turns for c in (_field(t, "citations", ()) or ()))
    supplied = original_flat if merged_citations is None else tuple(merged_citations)
    citations = tuple(_citation(c) for c in supplied)
    seen = set()
    for c in citations:
        if c.turn_id not in ownership:
            raise ProvenanceViolation("citation references unknown turn: %s" % c.turn_id)
        if c.span not in ownership[c.turn_id]:
            raise ProvenanceViolation("citation span is not owned by its attributed turn")
        if c.key() not in originals[c.turn_id]:
            raise ProvenanceViolation("citation did not originate in the attributed turn")
        seen.add(c.key())
    dropped = sum(1 for turn_id, keys in originals.items() for key in keys if key not in seen)
    if dropped:
        raise ProvenanceViolation("merged answer dropped %d source citation attribution(s)" % dropped)
    bleed = cross_turn_citation_bleed(turns, citations)
    return MergeReport(citations=citations, cross_turn_bleed=bleed, dropped_citations=dropped)


def chat_regression_check(raw_turns: Iterable[Any], merged_citations: Sequence[Any]) -> MergeReport:
    """Chat-caller entrypoint: verifies zero cross-turn bleed and no dropped citations.

    Raises ProvenanceViolation when attribution is dropped, spans are cross-attributed,
    or a citation is missing from the merged answer. Returns MergeReport with
    cross_turn_bleed guaranteed to be 0.
    """
    return merge_grounded_turns(raw_turns, merged_citations)
