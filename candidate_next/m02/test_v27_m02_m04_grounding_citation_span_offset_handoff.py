import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_grounding_citation_span_offset_handoff import (
    CitationSpan,
    compute_revision_digest,
    handoff_emit,
    m04_accept_gate,
)


class TestGroundingHandoff(unittest.TestCase):

    def setUp(self):
        self.source = b"hello world citation test"
        self.digest = compute_revision_digest(self.source)

    def test_nominal_emit_and_accept(self):
        span = handoff_emit("src1", self.source, 0, 5)
        result = m04_accept_gate(span, self.source, self.digest)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["cited_bytes_len"], 5)
        self.assertEqual(result["receipt_type"], "acceptance")
        self.assertEqual(result["source_id"], "src1")

    def test_handoff_carries_source_id_span_and_digest(self):
        span = handoff_emit("doc-42", self.source, 6, 11)
        self.assertEqual(span.source_id, "doc-42")
        self.assertEqual(span.span_start, 6)
        self.assertEqual(span.span_end, 11)
        self.assertEqual(span.revision_digest, self.digest)

    def test_stale_digest_refused(self):
        span = handoff_emit("src1", self.source, 0, 5)
        new_source = b"modified source content"
        stale_digest = "0" * 64
        result = m04_accept_gate(span, new_source, stale_digest)
        self.assertFalse(result["accepted"])
        self.assertIn("REVISION_DIGEST_STALE", result["reasons"])
        self.assertEqual(result["receipt_type"], "refusal")

    def test_span_exceeds_source(self):
        span = CitationSpan("s", 0, 999, self.digest)
        result = m04_accept_gate(span, self.source, self.digest)
        self.assertFalse(result["accepted"])
        self.assertIn("SPAN_EXCEEDS_SOURCE", result["reasons"])
        self.assertEqual(result["receipt_type"], "refusal")

    def test_inverted_span_refused(self):
        span = CitationSpan("s", 10, 3, self.digest)
        result = m04_accept_gate(span, self.source, self.digest)
        self.assertFalse(result["accepted"])
        self.assertIn("SPAN_INVERTED_OR_ZERO", result["reasons"])
        self.assertEqual(result["receipt_type"], "refusal")

    def test_zero_length_span_refused(self):
        span = CitationSpan("s", 5, 5, self.digest)
        result = m04_accept_gate(span, self.source, self.digest)
        self.assertFalse(result["accepted"])
        self.assertIn("SPAN_INVERTED_OR_ZERO", result["reasons"])
        self.assertEqual(result["receipt_type"], "refusal")

    def test_boundary_full_span(self):
        span = handoff_emit("s", self.source, 0, len(self.source))
        result = m04_accept_gate(span, self.source, self.digest)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["cited_bytes_len"], len(self.source))

    def test_boundary_one_byte_span_at_end(self):
        span = handoff_emit("s", self.source, len(self.source) - 1, len(self.source))
        result = m04_accept_gate(span, self.source, self.digest)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["cited_bytes_len"], 1)

    def test_empty_source_id_rejected(self):
        with self.assertRaises(ValueError):
            CitationSpan("", 0, 1, self.digest)

    def test_negative_offsets_rejected(self):
        with self.assertRaises(ValueError):
            CitationSpan("s", -1, 5, self.digest)

    def test_stale_span_exceeding_new_source(self):
        old_source = b"short"
        new_source = b"tiny"
        old_digest = compute_revision_digest(old_source)
        span = CitationSpan("s", 0, 6, old_digest)
        result = m04_accept_gate(span, new_source, compute_revision_digest(new_source))
        self.assertFalse(result["accepted"])
        self.assertIn("SPAN_EXCEEDS_SOURCE", result["reasons"])
        self.assertIn("REVISION_DIGEST_STALE", result["reasons"])
        self.assertEqual(result["receipt_type"], "refusal")


if __name__ == "__main__":
    unittest.main()
