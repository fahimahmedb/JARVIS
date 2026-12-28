"""Tests for M02→M04 grounding provenance span attribution."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_grounding_provenance_span_attribution import (
    GroundingSpan, ProvenanceReceipt, CitationPayload,
    JourneyResult, compute_receipt_id, m02_retrieve, m04_cite, journey,
)


def _corpus():
    return {
        "q1": {
            "source_id": "doc-42",
            "revision": "r7",
            "spans": [
                {"byte_start": 10, "byte_end": 50, "text": "hello"},
                {"byte_start": 60, "byte_end": 90, "text": "world"},
            ],
        }
    }


class TestNominal(unittest.TestCase):
    def test_journey_returns_citations_with_provenance(self):
        res = journey("q1", _corpus(), "r7")
        self.assertFalse(res.failed_closed)
        self.assertEqual(len(res.citations), 2)
        for c in res.citations:
            self.assertTrue(c.verified)
            self.assertEqual(c.outcome, "cited")
            self.assertEqual(c.span.source_id, "doc-42")
            self.assertEqual(c.span.revision, "r7")
            self.assertIn(c.provenance_receipt_id, res.citations[0].provenance_receipt_id)

    def test_shared_receipt_id(self):
        res = journey("q1", _corpus(), "r7")
        ids = {c.provenance_receipt_id for c in res.citations}
        self.assertEqual(len(ids), 1)

    def test_byte_offsets_present(self):
        res = journey("q1", _corpus(), "r7")
        self.assertEqual(res.citations[0].span.byte_start, 10)
        self.assertEqual(res.citations[0].span.byte_end, 50)


class TestBoundary(unittest.TestCase):
    def test_empty_spans_list(self):
        corpus = {"q": {"source_id": "s", "revision": "r", "spans": []}}
        res = journey("q", corpus, "r")
        self.assertFalse(res.failed_closed)
        self.assertEqual(len(res.citations), 0)

    def test_single_span_boundary(self):
        corpus = {"q": {"source_id": "s", "revision": "v1", "spans": [{"byte_start": 0, "byte_end": 1}]}}
        res = journey("q", corpus, "v1")
        self.assertEqual(res.citations[0].outcome, "cited")


class TestNegative(unittest.TestCase):
    def test_absent_receipt_fails_closed(self):
        res = m04_cite(None, "r7")
        self.assertTrue(res.failed_closed)
        self.assertIn("provenance_missing", res.errors[0])

    def test_revision_mismatch(self):
        receipt = ProvenanceReceipt(receipt_id="x", source_id="s", revision="r7", spans=[])
        res = m04_cite(receipt, "r9")
        self.assertTrue(res.failed_closed)
        self.assertIn("provenance_mismatch", res.errors[0])

    def test_missing_provenance_receipt_on_span(self):
        span = GroundingSpan(source_id="s", revision="r", byte_start=0, byte_end=5, provenance_receipt_id=None)
        receipt = ProvenanceReceipt(receipt_id="rid", source_id="s", revision="r", spans=[span])
        res = m04_cite(receipt, "r")
        self.assertEqual(res.citations[0].outcome, "provenance_missing")
        self.assertFalse(res.citations[0].verified)

    def test_invalid_byte_offsets(self):
        span = GroundingSpan(source_id="s", revision="r", byte_start=-1, byte_end=5, provenance_receipt_id="rid")
        receipt = ProvenanceReceipt(receipt_id="rid", source_id="s", revision="r", spans=[span])
        res = m04_cite(receipt, "r")
        self.assertEqual(res.citations[0].outcome, "provenance_missing")

    def test_query_not_in_corpus(self):
        res = journey("missing", _corpus(), "r7")
        self.assertTrue(res.failed_closed)
        self.assertIn("provenance_missing", res.errors[0])

    def test_inverted_offsets(self):
        span = GroundingSpan(source_id="s", revision="r", byte_start=10, byte_end=5, provenance_receipt_id="rid")
        receipt = ProvenanceReceipt(receipt_id="rid", source_id="s", revision="r", spans=[span])
        res = m04_cite(receipt, "r")
        self.assertEqual(res.citations[0].outcome, "provenance_missing")


if __name__ == "__main__":
    unittest.main()
