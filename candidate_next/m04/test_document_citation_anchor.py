"""Deterministic local tests for the B123 M04 citation anchor DEV candidate.

Isolated candidate only: pure stdlib, no network, no model, no file parsing, no
external effect. The inputs are synthetic already-extracted records; this suite
checks the anchor validator itself and is not product qualification (Q).
Covered on purpose: positive PDF page/paragraph and table cell anchors, and the
negatives actual partial input, ambiguous page identifier, duplicate rows and
revoked source, plus missing/invalid coordinates, mismatched digest, page not
read, unsupported OCR cell, excerpt outside source and stale reordering.
"""
import inspect
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import document_citation_anchor as dca

SECRET_MARKER = "REVOKED-SECRET-MARKER-42"
PAGE_ONE_PARAGRAPH_ONE = "Le budget additionnel reste de 0 EUR."
PAGE_ONE_PARAGRAPH_TWO = "Oracle reste la ressource prioritaire."
PAGE_TWO_PARAGRAPH_ONE = "verifier deux fois, verifier deux fois."
CELL_QUANTITY = "quantite"
CELL_COUNT = "12"
CELL_COST = "cout"
CELL_AMOUNT = "0 EUR"

A_DIGEST = "a" * 64
B_DIGEST = "b" * 64
C_DIGEST = "c" * 64
D_DIGEST = "d" * 64


def current_record(document_id="DOC-A", digest=A_DIGEST, revision="r2"):
    """Synthetic, authorized, already-extracted PDF record with one table."""
    return {
        "document_id": document_id,
        "revision": revision,
        "digest": digest,
        "rights": "current",
        "extraction_status": "extracted",
        "coverage": {"units": 3, "extracted": 3, "status": "complete"},
        "pages": [
            {
                "page": 1,
                "label": "p1",
                "read": True,
                "extraction_status": "extracted",
                "paragraphs": [
                    {"paragraph": 1, "span_id": "sp-1", "extraction_status": "extracted",
                     "text": PAGE_ONE_PARAGRAPH_ONE},
                    {"paragraph": 2, "span_id": "sp-2", "extraction_status": "extracted",
                     "text": PAGE_ONE_PARAGRAPH_TWO},
                ],
            },
            {
                "page": 2,
                "label": "p2",
                "read": True,
                "extraction_status": "extracted",
                "paragraphs": [
                    {"paragraph": 1, "span_id": "sp-3", "extraction_status": "extracted",
                     "text": PAGE_TWO_PARAGRAPH_ONE},
                ],
            },
        ],
        "tables": [
            {
                "table": 1,
                "label": "t1",
                "rows": 2,
                "columns": 2,
                "cells": [
                    {"row": 1, "column": 1, "span_id": "sc-1", "ocr": "supported",
                     "extraction_status": "extracted", "text": CELL_QUANTITY},
                    {"row": 1, "column": 2, "span_id": "sc-2", "ocr": "supported",
                     "extraction_status": "extracted", "text": CELL_COUNT},
                    {"row": 2, "column": 1, "span_id": "sc-3", "ocr": "supported",
                     "extraction_status": "extracted", "text": CELL_COST},
                    {"row": 2, "column": 2, "span_id": "sc-4", "ocr": "supported",
                     "extraction_status": "extracted", "text": CELL_AMOUNT},
                ],
            },
        ],
    }


def partial_record():
    """Actual partial input: extraction stopped before the cited span."""
    record = current_record(document_id="DOC-B", digest=B_DIGEST, revision="r7")
    record["extraction_status"] = "partial"
    record["coverage"] = {"units": 2, "extracted": 1, "status": "partial"}
    record["pages"][0]["paragraphs"][1] = {"paragraph": 2, "span_id": "sp-8",
                                           "extraction_status": "partial", "text": None}
    return record


def revoked_record():
    record = current_record(document_id="DOC-C", digest=C_DIGEST, revision="r3")
    record["rights"] = "revoked"
    record["pages"][0]["paragraphs"] = [
        {"paragraph": 1, "span_id": "sp-9", "extraction_status": "extracted", "text": SECRET_MARKER},
    ]
    return record


def unknown_rights_record():
    record = current_record(document_id="DOC-D", digest=D_DIGEST, revision="r4")
    del record["rights"]
    return record


def page_reference(**overrides):
    reference = {
        "document_id": "DOC-A",
        "revision": "r2",
        "digest": A_DIGEST,
        "location": {"page": 1, "paragraph": 1, "span_id": "sp-1"},
        "excerpt": "budget additionnel",
    }
    reference.update(overrides)
    return reference


def cell_reference(**overrides):
    reference = {
        "document_id": "DOC-A",
        "revision": "r2",
        "digest": A_DIGEST,
        "location": {"table": 1, "row": 2, "column": 2, "span_id": "sc-4"},
        "excerpt": CELL_AMOUNT,
    }
    reference.update(overrides)
    return reference


def claim(*references, claim_id="CL-1"):
    return {"claim_id": claim_id, "text": "synthese du demandeur", "references": list(references)}


class CitationAnchorTests(unittest.TestCase):
    def verdict(self, *references, records=None):
        if records is None:
            records = [current_record(), partial_record(), revoked_record(), unknown_rights_record()]
        return dca.validate_citation_anchor(records, claim(*references))

    def reasons(self, result):
        return [entry["reason"] for entry in result["unresolved"]]

    # --- positive: PDF page/paragraph and table cell ----------------------
    def test_pdf_page_paragraph_exact_span_is_candidate(self):
        result = self.verdict(page_reference())
        self.assertEqual(result["status"], dca.STATUS_CANDIDATE)
        self.assertEqual(result["references_total"], 1)
        self.assertEqual(result["references_anchored"], 1)
        anchor = result["anchors"][0]
        self.assertEqual(anchor["coordinates"],
                         {"kind": "page_paragraph", "page": 1, "paragraph": 1})
        start = PAGE_ONE_PARAGRAPH_ONE.index("budget additionnel")
        self.assertEqual((anchor["start"], anchor["end"]), (start, start + len("budget additionnel")))
        self.assertEqual(PAGE_ONE_PARAGRAPH_ONE[anchor["start"]:anchor["end"]], "budget additionnel")
        self.assertEqual(anchor["excerpt"], "budget additionnel")
        self.assertEqual(anchor["extraction_status"], "extracted")
        self.assertEqual(result["unresolved"], [])

    def test_pdf_page_label_identifier_resolves(self):
        result = self.verdict(page_reference(location={"page": "p1", "paragraph": 1, "span_id": "sp-1"}))
        self.assertEqual(result["status"], dca.STATUS_CANDIDATE)
        self.assertEqual(result["anchors"][0]["coordinates"]["page"], 1)

    def test_explicit_offsets_map_exact_excerpt(self):
        start = PAGE_ONE_PARAGRAPH_ONE.index("budget additionnel")
        end = start + len("budget additionnel")
        location = {"page": 1, "paragraph": 1, "span_id": "sp-1", "start": start, "end": end}
        result = self.verdict(page_reference(location=location))
        self.assertEqual(result["status"], dca.STATUS_CANDIDATE)
        self.assertEqual((result["anchors"][0]["start"], result["anchors"][0]["end"]), (start, end))

    def test_table_cell_exact_span_is_candidate(self):
        result = self.verdict(cell_reference())
        self.assertEqual(result["status"], dca.STATUS_CANDIDATE)
        anchor = result["anchors"][0]
        self.assertEqual(anchor["coordinates"], {"kind": "table_cell", "table": 1, "row": 2, "column": 2})
        self.assertEqual((anchor["start"], anchor["end"]), (0, len(CELL_AMOUNT)))
        self.assertEqual(anchor["excerpt"], CELL_AMOUNT)

    def test_page_and_table_combined_claim_is_candidate(self):
        result = self.verdict(page_reference(), cell_reference())
        self.assertEqual(result["status"], dca.STATUS_CANDIDATE)
        self.assertEqual(result["references_anchored"], 2)
        self.assertEqual([a["coordinates"]["kind"] for a in result["anchors"]],
                         ["page_paragraph", "table_cell"])

    def test_repeated_run_is_deterministic_and_json_serializable(self):
        first = self.verdict(page_reference(), cell_reference())
        second = self.verdict(page_reference(), cell_reference())
        self.assertEqual(first, second)
        self.assertEqual(json.loads(json.dumps(first)), first)

    # --- negatives: actual partial input ----------------------------------
    def test_actual_partial_input_yields_partial_status(self):
        gap = {
            "document_id": "DOC-B",
            "revision": "r7",
            "digest": B_DIGEST,
            "location": {"page": 1, "paragraph": 2, "span_id": "sp-8"},
            "excerpt": "quelque chose",
        }
        result = self.verdict(page_reference(), gap)
        self.assertEqual(result["status"], dca.STATUS_PARTIAL)
        self.assertEqual(result["references_anchored"], 1)
        self.assertEqual(len(result["anchors"]), 1)
        self.assertEqual(self.reasons(result), [dca.EXTRACTION_UNAVAILABLE])
        self.assertNotIn("excerpt", result["unresolved"][0])

    def test_actual_partial_input_without_any_anchor_is_unknown(self):
        gap = {
            "document_id": "DOC-B",
            "revision": "r7",
            "digest": B_DIGEST,
            "location": {"page": 1, "paragraph": 2, "span_id": "sp-8"},
            "excerpt": "quelque chose",
        }
        result = self.verdict(gap)
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(result["anchors"], [])
        self.assertEqual(self.reasons(result), [dca.EXTRACTION_UNAVAILABLE])

    def test_partial_anchor_payload_missing_coordinates_rejected(self):
        result = self.verdict({"document_id": "DOC-A", "revision": "r2", "digest": A_DIGEST,
                               "excerpt": "budget"})
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.MISSING_COORDINATES])

    def test_half_supplied_offsets_rejected(self):
        location = {"page": 1, "paragraph": 1, "span_id": "sp-1", "start": 3}
        result = self.verdict(page_reference(location=location))
        self.assertEqual(self.reasons(result), [dca.INVALID_COORDINATES])

    def test_unit_level_partial_extraction_is_unavailable(self):
        record = current_record()
        record["pages"][0]["paragraphs"][0]["extraction_status"] = "pending"
        result = self.verdict(page_reference(), records=[record])
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.EXTRACTION_UNAVAILABLE])

    def test_coverage_status_gap_is_read_not_computed(self):
        record = current_record()
        record["coverage"] = {"units": 2, "extracted": 1, "status": "partial"}
        result = self.verdict(page_reference(), records=[record])
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.EXTRACTION_UNAVAILABLE])

    def test_missing_unit_text_is_unavailable(self):
        record = current_record()
        record["pages"][0]["paragraphs"][0]["text"] = None
        result = self.verdict(page_reference(), records=[record])
        self.assertEqual(self.reasons(result), [dca.EXTRACTION_UNAVAILABLE])

    # --- negatives: ambiguous page identifier and duplicate rows ----------
    def test_ambiguous_page_identifier_rejected(self):
        record = current_record()
        record["pages"].append({
            "page": 3, "label": "p1", "read": True, "extraction_status": "extracted",
            "paragraphs": [{"paragraph": 1, "span_id": "sp-5", "extraction_status": "extracted",
                            "text": PAGE_ONE_PARAGRAPH_TWO}],
        })
        location = {"page": "p1", "paragraph": 1, "span_id": "sp-1"}
        result = self.verdict(page_reference(location=location), records=[record])
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.AMBIGUOUS_PAGE])

    def test_ambiguous_page_identifier_by_number_string_rejected(self):
        record = current_record()
        record["pages"].append({
            "page": 3, "label": "1", "read": True, "extraction_status": "extracted",
            "paragraphs": [{"paragraph": 1, "span_id": "sp-5", "extraction_status": "extracted",
                            "text": PAGE_ONE_PARAGRAPH_TWO}],
        })
        location = {"page": "1", "paragraph": 1, "span_id": "sp-1"}
        result = self.verdict(page_reference(location=location), records=[record])
        self.assertEqual(self.reasons(result), [dca.AMBIGUOUS_PAGE])

    def test_duplicate_rows_rejected(self):
        record = current_record()
        record["tables"][0]["cells"].append(
            {"row": 2, "column": 2, "span_id": "sc-9", "ocr": "supported",
             "extraction_status": "extracted", "text": "doublon"})
        result = self.verdict(cell_reference(), records=[record])
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.DUPLICATE_ROW])

    def test_duplicate_paragraph_coordinates_rejected(self):
        record = current_record()
        record["pages"][0]["paragraphs"].append(
            {"paragraph": 1, "span_id": "sp-0", "extraction_status": "extracted",
             "text": PAGE_ONE_PARAGRAPH_TWO})
        result = self.verdict(page_reference(), records=[record])
        self.assertEqual(self.reasons(result), [dca.AMBIGUOUS_PARAGRAPH])

    # --- negatives: revoked source, no content leakage --------------------
    def test_revoked_source_is_unknown_without_content_leak(self):
        reference = {
            "document_id": "DOC-C",
            "revision": "r3",
            "digest": C_DIGEST,
            "location": {"page": 1, "paragraph": 1, "span_id": "sp-9"},
            "excerpt": SECRET_MARKER,
        }
        result = self.verdict(reference)
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(result["anchors"], [])
        self.assertEqual(self.reasons(result), [dca.RIGHTS_REVOKED])
        self.assertNotIn(SECRET_MARKER, json.dumps(result, ensure_ascii=False))

    def test_revoked_sibling_forces_fail_closed_without_any_excerpt(self):
        leaked = page_reference(excerpt="budget additionnel")
        revoked = {
            "document_id": "DOC-C",
            "revision": "r3",
            "digest": C_DIGEST,
            "location": {"page": 1, "paragraph": 1},
            "excerpt": SECRET_MARKER,
        }
        result = self.verdict(leaked, revoked)
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(result["anchors"], [])
        self.assertEqual(result["references_anchored"], 0)
        self.assertEqual(sorted(self.reasons(result)), sorted([dca.RIGHTS_REVOKED, dca.FAIL_CLOSED]))
        dumped = json.dumps(result, ensure_ascii=False)
        self.assertNotIn(SECRET_MARKER, dumped)
        self.assertNotIn("budget additionnel", dumped)

    def test_unknown_rights_fail_closed_without_content_leak(self):
        reference = {
            "document_id": "DOC-D",
            "revision": "r4",
            "digest": D_DIGEST,
            "location": {"page": 1, "paragraph": 1, "span_id": "sp-1"},
            "excerpt": "budget additionnel",
        }
        result = self.verdict(reference)
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.RIGHTS_NOT_CURRENT])
        self.assertNotIn("budget additionnel", json.dumps(result, ensure_ascii=False))

    # --- negatives: identity, coordinates, excerpt, staleness --------------
    def test_unknown_document_rejected(self):
        result = self.verdict(page_reference(document_id="DOC-UNKNOWN"))
        self.assertEqual(self.reasons(result), [dca.UNKNOWN_DOCUMENT])

    def test_mismatched_digest_rejected(self):
        result = self.verdict(page_reference(digest="f" * 64))
        self.assertEqual(self.reasons(result), [dca.DIGEST_MISMATCH])

    def test_missing_digest_rejected(self):
        reference = page_reference()
        del reference["digest"]
        result = self.verdict(reference)
        self.assertEqual(self.reasons(result), [dca.DIGEST_MISMATCH])

    def test_stale_revision_rejected(self):
        result = self.verdict(page_reference(revision="r1"))
        self.assertEqual(self.reasons(result), [dca.STALE_REVISION])

    def test_stale_reordering_rejected(self):
        location = {"page": 1, "paragraph": 1, "span_id": "sp-77"}
        result = self.verdict(page_reference(location=location))
        self.assertEqual(self.reasons(result), [dca.STALE_REORDERING])

    def test_stale_reordering_rejected_on_table_cell(self):
        location = {"table": 1, "row": 2, "column": 2, "span_id": "sc-77"}
        result = self.verdict(cell_reference(location=location))
        self.assertEqual(self.reasons(result), [dca.STALE_REORDERING])

    def test_page_not_read_rejected(self):
        record = current_record()
        record["pages"][0]["read"] = False
        result = self.verdict(page_reference(), records=[record])
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.PAGE_NOT_READ])

    def test_unsupported_ocr_cell_rejected(self):
        record = current_record()
        record["tables"][0]["cells"][3]["ocr"] = "unsupported"
        result = self.verdict(cell_reference(), records=[record])
        self.assertEqual(self.reasons(result), [dca.UNSUPPORTED_OCR_CELL])

    def test_unsupported_ocr_cell_without_ocr_status_rejected(self):
        record = current_record()
        del record["tables"][0]["cells"][3]["ocr"]
        result = self.verdict(cell_reference(), records=[record])
        self.assertEqual(self.reasons(result), [dca.UNSUPPORTED_OCR_CELL])

    def test_invalid_coordinates_rejected(self):
        far_page = page_reference(location={"page": 9, "paragraph": 1})
        zero_row = cell_reference(location={"table": 1, "row": 0, "column": 2})
        mixed = page_reference(location={"page": 1, "paragraph": 1, "table": 1, "row": 1, "column": 1})
        for reference in (far_page, zero_row, mixed):
            result = self.verdict(reference)
            self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
            self.assertEqual(self.reasons(result), [dca.INVALID_COORDINATES])
            self.assertEqual(result["anchors"], [])

    def test_excerpt_outside_source_rejected(self):
        beyond_end = page_reference(location={"page": 1, "paragraph": 1, "span_id": "sp-1",
                                              "start": 0, "end": 500})
        absent_text = page_reference(excerpt="phrase absente de la source")
        for reference in (beyond_end, absent_text):
            result = self.verdict(reference)
            self.assertEqual(self.reasons(result), [dca.EXCERPT_OUT_OF_SOURCE])
            self.assertEqual(result["anchors"], [])

    def test_excerpt_mismatch_rejected(self):
        start = PAGE_ONE_PARAGRAPH_ONE.index("budget additionnel")
        location = {"page": 1, "paragraph": 1, "span_id": "sp-1",
                    "start": start, "end": start + len("budget additionnel")}
        result = self.verdict(page_reference(location=location, excerpt="budget different"))
        self.assertEqual(self.reasons(result), [dca.EXCERPT_MISMATCH])

    def test_ambiguous_span_repeated_excerpt_rejected(self):
        location = {"page": 2, "paragraph": 1, "span_id": "sp-3"}
        result = self.verdict(page_reference(location=location, excerpt="verifier deux fois"))
        self.assertEqual(self.reasons(result), [dca.AMBIGUOUS_SPAN])
        start = PAGE_TWO_PARAGRAPH_ONE.index("verifier deux fois")
        with_offsets = {"page": 2, "paragraph": 1, "span_id": "sp-3",
                        "start": start, "end": start + len("verifier deux fois")}
        resolved = self.verdict(page_reference(location=with_offsets, excerpt="verifier deux fois"))
        self.assertEqual(resolved["status"], dca.STATUS_CANDIDATE)

    def test_missing_excerpt_rejected(self):
        reference = page_reference()
        del reference["excerpt"]
        result = self.verdict(reference)
        self.assertEqual(self.reasons(result), [dca.MISSING_EXCERPT])

    # --- fail closed and malformed input -----------------------------------
    def test_hard_rejection_drops_valid_sibling_anchor(self):
        bad = page_reference(location={"page": 1, "paragraph": 1, "span_id": "sp-77"})
        result = self.verdict(cell_reference(), bad)
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(result["anchors"], [])
        self.assertEqual(result["references_anchored"], 0)
        self.assertEqual(sorted(self.reasons(result)), sorted([dca.STALE_REORDERING, dca.FAIL_CLOSED]))
        self.assertNotIn(CELL_AMOUNT, json.dumps(result, ensure_ascii=False))

    def test_malformed_claim_never_raises(self):
        for broken in (None, [], "claim", {}, {"claim_id": "x"}, {"references": []},
                       {"references": [None, "ref", {}]}):
            result = dca.validate_citation_anchor([current_record()], broken)
            self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
            self.assertEqual(result["anchors"], [])

    def test_malformed_records_yield_unknown(self):
        result = dca.validate_citation_anchor(None, claim(page_reference()))
        self.assertEqual(result["status"], dca.STATUS_UNKNOWN)
        self.assertEqual(self.reasons(result), [dca.INVALID_INPUT])
        single = dca.validate_citation_anchor(current_record(), claim(page_reference()))
        self.assertEqual(single["status"], dca.STATUS_CANDIDATE)

    # --- distinct scope: not B23 projection, B55 coverage, B81, B92 --------
    def test_scope_stays_distinct_from_projection_coverage_extraction_synthesis(self):
        self.assertEqual(dca.DISTINCT_LOTS,
                         ("B23 projection", "B55 coverage", "B81 extraction result", "B92 brief synthesis"))
        functions = [name for name, value in vars(dca).items()
                     if inspect.isfunction(value) and value.__module__ == dca.__name__]
        self.assertIn("validate_citation_anchor", functions)
        for name in functions:
            for token in ("project", "coverage", "extract", "synthes", "brief", "ocr_run"):
                self.assertNotIn(token, name)
        imports = [line for line in inspect.getsource(dca).splitlines()
                   if line.startswith("import ") or line.startswith("from ")]
        self.assertEqual(imports, [])
        self.assertNotIn("socket", inspect.getsource(dca).split('"""')[2])
        self.assertNotIn("urlopen", inspect.getsource(dca).split('"""')[2])


if __name__ == "__main__":
    unittest.main()
