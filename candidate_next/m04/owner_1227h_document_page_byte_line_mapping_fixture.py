"""Document page byte/line mapping over local UTF-8 fixture bytes (DEV candidate).

Mission: read the versioned ``document_page`` contract in ``jarvis/memory.py``
and provide the restitution contract for the lines and bytes of one
documentary page.

The candidate:

* builds an in-memory ``PinnedDocument`` from caller-supplied UTF-8 bytes
  (accents, LF separators and a final line without LF all supported) using the
  versioned ``DocumentGrant`` and ``pinned_document_from_bytes`` entry points,
* formats one page with the exact ``document_page`` dictionary -- commit,
  path, source_blob, source_sha256, source_bytes, segment_count, index,
  start, end, segment_sha256, text -- so formatted pages can be fed back to
  the versioned ``verify_document_pages`` unchanged,
* maps page byte ranges to 1-based lines and lines back to pages, with byte
  offsets and LF-terminator information,
* refuses invalid page indexes and pages of another identity, and carries an
  explicit fixture-only attestation: the real document, live repository HEAD
  and any external source are never consulted and never claimed.

Failures raise ``jarvis.core.Refusal`` with stable reason codes
(DOCUMENT_SCOPE_OR_INDEX_MISMATCH, PAGE_IDENTITY_MISMATCH,
DOCUMENT_LINE_INDEX_MISMATCH, INVALID_DOCUMENT_GRANT, ...). No file, git,
model or network call is made anywhere in this module: every input is a byte
string the caller already holds, and ``path`` is a granted document-path
label, never a filesystem path.

Scope: isolated DEV candidate under ``candidate_next/m04`` -- no production
change, no live effect, no product qualification. Runnable standalone:

    python3 candidate_next/m04/owner_1227h_document_page_byte_line_mapping_fixture.py --text "..."
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Standalone execution outside the repository root: make jarvis importable.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from jarvis.core import Refusal
from jarvis.memory import (
    DOCUMENT_PAGE_FIELDS,
    DocumentGrant,
    PinnedDocument,
    document_page,
    pinned_document_from_bytes,
)

FIXTURE_ATTESTATION = "LOCAL_FIXTURE_BYTES_ONLY"
DEFAULT_PATH = "fixture.txt"
DEFAULT_PROJECT = "m04-fixture"
DEFAULT_COMMIT = hashlib.sha1(b"jarvis-m04-document-page-fixture-commit").hexdigest()


def git_blob_oid(data: bytes) -> str:
    """Git blob object id of raw bytes, computed entirely in memory."""
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def fixture_document(data, *, path=DEFAULT_PATH, project=DEFAULT_PROJECT,
                     commit=DEFAULT_COMMIT):
    """Build (grant, pinned document) from caller-supplied bytes.

    The bytes are only hashed and decoded in memory: nothing is opened,
    fetched or read from disk, and ``path`` is a grant label checked against
    the versioned document-path rules, not a filesystem location.
    """
    if type(data) is not bytes:
        raise Refusal("FIXTURE_BYTES_REQUIRED")
    oid = git_blob_oid(data)
    grant = DocumentGrant(project, commit, ((path, oid),))
    return grant, pinned_document_from_bytes(grant, path, oid, data)


def format_page(doc, index):
    """Exact page dictionary of the versioned document_page contract."""
    return document_page(doc, index)


def attest_page(doc, page):
    """Return an exact own-identity page; refuse any page of another identity.

    A page is accepted only when it is byte-for-byte what ``document_page``
    produces for this pinned document, so a page minted from another commit,
    path, blob, source hash, segment or offset is refused rather than trusted.
    """
    if (type(doc) is not PinnedDocument or type(page) is not dict
            or set(page) != DOCUMENT_PAGE_FIELDS):
        raise Refusal("PAGE_IDENTITY_MISMATCH")
    # An invalid index still fails closed through the versioned contract.
    expected = document_page(doc, page["index"])
    if page != expected:
        raise Refusal("PAGE_IDENTITY_MISMATCH")
    return page


def line_spans(doc):
    """1-based line spans in UTF-8 byte offsets over the pinned document.

    LF (0x0A) is a separator, never part of line content. The final line may
    lack its LF terminator; a trailing LF yields a final empty line, matching
    the ``split("\\n")`` semantics of the versioned document search.
    """
    if type(doc) is not PinnedDocument:
        raise Refusal("DOCUMENT_LINE_SOURCE_MISMATCH")
    text = "".join(seg.text for seg in doc.segments)
    spans = []
    pos = 0
    parts = text.split("\n")
    last = len(parts) - 1
    for i, part in enumerate(parts):
        size = len(part.encode("utf-8"))
        spans.append({"line": i + 1, "start": pos, "end": pos + size,
                      "terminator": "\n" if i < last else None, "text": part})
        pos += size + (0 if i == last else 1)
    return tuple(spans)


def page_ranges(doc):
    """Page byte ranges in document_page order (empty document: one [0,0) page)."""
    if type(doc) is not PinnedDocument:
        raise Refusal("DOCUMENT_LINE_SOURCE_MISMATCH")
    if not doc.segments:
        return ((0, 0),)
    return tuple((seg.start, seg.end) for seg in doc.segments)


def _line_in_page(span, page_start, page_end):
    """A line belongs to a page when a byte of it (content or LF) lies in the page."""
    extent_end = span["end"] + (1 if span["terminator"] else 0)
    if span["start"] < extent_end:
        return span["start"] < page_end and page_start < extent_end
    # A final empty line holds no bytes: only a zero-length page at its offset.
    return page_start == page_end == span["start"]


def format_page_lines(doc, index):
    """One exact page plus every line whose bytes (content or LF) it covers."""
    page = format_page(doc, index)
    lines = [span for span in line_spans(doc)
             if _line_in_page(span, page["start"], page["end"])]
    return {"page": page, "lines": list(lines),
            "attestation": FIXTURE_ATTESTATION}


def line_pages(doc, line):
    """Tuple of page indexes (document_page order) covering the 1-based line."""
    if type(doc) is not PinnedDocument:
        raise Refusal("DOCUMENT_LINE_SOURCE_MISMATCH")
    spans = line_spans(doc)
    if type(line) is not int or not 1 <= line <= len(spans):
        raise Refusal("DOCUMENT_LINE_INDEX_MISMATCH")
    span = spans[line - 1]
    return tuple(i for i, (start, end) in enumerate(page_ranges(doc))
                 if _line_in_page(span, start, end))


def document_bytes(doc):
    """Exact UTF-8 bytes the pinned document was built from (round-trip check)."""
    if type(doc) is not PinnedDocument:
        raise Refusal("DOCUMENT_LINE_SOURCE_MISMATCH")
    return "".join(seg.text for seg in doc.segments).encode("utf-8")


def attestation():
    """Fixed provenance statement: the real document was never consulted."""
    return {"provenance": FIXTURE_ATTESTATION,
            "real_document_consulted": False,
            "live_head_consulted": False,
            "repository_or_network_access": False,
            "source": "caller-supplied in-memory fixture bytes"}


def main(argv=None):
    """CLI: format every page and its line/byte map from fixture text."""
    parser = argparse.ArgumentParser(
        prog="owner_1227h_document_page_byte_line_mapping_fixture",
        description="Format document pages and their line/byte map from "
                    "UTF-8 fixture bytes only; no real document is read.")
    parser.add_argument("--text", default=None,
                        help="UTF-8 fixture text; standard input when omitted")
    parser.add_argument("--path", default=DEFAULT_PATH,
                        help="granted document path label (not a filesystem path)")
    args = parser.parse_args(argv)
    raw = args.text if args.text is not None else sys.stdin.read()
    data = raw.encode("utf-8")
    grant, doc = fixture_document(data, path=args.path)
    indexes = list(range(len(doc.segments))) or [0]
    return {"grant": {"project": grant.project, "commit": grant.commit,
                       "sources": [list(s) for s in grant.sources]},
            "pages": [format_page(doc, i) for i in indexes],
            "page_lines": [format_page_lines(doc, i) for i in indexes],
            "attestation": attestation()}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, sort_keys=True))
