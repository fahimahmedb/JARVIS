"""Necessary inclusion of LF-line sets; no unseen source authentication."""
import json
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from tests.test_m04_cross_query import fixture


def search(row, query):
    return next(s for s in row["searches"] if s["query"] == query)


class InclusionTests(unittest.TestCase):
    def accept(self, g, a, r):
        self.assertEqual(json.loads(_checked_projection(g, a, r)), r)

    def reject(self, g, a, r):
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(g, a, r)

    def cases(self):
        for short, long in (("ALP", "ALPHA"), ("é", "éβ"), ("😀", "😀Z")):
            for queries in ([short, long], [long, short]):
                yield short, long, queries

    def test_included_count_cannot_be_smaller(self):
        for short, long, queries in self.cases():
            with self.subTest(queries=queries):
                g, a, r, _ = fixture((long+"\n")*6, queries)
                self.accept(g, a, r)
                s = search(r, short)
                s.update(matching_lines=4, omitted=1)
                self.reject(g, a, r)

    def test_exclusive_suffix_lines_bound_difference(self):
        for short, long, queries in self.cases():
            with self.subTest(queries=queries):
                g, a, r, _ = fixture((long+"\n")*6+(short+"\n")*3, queries)
                self.accept(g, a, r)
                s = search(r, short)
                s.update(matching_lines=7, omitted=4)
                self.reject(g, a, r)

    def test_nominal_inclusion_and_unrelated(self):
        for short, long, queries in self.cases():
            for rows in ([], [long], [short], [long]*6,
                         [long]*6+[short]*3, [short]*5+[long]*3,
                         [long, short]*5, [short]*2+[long],
                         [long]*2+[short], ["x"*500+long]*6+[short],
                         [long, "x", short, long, short, long, short]):
                with self.subTest(queries=queries, length=len(rows)):
                    g, a, r, raw = fixture("\n".join(rows), queries)
                    self.accept(g, a, r)
                    for q in queries:
                        self.assertEqual(search(r,q)["matching_lines"],
                                         sum(q in line for line in raw.decode().split("\n")))
        g, a, r, _ = fixture("ALPHA\n"*6+"BETA\n"*2, ["BETA","ALPHA"])
        self.accept(g,a,r)


if __name__ == "__main__":
    unittest.main()
