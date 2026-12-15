"""M06 DEV: verify a compact native M04 find or find_many result against complete pages.

The controller owns the current grant and running guard. The native tool
remains jarvis_document_page. No new tool, transport, memory or authority.
Accept only a quote actually present in a returned excerpt, reconstruct its
full context independently, and leave the factual claim UNKNOWN.
"""
from jarvis.core import Refusal, canonical
from jarvis.memory import (DocumentGrant, verify_document_pages,
                           document_matches, valid_document_query,
                           pinned_document_from_bytes, DOCUMENT_SEGMENT_BYTES)
from tools.m06_l10_transferred_receipt_dev import inspect_transferred_receipt


def _native_boundaries(doc):
    segments = doc.segments
    if type(doc.sha256) is not str or any(type(seg.text) is not str for seg in segments):
        return False
    for left, right in zip(segments, segments[1:]):
        gap = DOCUMENT_SEGMENT_BYTES - (left.end - left.start)
        if not 0 <= gap <= 3 or (gap and len(right.text[0].encode("utf-8")) <= gap):
            return False
    return True


def verify_find_receipt(grant, path, query, quote, pages, search_result, is_current):
    """Verify the existing single-search receipt (unchanged output)."""
    return _verify_search_receipt(grant,path,query,quote,pages,search_result,is_current)


def verify_find_many_receipt(grant, path, queries, query, quote, pages, search_result, is_current):
    """Verify the whole ordered batch and bind the quote to its selected query.

    queries is the exact find_many list from the controller-owned request,
    not a list inferred from the response. No partial batch is accepted.
    """
    return _verify_search_receipt(grant,path,query,quote,pages,search_result,is_current,
                                  queries=queries,many=True)


def _verify_search_receipt(grant, path, query, quote, pages, search_result, is_current,
                           *, queries=None, many=False):
    """Controller-side composition. Input must already be transport-bounded.

    This proves identity/context, not that a model actually attended to the
    excerpt, nor semantic truth or permission to act.
    """
    if type(grant) is not DocumentGrant or not callable(is_current):
        raise Refusal("FIND_CONTROLLER_REQUIRED")

    def current(g,p):
        try:
            return is_current(g,p) is True
        except Exception:
            return False

    if not current(grant,path):
        raise Refusal("TRANSFER_AUTHORITY_NOT_CURRENT")
    if not valid_document_query(query) or type(search_result) is not dict:
        raise Refusal("FIND_RESULT_INVALID")
    if many:
        if (type(queries) is not list or not 1<=len(queries)<=4
                or any(not valid_document_query(q) for q in queries)
                or len(set(queries))!=len(queries) or query not in queries):
            raise Refusal("FIND_RESULT_INVALID")
        queries = tuple(queries)
    doc = verify_document_pages(grant,path,pages)
    # Full coverage identifies bytes, not native page boundaries. Recompute
    # native pagination before comparing model-facing search coordinates.
    if not _native_boundaries(doc):
        raw = "".join(seg.text for seg in doc.segments).encode("utf-8")
        doc = pinned_document_from_bytes(grant,path,doc.blob,raw)
    expected = {"commit":doc.commit,"path":path,"source_blob":doc.blob,
                "source_sha256":doc.sha256,"source_bytes":doc.size,
                "segment_count":len(doc.segments),
                "controller_coverage":"COMPLETE_VERIFIED",
                "model_coverage":"EXCERPTS_ONLY",
                "search_semantics":"CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE"}
    if many:
        expected["searches"] = []
        for q in queries:
            if not current(grant,path):
                raise Refusal("TRANSFER_AUTHORITY_NOT_CURRENT")
            expected["searches"].append(document_matches(doc,q,3))
        selected = expected["searches"][queries.index(query)]
    else:
        expected["search"] = selected = document_matches(doc,query,3)
    try:
        # Canonical JSON distinguishes bool from integer and rejects nonfinite values.
        same = canonical(search_result) == canonical(expected)
    except (ValueError,TypeError,RecursionError):
        same = False
    if not same:
        raise Refusal("FIND_RESULT_MISMATCH")
    if not isinstance(quote,str) or not quote or not any(
            quote in hit["excerpt"] for hit in selected["matches"]):
        raise Refusal("QUOTE_NOT_IN_RETURNED_EXCERPTS")
    result = inspect_transferred_receipt(grant,path,quote,pages,current)
    if not current(grant,path):
        raise Refusal("TRANSFER_AUTHORITY_NOT_CURRENT")
    receipt = {**result,"model_coverage":"EXCERPTS_ONLY",
               "quote_visible_in_verified_excerpt":True}
    if many:
        receipt.update(verified_search_query=query, verified_batch_query_count=len(queries))
    return receipt
