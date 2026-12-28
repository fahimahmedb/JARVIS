#!/usr/bin/env python3
"""Tests for the L10 left/right quote-context candidate.

Positive: distinct lexical contexts left and right of a fictive occurrence,
verified position, geometry identical to the versioned ``quote_context``.
Negative: ambiguous multi-occurrence, absent, and identity only after
destructive normalisation, plus bounds and input-shape refusals.
No network, no external proof, no file outside the owned paths.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for entry in (str(HERE), str(REPO)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import owner_1227f_l10_receipt_quote_left_right_context as cand  # noqa: E402
from tools.m06_l10_receipt_dev import quote_context  # noqa: E402

MODULE_PATH = HERE / "owner_1227f_l10_receipt_quote_left_right_context.py"

TEXT = (
    "receipt_id: R-0001\n"
    "kind: synthetic receipt line\n"
    "left-anchor alpha beta TARGET gamma delta right-anchor\n"
    "trailer one\n"
)
QUOTE = "TARGET"

FICTIVE = "header\nleft words alpha beta TARGET gamma right words omega\nend\n"


class PositiveNeighbourGeometry(unittest.TestCase):
    def test_left_and_right_contexts_are_distinct_and_lexical(self):
        payload = cand.quote_neighbours(TEXT, QUOTE)
        self.assertEqual(payload["left"], "left-anchor alpha beta ")
        self.assertEqual(payload["right"], " gamma delta right-anchor")
        self.assertNotEqual(payload["left"], payload["right"])
        self.assertEqual(payload["left_tokens"], ["left-anchor", "alpha", "beta"])
        self.assertEqual(payload["right_tokens"], ["gamma", "delta", "right-anchor"])
        self.assertTrue(
            all(tok in payload["left"] for tok in payload["left_tokens"]))
        self.assertTrue(
            all(tok in payload["right"] for tok in payload["right_tokens"]))

    def test_position_is_verified_on_the_fictive_occurrence(self):
        payload = cand.quote_neighbours(FICTIVE, QUOTE)
        self.assertEqual(payload["line"], 2)
        lo, hi = payload["line_bounds"]
        line = FICTIVE[lo:hi]
        self.assertEqual(line,
                         payload["left"] + QUOTE + payload["right"])
        self.assertEqual(FICTIVE[payload["offset"]:payload["end"]], QUOTE)
        self.assertEqual(payload["offset"], lo + len(payload["left"]))
        self.assertEqual(payload["column"], len(payload["left"]) + 1)
        self.assertEqual(payload["length"], len(QUOTE))
        self.assertEqual(payload["line_context"], line)

    def test_geometry_matches_versioned_quote_context(self):
        for text, quote in (
            (TEXT, QUOTE),
            (FICTIVE, QUOTE),
            ("single line no newline TARGET tail\n", QUOTE),
            ("TARGET first line\nsecond\n", QUOTE),
            ("line one\r\nTARGET crlf neighbour\r\nline three\r\n", QUOTE),
            ("é最后一个 TARGET 行 context\n", QUOTE),
        ):
            with self.subTest(quote=quote, head=text[:12]):
                expected = quote_context(text, quote)
                payload = cand.quote_neighbours(text, quote)
                self.assertEqual(
                    (payload["line"], payload["line_context"]), expected)

    def test_quote_at_line_start_and_line_end(self):
        start = cand.quote_neighbours("TARGET right words\nnext\n", QUOTE)
        self.assertEqual(start["left"], "")
        self.assertEqual(start["column"], 1)
        self.assertEqual(start["right"], " right words")
        end = cand.quote_neighbours("alpha beta TARGET\nnext\n", QUOTE)
        self.assertEqual(end["right"], "")
        self.assertEqual(end["left"], "alpha beta ")
        self.assertEqual(end["line"], 1)

    def test_crlf_line_bound_excludes_carriage_return(self):
        payload = cand.quote_neighbours("a\r\nTARGET b\r\nc\r\n", QUOTE)
        self.assertEqual(payload["line_context"], "TARGET b")
        self.assertEqual(payload["line_bounds"], (3, 11))

    def test_byte_column_for_multibyte_left_context(self):
        payload = cand.quote_neighbours("ééé TARGET\n", QUOTE)
        self.assertEqual(payload["column"], 5)
        self.assertEqual(payload["byte_column"], 8)

    def test_ambiguous_overlapping_match_refused_like_versioned(self):
        for text, quote in (("aaa bbb aaa\n", "aaa"), ("aaaa", "aa")):
            with self.subTest(text=text, quote=quote):
                with self.assertRaisesRegex(ValueError, "QUOTE_NOT_EXACT"):
                    cand.quote_neighbours(text, quote)
                with self.assertRaisesRegex(ValueError, "QUOTE_NOT_EXACT"):
                    quote_context(text, quote)


class NegativeRefusals(unittest.TestCase):
    def assertRefused(self, text, quote, reason):
        with self.assertRaisesRegex(ValueError, reason):
            cand.quote_neighbours(text, quote)

    def test_absent_quote_refused_with_versioned_reason(self):
        self.assertRefused(TEXT, "ABSENT", "QUOTE_NOT_EXACT_OR_AMBIGUOUS")
        self.assertRefused(TEXT, "TARGETS", "QUOTE_NOT_EXACT_OR_AMBIGUOUS")
        with self.assertRaisesRegex(ValueError, "QUOTE_NOT_EXACT_OR_AMBIGUOUS"):
            quote_context(TEXT, "ABSENT")

    def test_multiple_occurrences_refused_even_across_lines(self):
        text = "TARGET one\nmiddle\nTARGET two\n"
        self.assertRefused(text, QUOTE, "QUOTE_NOT_EXACT_OR_AMBIGUOUS")
        with self.assertRaisesRegex(ValueError, "QUOTE_NOT_EXACT_OR_AMBIGUOUS"):
            quote_context(text, QUOTE)

    def test_identity_only_after_destructive_normalisation_is_refused(self):
        fixtures = [
            # non-breaking space versus plain space
            ("note TARGET\u00a0value\n", "TARGET value"),
            # CRLF/whitespace folding only
            ("receipt \r\n TARGET   value \r\n", "TARGET value"),
            # NFKC only (full-width letters)
            ("full width ＴＡＲＧＥＴ value\n", "TARGET value"),
            # case folding only
            ("mixed Target value here\n", "target"),
        ]
        for text, quote in fixtures:
            with self.subTest(quote=quote, text=text):
                self.assertTrue(
                    cand.normalization_only_match(text, quote),
                    "fixture must prove the identity needs normalisation")
                self.assertRefused(text, quote,
                                   "QUOTE_NOT_EXACT_OR_AMBIGUOUS")
                with self.assertRaisesRegex(ValueError, "QUOTE_NOT_EXACT"):
                    quote_context(text, quote)

    def test_normalisation_helper_reports_literal_hits_as_not_applicable(self):
        self.assertFalse(cand.normalization_only_match(TEXT, QUOTE))
        self.assertFalse(cand.normalization_only_match(TEXT, "absent"))
        self.assertFalse(cand.normalization_only_match(TEXT, ""))

    def test_shape_refusals_match_versioned_quote_context(self):
        cases = [
            (TEXT, ""),
            (TEXT, "two\nlines"),
            (TEXT, "carriage\rreturn"),
            (TEXT, 7),
            (None, QUOTE),
            (TEXT, ["TARGET"]),
            (TEXT, "TARGET\n"),
        ]
        for text, quote in cases:
            with self.subTest(quote=quote):
                self.assertRefused(text, quote, "ONE_LINE_QUOTE_REQUIRED")
                with self.assertRaisesRegex(ValueError, "ONE_LINE_QUOTE"):
                    quote_context(text, quote)

    def test_char_and_byte_context_bounds_enforced(self):
        long_char = "x" * 4097 + " " + QUOTE
        self.assertRefused(long_char + "\n", QUOTE, "QUOTE_CONTEXT_NOT_BOUNDED")
        long_byte = "é" * 3000 + " " + QUOTE
        self.assertLessEqual(len(long_byte), 4096)
        self.assertGreater(len(long_byte.encode("utf-8")), 4096)
        self.assertRefused(long_byte + "\n", QUOTE, "QUOTE_CONTEXT_NOT_BOUNDED")
        with self.assertRaisesRegex(ValueError, "QUOTE_CONTEXT_NOT_BOUNDED"):
            quote_context(long_char + "\n", QUOTE)

    def test_refusal_types_are_not_swallowed_as_values(self):
        class MyRefusal(ValueError):
            pass
        with self.assertRaises(MyRefusal):
            cand.quote_neighbours(TEXT, "nope", MyRefusal)


class Isolation(unittest.TestCase):
    def test_no_external_proof_no_network_no_files(self):
        source = MODULE_PATH.read_text(encoding="utf-8")
        for forbidden in ("socket", "urllib.request", "requests", "http.client",
                          "open(", "subprocess"):
            self.assertNotIn(forbidden, source)
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")):
            payload = cand.quote_neighbours(TEXT, QUOTE)
        self.assertEqual(payload["line"], 3)
        self.assertEqual(payload["left_tokens"][-1], "beta")

    def test_candidate_module_is_loadable_standalone(self):
        spec = importlib.util.spec_from_file_location("standalone_candidate",
                                                       MODULE_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        payload = module.quote_neighbours(FICTIVE, QUOTE)
        self.assertEqual(payload["column"], 23)
        with self.assertRaisesRegex(ValueError, "QUOTE_NOT_EXACT"):
            module.quote_neighbours(FICTIVE, "NOPE")


if __name__ == "__main__":
    unittest.main()
