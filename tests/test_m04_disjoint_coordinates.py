"""Necessary disjoint FIND_MANY coordinates; not source authentication."""
import json
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from tests.test_m04_cross_query import fixture


def by_query(row, query):
    return next(s["matches"][0] for s in row["searches"] if s["query"] == query)


def relocate(hit, start):
    hit["end_byte"] = start + hit["end_byte"] - hit["start_byte"]
    hit["start_byte"] = start


class DisjointCoordinatesTests(unittest.TestCase):
    def contrast(self, text, mutation):
        for queries in (["ALPHA", "BETA"], ["BETA", "ALPHA"]):
            with self.subTest(order=queries):
                g, a, r, raw = fixture(text, queries)
                self.assertEqual(json.loads(_checked_projection(g, a, r)), r)
                left, right = (by_query(r, q) for q in ("ALPHA", "BETA"))
                for h in (left, right):
                    self.assertEqual(raw[h["start_byte"]:h["end_byte"]], h["excerpt"].encode())
                mutation(left, right)
                with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECTION_INVALID"):
                    _checked_projection(g, a, r)

    def test_reverse_line_order(self):
        def mutate(x, y):
            a, b = x["start_byte"], y["start_byte"]
            relocate(x, b)
            relocate(y, a)
        self.contrast("p"*1000+"\nALPHA"+"x"*500+"\n"+"p"*500+"BETA"+"z"*1000, mutate)

    def test_missing_lf_or_prefix(self):
        def mutate(x, y):
            relocate(y, x["end_byte"]+y["line"]-x["line"]+y["excerpt_start_column"]-2)
        self.contrast("p"*1000+"\nALPHA\n\n"+"p"*100+"BETA"+"z"*1000, mutate)

    def test_reverse_column_order(self):
        def mutate(x, y):
            a, b = x["start_byte"], y["start_byte"]
            relocate(x, b)
            relocate(y, a)
        self.contrast("p"*1000+"\nALPHA"+"x"*500+"BETA"+"z"*2000, mutate)

    def test_gap_too_few_utf8_bytes(self):
        def mutate(x, y):
            gap=y["excerpt_start_column"]-x["excerpt_start_column"]-len(x["excerpt"])
            self.assertGreater(gap, 0)
            relocate(y, x["end_byte"]+gap-1)
        self.contrast("p"*1000+"\nALPHA"+"x"*500+"BETA"+"z"*2000, mutate)

    def test_gap_too_many_utf8_bytes(self):
        def mutate(x, y):
            gap=y["excerpt_start_column"]-x["excerpt_start_column"]-len(x["excerpt"])
            self.assertGreater(gap, 0)
            relocate(y, x["end_byte"]+4*gap+1)
        self.contrast("p"*1000+"\nALPHA"+"x"*500+"BETA"+"z"*2000, mutate)

    def test_adjacent_columns_not_adjacent_bytes(self):
        def mutate(x, y):
            self.assertEqual(y["excerpt_start_column"], x["excerpt_start_column"]+len(x["excerpt"]))
            relocate(y, y["start_byte"]+1)
        self.contrast("p"*1000+"\nALPHA"+"x"*295+"BETA"+"z"*1000, mutate)

    def test_nominal_producer_and_frozen_byte_oracle(self):
        texts=[
            "ALPHA BETA", "BETA ALPHA", "p"*1000+"\nALPHA"+"x"*295+"BETA"+"z"*500,
            "p"*1000+"\nALPHA"+"x"*500+"BETA", "p"*1000+"\nBETA"+"x"*500+"ALPHA",
            "p"*1000+"\nALPHA"+"é😀"*300+"BETA",
            "p"*1000+"\nALPHA\r\n\n"+"é"*100+"BETA",
            "x"*16300+"ALPHA"+"😀"*300+"BETA"+"z"*500,
            "x"*16380+"ALPHA\nBETA", "ALPHA"+"x"*500+"BETA\nALPHA BETA\n",
            "ALPHA"+"x"*500+"BETA"+"z"*1000,
        ]
        for text in texts:
            for queries in (["ALPHA","BETA"],["BETA","ALPHA"]):
                with self.subTest(length=len(text), order=queries):
                    g,a,r,raw=fixture(text,queries)
                    self.assertEqual(json.loads(_checked_projection(g,a,r)),r)
                    for s in r["searches"]:
                        for h in s["matches"]:
                            self.assertEqual(raw[h["start_byte"]:h["end_byte"]], h["excerpt"].encode())


if __name__ == "__main__":
    unittest.main()
