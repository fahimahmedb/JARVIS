"""DEV evidence composition for RG05; not a runtime tool or evaluator.

Use the existing final-batch observer and full pinned-byte verifier together.
The caller supplies independently associated, authenticated captures. This
module cannot authenticate them, infer delivery/attention, or grant authority.
Only one outbound body and one current batch are supported. No persistence.
"""
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, MAX_DOCUMENT_SEGMENTS, verify_document_pages
from jarvis.model import strict_json
from m04_observed_projection import observe_document_projection


def observed_page_coverage(*, grant, path, body, body_sha256, expected_exchange,
                           body_exchange, body_provenance_confirmed, receipts):
    """Verify a complete pinned blob in the observed final tool-call batch.

    Receipts are independently pinned captures, not data extracted from the
    outbound body itself. Reconstruction order is source page index, not tool
    execution order. No union of distinct bodies and no inference about the
    model's current context from previous observations. No content returned.
    """
    def unknown(reason):
        return {"status": "UNKNOWN", "reason": reason,
                "delivery": "UNKNOWN", "interpretation": "UNKNOWN",
                "authority_granted": False}

    if (type(grant) is not DocumentGrant or type(path) is not str
            or path not in dict(grant.sources)
            or type(receipts) not in (tuple, list)
            or not 1 <= len(receipts) <= MAX_DOCUMENT_SEGMENTS):
        return unknown("COVERAGE_INPUT_INVALID")
    if body_provenance_confirmed is not True:
        return unknown("BODY_PROVENANCE_UNKNOWN")
    pages = {}
    fields = {"args", "call_id", "receipt", "receipt_sha256", "receipt_exchange",
              "provenance_confirmed"}
    try:
        for item in receipts:
            if type(item) is not dict or set(item) != fields:
                return unknown("COVERAGE_INPUT_INVALID")
            args = item["args"]
            if (type(args) is not dict or set(args) != {"path", "commit", "index"}
                    or args["path"] != path or args["commit"] != grant.commit
                    or type(args["index"]) is not int):
                return unknown("PAGE_SCOPE_MISMATCH")
            index = args["index"]
            if index in pages:
                return unknown("DUPLICATE_PAGE_INDEX")
            observed = observe_document_projection(
                grant=grant, body=body, body_sha256=body_sha256,
                expected_exchange=expected_exchange, body_exchange=body_exchange,
                **item)
            if (observed["status"], observed.get("kind")) != (
                    "EXACT_PROJECTION_IN_OBSERVED_OUTBOUND", "PAGE"):
                return unknown("PAGE_OBSERVATION_UNKNOWN")
            pages[index] = strict_json(item["receipt"].decode("utf-8"))
        # The existing verifier checks count, common identity, contiguous offsets,
        # per-segment hashes, whole SHA256 and Git blob hash against the grant.
        doc = verify_document_pages(grant, path, [pages[i] for i in sorted(pages)])
        return {"status": "COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH",
                "page_count": len(pages), "source_bytes": doc.size,
                "source_blob": doc.blob, "delivery": "UNKNOWN",
                "interpretation": "UNKNOWN", "authority_granted": False}
    except (Refusal, ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        return unknown("COVERAGE_NOT_VERIFIED")
