"""Feed cursor overlap merge for civil information feeds."""
from dataclasses import dataclass, field
from typing import Dict, List, Set


@dataclass
class FeedEntry:
    source_id: str
    revision: int
    timestamp: float
    content_hash: str

    @property
    def key(self) -> str:
        return f"{self.source_id}:{self.revision}"


@dataclass
class Cursor:
    committed_ts: float = 0.0
    committed_ids: Set[str] = field(default_factory=set)
    overlap_window: float = 60.0
    stop_signal: bool = False
    rate_limited: bool = False

    @property
    def overlap_start(self) -> float:
        return max(0.0, self.committed_ts - self.overlap_window)


@dataclass
class MergeResult:
    entries: Dict[str, FeedEntry]
    corrections: Dict[str, FeedEntry]
    duplicates: Set[str]
    new_keys: List[str]
    halted: bool
    advanced: List[FeedEntry] = field(default_factory=list)
    out_of_window: Set[str] = field(default_factory=set)


def merge(existing: Dict[str, FeedEntry], page: List[FeedEntry],
          cursor: Cursor) -> MergeResult:
    if cursor.stop_signal or cursor.rate_limited:
        return MergeResult(dict(existing), {}, set(), [], True)
    work = dict(existing)
    corrections: Dict[str, FeedEntry] = {}
    duplicates: Set[str] = set()
    new_keys: List[str] = []
    out_of_window: Set[str] = set()
    window = cursor.overlap_start
    seen_in_page: Set[str] = set()
    for e in page:
        k = e.key
        if e.timestamp < window:
            out_of_window.add(k)
            continue
        if k in seen_in_page:
            duplicates.add(k)
            continue
        seen_in_page.add(k)
        if k in work:
            old = work[k]
            if e.content_hash != old.content_hash:
                work[k] = e
                corrections[k] = e
            else:
                duplicates.add(k)
        else:
            work[k] = e
            new_keys.append(k)
    advanced = [e for e in page
                if e.timestamp > cursor.committed_ts
                and e.key not in out_of_window
                and e.key in seen_in_page]
    return MergeResult(work, corrections, duplicates, new_keys, False,
                       advanced, out_of_window)


def consume(result: MergeResult, cursor: Cursor) -> Cursor:
    if result.halted:
        return cursor
    if not result.advanced:
        return cursor
    max_ts = max(e.timestamp for e in result.advanced)
    advanced_keys = {e.key for e in result.advanced}
    confirmed = {
        k for k in (set(result.new_keys) | set(result.corrections) | result.duplicates)
        if k in advanced_keys
    }
    return Cursor(
        committed_ts=max_ts,
        committed_ids=cursor.committed_ids | confirmed,
        overlap_window=cursor.overlap_window,
    )


def signal_stop(cursor: Cursor) -> Cursor:
    return Cursor(cursor.committed_ts, cursor.committed_ids,
                  cursor.overlap_window, stop_signal=True)


def signal_429(cursor: Cursor) -> Cursor:
    return Cursor(cursor.committed_ts, cursor.committed_ids,
                  cursor.overlap_window, rate_limited=True)


def clear_429(cursor: Cursor) -> Cursor:
    return Cursor(cursor.committed_ts, cursor.committed_ids,
                  cursor.overlap_window, rate_limited=False)


def page_complete(page: List[FeedEntry], cursor: Cursor) -> bool:
    if not page:
        return True
    return min(e.timestamp for e in page) <= cursor.overlap_start
