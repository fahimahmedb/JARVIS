"""Tests for the M05 consultation reference/status candidate (lot G).

Positive: reference view built from _consultation_page-shaped synthetic
inputs, compared against the versioned function's own output.
Negative: literal markup stays text, control characters are neutralised,
absent receipt/referential => explicit non-attestation, schema refusals.
Offline, no network, no private content, no files written.
"""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from owner_1227g_dashboard_consultation_reference_display import (
    CandidateRefusal,
    build_view,
    esc,
    example_inputs,
    render_view,
    REFERENCE_ORDER,
    STATUS_RECEIPT_OK,
    STATUS_RECEIPT_MISSING,
    STATUS_REFERENTIAL_MISSING,
    STATUS_INCONSISTENT,
)

from jarvis.dashboard import _consultation_page, _PILOT_CSS


def make_inputs(**overrides):
    selection, review, item, document = example_inputs()
    for key, value in overrides.items():
        if key in selection:
            selection[key] = value
        elif key in review:
            review[key] = value
        elif key in item:
            item[key] = value
        else:
            raise AssertionError(f"unknown override {key}")
    return selection, review, item, document


def matching_receipt(selection, review, item, document):
    """A receipt consistent with the synthetic inputs."""
    entry = {
        "path": item["path"],
        "blob": item["blob"],
        "source_sha256": item["source_sha256"],
        "review_status": item["review_status"],
        "citation_sha256": item["citation_sha256"],
        "raw_wire_sha256": item["raw_wire_sha256"],
    }
    return {
        "review_sha256": review["review_sha256"],
        "profiled_fence_sha256": selection["profiled_fence_sha256"],
        "paths": [entry],
    }


class PositiveView(unittest.TestCase):
    def test_view_from_synthetic_inputs_without_receipt(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        self.assertEqual(view["view"], "CONSULTATION_REFERENCE_VIEW/1")
        self.assertEqual(view["status"], STATUS_RECEIPT_MISSING)
        self.assertFalse(view["attested_consultation"])
        self.assertEqual([r["label"] for r in view["references"]],
                         ["Tâche", "Version de la source", "Blob", "Source SHA-256",
                          "Demande SHA-256", "Liaison de la tentative",
                          "Avis M06 SHA-256", "Flux reçu SHA-256", "Citation SHA-256"])
        self.assertEqual(view["references"][0]["value"], "a" * 64)
        self.assertTrue(view["cited"])

    def test_reference_order_matches_reference_order_constant(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        keys = ("task_id", "commit", "blob", "source_sha256", "request_digest",
                "profiled_fence_sha256", "review_sha256", "raw_wire_sha256",
                "citation_sha256")
        self.assertEqual(tuple(REFERENCE_ORDER), keys)
        self.assertEqual(len(view["references"]), len(REFERENCE_ORDER))

    def test_matches_versioned_consultation_page_references(self):
        """The versioned _consultation_page must render the same references."""
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        page = _consultation_page(selection, review, item, document)
        for ref in view["references"]:
            self.assertIn(f"<dt>{ref['label']}</dt>", page)
            # Values appear chunked by 16 chars in the versioned page too.
            for i in range(0, len(ref["value"]), 16):
                self.assertIn(f"<span>{ref['value'][i:i+16]}</span>", page)

    def test_absent_document_drops_wire_reference_like_versioned_page(self):
        selection, review, item, _ = make_inputs()
        item = dict(item, review_status="NOT_REQUESTED",
                    citation_sha256=None, raw_wire_sha256=None,
                    wire_sha256=None)
        view = build_view(selection, review, item, None)
        labels = [r["label"] for r in view["references"]]
        self.assertNotIn("Flux reçu SHA-256", labels)
        self.assertNotIn("Citation SHA-256", labels)
        self.assertFalse(view["cited"])
        page = _consultation_page(selection, review, item, None)
        self.assertNotIn("Flux reçu SHA-256", page)
        self.assertIn("Aucune citation demandée pour cette source.", page)

    def test_matching_receipt_reports_matched_but_not_qualified(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        view = build_view(selection, review, item, document, receipt=receipt)
        self.assertEqual(view["status"], STATUS_RECEIPT_OK)
        self.assertFalse(view["attested_consultation"])

    def test_rendered_view_is_standalone_offline_fragment(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        page = render_view(view)
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertIn("Content-Security-Policy", page)
        self.assertNotIn("/api/status", page)
        self.assertNotIn("rafra", page.lower())
        self.assertIn("aucune consultation attestée", page)

    def test_versioned_page_reuses_pilot_css_without_server(self):
        selection, review, item, document = make_inputs()
        page = _consultation_page(selection, review, item, document)
        self.assertIn(_PILOT_CSS[:60], page)
        self.assertNotIn("/api/status", page)

    def test_main_self_check_runs_offline(self):
        import io
        from contextlib import redirect_stdout
        from owner_1227g_dashboard_consultation_reference_display import main
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--self-check"])
        self.assertEqual(code, 0)
        self.assertIn("DEV_CANDIDATE_ONLY", buffer.getvalue())

    def test_search_projection_preserves_text_and_positions(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        search = view["searches"][0]
        self.assertEqual(search["query"], "<script>alert(1)</script>")
        self.assertEqual(search["matching_lines"], 1)
        hit = search["matches"][0]
        self.assertEqual((hit["line"], hit["column"]), (3, 5))
        self.assertEqual(hit["excerpt_text"], "line &lt;script&gt;text")


class NegativeLiteralText(unittest.TestCase):
    def test_markup_in_query_and_excerpt_is_escaped_text(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        page = render_view(view)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("line &lt;script&gt;text", page)

    def test_markup_never_reaches_output_from_path_or_project(self):
        selection, review, item, document = make_inputs(project="<img=x>",
                                                      path="<b>evil</b>.md")
        item["path"] = "<b>evil</b>.md"
        document["path"] = "<b>evil</b>.md"
        view = build_view(selection, review, item, document)
        page = render_view(view)
        self.assertNotIn("<img=x>", page)
        self.assertNotIn("<b>evil</b>", page)
        self.assertIn("&lt;b&gt;evil&lt;/b&gt;.md", page)

    def test_control_and_directional_characters_become_u_plus(self):
        self.assertEqual(esc("a‮b"), "a[U+202E]b")
        self.assertEqual(esc("x\x07y"), "x[U+0007]y")
        self.assertEqual(esc("line break"), "line[U+2028]break")
        self.assertNotIn("‮", esc("a‮b"))

    def test_esc_quotes_like_html_escape(self):
        self.assertEqual(esc('a"b'), "a&quot;b")

    def test_control_char_in_reference_value_is_neutralised(self):
        selection, review, item, document = make_inputs()
        selection["project"] = "evil‮project"
        view = build_view(selection, review, item, document)
        self.assertEqual(view["project_text"], "evil[U+202E]project")
        page = render_view(view)
        self.assertNotIn("evil‮project", page)


class NegativeAbsentEvidence(unittest.TestCase):
    def test_absent_receipt_is_not_attested(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document, receipt=None)
        self.assertEqual(view["status"], STATUS_RECEIPT_MISSING)
        self.assertIn("aucune consultation attestée", view["status_text"])
        self.assertFalse(view["attested_consultation"])

    def test_receipt_without_the_piece_is_referential_absent(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        receipt["paths"] = [{"path": "other.md", "blob": "9" * 40,
                             "source_sha256": "8" * 64,
                             "review_status": "NOT_REQUESTED",
                             "citation_sha256": None, "raw_wire_sha256": None}]
        view = build_view(selection, review, item, document, receipt=receipt)
        self.assertEqual(view["status"], STATUS_REFERENTIAL_MISSING)
        self.assertFalse(view["attested_consultation"])

    def test_receipt_contradicting_blob_is_inconsistent(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        receipt["paths"][0]["blob"] = "9" * 40
        view = build_view(selection, review, item, document, receipt=receipt)
        self.assertEqual(view["status"], STATUS_INCONSISTENT)

    def test_receipt_contradicting_source_sha_is_inconsistent(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        receipt["paths"][0]["source_sha256"] = "0" * 64
        view = build_view(selection, review, item, document, receipt=receipt)
        self.assertEqual(view["status"], STATUS_INCONSISTENT)

    def test_receipt_contradicting_review_digest_is_inconsistent(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        receipt["review_sha256"] = "0" * 64
        view = build_view(selection, review, item, document, receipt=receipt)
        self.assertEqual(view["status"], STATUS_INCONSISTENT)

    def test_receipt_contradicting_fence_is_inconsistent(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        receipt["profiled_fence_sha256"] = "0" * 64
        view = build_view(selection, review, item, document, receipt=receipt)
        self.assertEqual(view["status"], STATUS_INCONSISTENT)

    def test_malformed_receipt_refused(self):
        selection, review, item, document = make_inputs()
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document, receipt="not a dict")

    def test_duplicate_receipt_path_refused(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        receipt["paths"].append(dict(receipt["paths"][0]))
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document, receipt=receipt)


class NegativeSchemaRefusals(unittest.TestCase):
    def test_extra_selection_key_refused(self):
        selection, review, item, document = make_inputs()
        selection["private_note"] = "secret"
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_missing_selection_key_refused(self):
        selection, review, item, document = make_inputs()
        del selection["task_id"]
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_item_path_mismatch_refused(self):
        selection, review, item, document = make_inputs()
        item["path"] = "other.md"
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_unknown_review_status_refused(self):
        selection, review, item, document = make_inputs()
        item["review_status"] = "VERIFIED_CONSULTATION"
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_malformed_review_refused(self):
        selection, _, item, document = make_inputs()
        with self.assertRaises(CandidateRefusal):
            build_view(selection, [], item, document)

    def test_bad_blob_oid_refused(self):
        selection, review, item, document = make_inputs()
        item["blob"] = "xyz"
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_document_path_mismatch_refused(self):
        selection, review, item, document = make_inputs()
        document["path"] = "elsewhere.md"
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_document_absent_with_literal_match_refused(self):
        selection, review, item, _ = make_inputs()
        item = dict(item, review_status="BOUND_TEXT_ONLY",
                    citation_sha256="5" * 64, raw_wire_sha256="3" * 64)
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, None)

    def test_hit_without_excerpt_refused(self):
        selection, review, item, document = make_inputs()
        del document["searches"][0]["matches"][0]["excerpt"]
        with self.assertRaises(CandidateRefusal):
            build_view(selection, review, item, document)

    def test_render_view_refuses_foreign_view(self):
        with self.assertRaises(CandidateRefusal):
            render_view({"view": "OTHER"})


class NonAttestationInvariant(unittest.TestCase):
    def test_every_status_stays_non_attesting(self):
        selection, review, item, document = make_inputs()
        receipt = matching_receipt(selection, review, item, document)
        variants = [None, receipt, "bad"]
        for receipt_arg in variants:
            if receipt_arg == "bad":
                with self.assertRaises(CandidateRefusal):
                    build_view(selection, review, item, document, receipt=receipt_arg)
                continue
            view = build_view(selection, review, item, document, receipt=receipt_arg)
            self.assertFalse(view["attested_consultation"])
            self.assertNotIn("attested_consultation\": true", render_view(view))

    def test_rendered_page_declares_no_attested_consultation(self):
        selection, review, item, document = make_inputs()
        view = build_view(selection, review, item, document)
        page = render_view(view)
        self.assertIn(view["status"], page)
        self.assertIn("aucune consultation attestée", page)


if __name__ == "__main__":
    unittest.main()
