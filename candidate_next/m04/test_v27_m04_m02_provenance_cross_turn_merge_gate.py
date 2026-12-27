import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m04_m02_provenance_cross_turn_merge_gate import (
    Citation, Turn, ProvenanceViolation, assert_zero_cross_turn_bleed,
    chat_regression_check, cross_turn_citation_bleed, merge_grounded_turns,
)


def fixtures():
    t1 = Turn("t1", ((0, 4),), (Citation("t1", (0, 4), "alpha"),))
    t2 = Turn("t2", ((0, 8), (10, 10)), (
        Citation("t2", (0, 8), "beta"), Citation("t2", (10, 10), "edge")))
    return t1, t2


class GateTests(unittest.TestCase):
    def test_merge_retains_turn_and_span(self):
        t1, t2 = fixtures()
        report = merge_grounded_turns((t1, t2))
        self.assertEqual([(c.turn_id, c.span) for c in report.citations],
                         [("t1", (0, 4)), ("t2", (0, 8)), ("t2", (10, 10))])
        self.assertEqual(report.cross_turn_bleed, 0)
        self.assertEqual(report.dropped_citations, 0)

    def test_bleed_check_measurably_zero(self):
        t1, t2 = fixtures()
        merged = merge_grounded_turns((t1, t2)).citations
        self.assertEqual(cross_turn_citation_bleed((t1, t2), merged), 0)
        self.assertTrue(assert_zero_cross_turn_bleed((t1, t2), merged))

    def test_boundary_adjacent_and_empty_spans_accepted(self):
        turns = (Turn("a", ((0, 0), (1, 2)), (Citation("a", (0, 0)),)),
                 Turn("b", ((0, 2),), (Citation("b", (0, 2)),)))
        report = merge_grounded_turns(turns)
        self.assertEqual(len(report.citations), 2)

    def test_dict_inputs_supported_for_chat_callers(self):
        turns = [{"turn_id": "x", "spans": [[1, 3]],
                  "citations": [{"turn_id": "x", "span": [1, 3], "quote": "q"}]}]
        report = merge_grounded_turns(turns)
        self.assertEqual(report.citations[0].text, "q")

    def test_dropped_turn_attribution_is_rejected(self):
        t1, t2 = fixtures()
        bad = [Citation(None, (0, 4)), *merge_grounded_turns((t1, t2)).citations[1:]]
        with self.assertRaisesRegex(ProvenanceViolation, "dropped turn attribution"):
            merge_grounded_turns((t1, t2), bad)

    def test_span_introduced_in_other_turn_is_rejected(self):
        t1, t2 = fixtures()
        bad = (Citation("t1", (10, 10)), Citation("t2", (0, 8)), Citation("t1", (0, 4)))
        with self.assertRaisesRegex(ProvenanceViolation, "not owned"):
            merge_grounded_turns((t1, t2), bad)
        self.assertEqual(cross_turn_citation_bleed((t1, t2), bad), 1)
        with self.assertRaisesRegex(ProvenanceViolation, "bleed detected: 1"):
            assert_zero_cross_turn_bleed((t1, t2), bad)

    def test_dropping_any_source_citation_is_rejected(self):
        t1, t2 = fixtures()
        kept = (Citation("t1", (0, 4)), Citation("t2", (0, 8)))
        with self.assertRaisesRegex(ProvenanceViolation, "dropped 1"):
            merge_grounded_turns((t1, t2), kept)
        with self.assertRaisesRegex(ProvenanceViolation, "dropped 2"):
            merge_grounded_turns((t1, t2), (Citation("t1", (0, 4)),))
        with self.assertRaisesRegex(ProvenanceViolation, "dropped 3"):
            merge_grounded_turns((t1, t2), ())

    def test_fabricated_span_even_in_same_turn_is_rejected(self):
        t1 = Turn("t1", ((0, 4), (5, 9)), (Citation("t1", (0, 4)),))
        with self.assertRaisesRegex(ProvenanceViolation, "did not originate"):
            merge_grounded_turns((t1,), (Citation("t1", (5, 9)),))

    def test_unknown_turn_is_rejected_and_counted_as_bleed(self):
        t1, _ = fixtures()
        c = Citation("ghost", (0, 4))
        with self.assertRaisesRegex(ProvenanceViolation, "unknown turn"):
            merge_grounded_turns((t1,), (c,))
        self.assertEqual(cross_turn_citation_bleed((t1,), (c,)), 1)

    def test_missing_span_and_invalid_coordinates_rejected(self):
        with self.assertRaisesRegex(ProvenanceViolation, "dropped span"):
            merge_grounded_turns((), ({"turn_id": "t", "span": None},))
        for span in ((-1, 2), (5, 4), (0,), (0.0, 1)):
            with self.assertRaises(ProvenanceViolation):
                merge_grounded_turns((), ({"turn_id": "t", "span": span},))

    def test_duplicate_turn_ids_and_unowned_source_citation_rejected(self):
        t = Turn("t", ((0, 1),), (Citation("t", (0, 1)),))
        with self.assertRaisesRegex(ProvenanceViolation, "duplicate turn"):
            merge_grounded_turns((t, t))
        bad_source = Turn("t", ((0, 1),), (Citation("t", (0, 2)),))
        with self.assertRaisesRegex(ProvenanceViolation, "source citation span"):
            merge_grounded_turns((bad_source,))

    def test_cross_bleed_count_negative_missing_attribution(self):
        t1, _ = fixtures()
        self.assertEqual(cross_turn_citation_bleed((t1,), ({"span": (0, 4)},)), 1)

    def test_chat_regression_check_exposes_zero_bleed(self):
        t1, t2 = fixtures()
        merged = merge_grounded_turns((t1, t2)).citations
        report = chat_regression_check((t1, t2), merged)
        self.assertEqual(report.cross_turn_bleed, 0)
        self.assertEqual(len(report.citations), 3)

    def test_chat_regression_check_rejects_drop_and_bleed(self):
        t1, t2 = fixtures()
        with self.assertRaises(ProvenanceViolation):
            chat_regression_check((t1, t2), (Citation("t1", (0, 4)),))
        bleed = (Citation("t1", (10, 10)), Citation("t2", (0, 8)), Citation("t2", (10, 10)))
        with self.assertRaises(ProvenanceViolation):
            chat_regression_check((t1, t2), bleed)


if __name__ == "__main__":
    unittest.main()
