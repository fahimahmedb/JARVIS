"""B123 / M04 DEV candidate: citation anchor validation.

Validates that a claim reference points to an available exact span of a
supplied synthetic, authorized, already-extracted document record
(document/revision/digest identity, page/paragraph or table row/column
coordinates, exact excerpt mapping, extraction coverage/status) and that the
referenced rights are current.

Out of scope by construction, kept in their own lots: B23 document projection,
B55 extraction coverage, B81 extraction result, B92 brief synthesis. This
module only checks mappings between caller-supplied records and caller-supplied
references: no file parsing, no OCR, no external retrieval, no model, no
network, no external effect (DEV_CANDIDATE_ONLY).

Result statuses, fail closed:
- ``candidate``: every reference resolves to one exact validated span on a
  current-rights, fully extracted unit;
- ``partial``: at least one reference is exactly anchored and at least one other
  reference is unavailable because the supplied extraction does not cover it
  (actual partial input); nothing is invented for the gap;
- ``unknown``: no reference can be anchored, or any hard violation occurs
  anywhere in the claim (missing/invalid coordinates, mismatched digest,
  page not read, unsupported OCR cell, excerpt outside source, stale reordering
  or stale revision, ambiguous page identifier, duplicate rows, revoked or
  non-current rights).

A reference to a revoked or non-current record resolves to a bare reason code:
no excerpt, span or record text is echoed back (no content leakage).
"""

SCHEMA = "B123-M04-DOCUMENT-CITATION-ANCHOR/1"
SCOPE = "DEV_CANDIDATE_ONLY"
DISTINCT_LOTS = ("B23 projection", "B55 coverage", "B81 extraction result", "B92 brief synthesis")

STATUS_CANDIDATE = "candidate"
STATUS_PARTIAL = "partial"
STATUS_UNKNOWN = "unknown"

OUTCOME_ANCHORED = "ANCHORED"
OUTCOME_UNAVAILABLE = "UNAVAILABLE"
OUTCOME_REJECTED = "REJECTED"

RIGHTS_CURRENT = "current"
EXTRACTION_EXTRACTED = "extracted"
COVERAGE_COMPLETE = frozenset({"complete", "extracted"})
OCR_SUPPORTED = "supported"

INVALID_INPUT = "INVALID_INPUT"
INVALID_ANCHOR = "INVALID_ANCHOR"
MISSING_COORDINATES = "MISSING_COORDINATES"
INVALID_COORDINATES = "INVALID_COORDINATES"
MISSING_EXCERPT = "MISSING_EXCERPT"
UNKNOWN_DOCUMENT = "UNKNOWN_DOCUMENT"
RIGHTS_REVOKED = "RIGHTS_REVOKED"
RIGHTS_NOT_CURRENT = "RIGHTS_NOT_CURRENT"
DIGEST_MISMATCH = "DIGEST_MISMATCH"
STALE_REVISION = "STALE_REVISION"
STALE_REORDERING = "STALE_REORDERING"
AMBIGUOUS_PAGE = "AMBIGUOUS_PAGE"
AMBIGUOUS_TABLE = "AMBIGUOUS_TABLE"
AMBIGUOUS_PARAGRAPH = "AMBIGUOUS_PARAGRAPH"
AMBIGUOUS_SPAN = "AMBIGUOUS_SPAN"
DUPLICATE_ROW = "DUPLICATE_ROW"
PAGE_NOT_READ = "PAGE_NOT_READ"
UNSUPPORTED_OCR_CELL = "UNSUPPORTED_OCR_CELL"
EXTRACTION_UNAVAILABLE = "EXTRACTION_UNAVAILABLE"
EXCERPT_OUT_OF_SOURCE = "EXCERPT_OUT_OF_SOURCE"
EXCERPT_MISMATCH = "EXCERPT_MISMATCH"
FAIL_CLOSED = "FAIL_CLOSED"

__all__ = [
    "SCHEMA", "SCOPE", "DISTINCT_LOTS",
    "STATUS_CANDIDATE", "STATUS_PARTIAL", "STATUS_UNKNOWN",
    "OUTCOME_ANCHORED", "OUTCOME_UNAVAILABLE", "OUTCOME_REJECTED",
    "validate_citation_anchor",
]


def validate_citation_anchor(records, claim):
    """Return the citation verdict for ``claim`` against supplied ``records``.

    ``records`` is a sequence (or a single mapping) of synthetic, authorized,
    already-extracted document records. ``claim`` is a mapping with a
    ``claim_id`` and a non-empty ``references`` list. The result is a plain
    JSON-serializable mapping; malformed input yields ``unknown`` instead of an
    exception so a bad payload can never raise its verdict.
    """
    result = {
        "schema": SCHEMA,
        "scope": SCOPE,
        "claim_id": claim.get("claim_id") if isinstance(claim, dict) else None,
        "status": STATUS_UNKNOWN,
        "references_total": 0,
        "references_anchored": 0,
        "anchors": [],
        "unresolved": [],
    }
    if isinstance(records, dict):
        records = [records]
    references = claim.get("references") if isinstance(claim, dict) else None
    if not isinstance(records, (list, tuple)) or not isinstance(references, list) or not references:
        result["unresolved"] = [{"index": None, "reason": INVALID_INPUT}]
        return result
    result["references_total"] = len(references)
    by_id = {}
    for record in records:
        if isinstance(record, dict) and isinstance(record.get("document_id"), str):
            by_id.setdefault(record["document_id"], record)

    outcomes = []
    for index, reference in enumerate(references):
        outcome, payload = _validate_reference(index, reference, by_id)
        outcomes.append(outcome)
        if outcome == OUTCOME_ANCHORED:
            result["anchors"].append(payload)
        else:
            result["unresolved"].append(payload)

    hard_failure = OUTCOME_REJECTED in outcomes
    if hard_failure:
        # Fail closed: an invalid anchor anywhere invalidates the whole claim,
        # and no excerpt survives the verdict.
        for anchor in result["anchors"]:
            result["unresolved"].append({"index": anchor["index"], "reason": FAIL_CLOSED})
        result["anchors"] = []
        result["unresolved"].sort(key=lambda entry: -1 if entry["index"] is None else entry["index"])
    elif result["anchors"] and OUTCOME_UNAVAILABLE in outcomes:
        result["status"] = STATUS_PARTIAL
    elif result["anchors"]:
        result["status"] = STATUS_CANDIDATE
    result["references_anchored"] = len(result["anchors"])
    return result


def _validate_reference(index, reference, by_id):
    def rejected(reason):
        return OUTCOME_REJECTED, {"index": index, "reason": reason}

    def unavailable(reason):
        return OUTCOME_UNAVAILABLE, {"index": index, "reason": reason}

    if not isinstance(reference, dict):
        return rejected(INVALID_ANCHOR)
    document_id = reference.get("document_id")
    if not isinstance(document_id, str) or not document_id:
        return rejected(INVALID_ANCHOR)
    record = by_id.get(document_id)
    if record is None:
        return rejected(UNKNOWN_DOCUMENT)

    # Rights are checked before any record text is touched: a revoked record
    # can never contribute content to the result.
    rights = record.get("rights")
    if rights != RIGHTS_CURRENT:
        return rejected(RIGHTS_REVOKED if rights == "revoked" else RIGHTS_NOT_CURRENT)

    if not isinstance(reference.get("digest"), str) or reference.get("digest") != record.get("digest"):
        return rejected(DIGEST_MISMATCH)
    if not isinstance(reference.get("revision"), str):
        return rejected(INVALID_ANCHOR)
    if reference.get("revision") != record.get("revision"):
        return rejected(STALE_REVISION)

    unit, coordinates, reason = _locate(record, reference)
    if unit is None:
        return rejected(reason)

    location = reference["location"]
    if "span_id" in location and location["span_id"] != unit.get("span_id"):
        return rejected(STALE_REORDERING)

    if not _document_available(record) or unit.get("extraction_status") != EXTRACTION_EXTRACTED:
        return unavailable(EXTRACTION_UNAVAILABLE)
    text = unit.get("text")
    if not isinstance(text, str):
        return unavailable(EXTRACTION_UNAVAILABLE)

    excerpt = reference.get("excerpt")
    if not isinstance(excerpt, str) or not excerpt:
        return rejected(MISSING_EXCERPT)
    has_start, has_end = "start" in location, "end" in location
    if has_start != has_end:
        return rejected(INVALID_COORDINATES)
    if has_start:
        start, end = location["start"], location["end"]
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, int) or not isinstance(end, int)
                or start < 0 or end > len(text) or start >= end):
            return rejected(EXCERPT_OUT_OF_SOURCE)
        if text[start:end] != excerpt:
            return rejected(EXCERPT_MISMATCH)
    else:
        occurrences = text.count(excerpt)
        if occurrences == 0:
            return rejected(EXCERPT_OUT_OF_SOURCE)
        if occurrences > 1:
            return rejected(AMBIGUOUS_SPAN)
        start = text.index(excerpt)
        end = start + len(excerpt)

    anchor = {
        "index": index,
        "document_id": document_id,
        "revision": reference.get("revision"),
        "coordinates": coordinates,
        "start": start,
        "end": end,
        "excerpt": excerpt,
        "extraction_status": unit.get("extraction_status"),
    }
    return OUTCOME_ANCHORED, anchor


def _document_available(record):
    """Read the supplied extraction coverage/status (B55 output), never compute it."""
    if record.get("extraction_status") != EXTRACTION_EXTRACTED:
        return False
    coverage = record.get("coverage")
    if isinstance(coverage, dict) and coverage.get("status") is not None:
        return coverage.get("status") in COVERAGE_COMPLETE
    return True


def _locate(record, reference):
    location = reference.get("location")
    if not isinstance(location, dict) or not location:
        return None, None, MISSING_COORDINATES
    page_mode = "page" in location or "paragraph" in location
    table_mode = any(field in location for field in ("table", "row", "column"))
    if page_mode and table_mode:
        return None, None, INVALID_COORDINATES
    if page_mode:
        return _locate_page(record, location)
    if table_mode:
        return _locate_cell(record, location)
    return None, None, MISSING_COORDINATES


def _locate_page(record, location):
    if "page" not in location or "paragraph" not in location:
        return None, None, MISSING_COORDINATES
    key = location["page"]
    if isinstance(key, bool) or not isinstance(key, (int, str)) or key == "":
        return None, None, INVALID_COORDINATES
    pages = record.get("pages")
    if not isinstance(pages, list):
        return None, None, INVALID_COORDINATES
    matches = _match(pages, key, ("page", "label"))
    if not matches:
        return None, None, INVALID_COORDINATES
    if len(matches) > 1:
        return None, None, AMBIGUOUS_PAGE
    page = matches[0]
    if page.get("read") is not True:
        return None, None, PAGE_NOT_READ
    paragraph_key = location["paragraph"]
    if isinstance(paragraph_key, bool) or not isinstance(paragraph_key, (int, str)) or paragraph_key == "":
        return None, None, INVALID_COORDINATES
    paragraphs = page.get("paragraphs")
    if not isinstance(paragraphs, list):
        return None, None, INVALID_COORDINATES
    found = _match(paragraphs, paragraph_key, ("paragraph",))
    if not found:
        return None, None, INVALID_COORDINATES
    if len(found) > 1:
        return None, None, AMBIGUOUS_PARAGRAPH
    paragraph = found[0]
    coordinates = {
        "kind": "page_paragraph",
        "page": page.get("page", key),
        "paragraph": paragraph.get("paragraph", paragraph_key),
    }
    return paragraph, coordinates, None


def _locate_cell(record, location):
    if any(field not in location for field in ("table", "row", "column")):
        return None, None, MISSING_COORDINATES
    row, column = location["row"], location["column"]
    if (isinstance(row, bool) or isinstance(column, bool)
            or not isinstance(row, int) or not isinstance(column, int)
            or row < 1 or column < 1):
        return None, None, INVALID_COORDINATES
    key = location["table"]
    if isinstance(key, bool) or not isinstance(key, (int, str)) or key == "":
        return None, None, INVALID_COORDINATES
    tables = record.get("tables")
    if not isinstance(tables, list):
        return None, None, INVALID_COORDINATES
    matches = _match(tables, key, ("table", "label"))
    if not matches:
        return None, None, INVALID_COORDINATES
    if len(matches) > 1:
        return None, None, AMBIGUOUS_TABLE
    table = matches[0]
    if isinstance(table.get("rows"), int) and row > table["rows"]:
        return None, None, INVALID_COORDINATES
    if isinstance(table.get("columns"), int) and column > table["columns"]:
        return None, None, INVALID_COORDINATES
    cells = table.get("cells")
    if not isinstance(cells, list):
        return None, None, INVALID_COORDINATES
    found = [cell for cell in cells
             if isinstance(cell, dict) and cell.get("row") == row and cell.get("column") == column]
    if not found:
        return None, None, INVALID_COORDINATES
    if len(found) > 1:
        return None, None, DUPLICATE_ROW
    cell = found[0]
    if cell.get("ocr") != OCR_SUPPORTED:
        return None, None, UNSUPPORTED_OCR_CELL
    coordinates = {
        "kind": "table_cell",
        "table": table.get("table", key),
        "row": row,
        "column": column,
    }
    return cell, coordinates, None


def _match(units, key, fields):
    """Units whose identifier equals ``key``; a string key also matches its
    textual form, so colliding identifiers surface as ambiguity, not as a pick."""
    found = []
    for unit in units:
        if not isinstance(unit, dict):
            continue
        hit = False
        for field in fields:
            value = unit.get(field)
            if value == key:
                hit = True
            elif isinstance(key, str) and value is not None and str(value) == key:
                hit = True
        if hit:
            found.append(unit)
    return found
