"""M04 DEV: necessary FIND interval/page geometry, not source authentication."""
import copy
import hashlib
import json
import unittest
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, DOCUMENT_SEGMENT_BYTES, pinned_document_from_bytes
from jarvis.hermes_document import document_result, _checked_projection

B = DOCUMENT_SEGMENT_BYTES
PATH = "fixture.md"


def fixture(data, **query):
    oid = hashlib.sha1(("blob " + str(len(data)) + "\0").encode() + data).hexdigest()
    grant = DocumentGrant("fixture", "1" * 40, ((PATH, oid),))
    doc = pinned_document_from_bytes(grant, PATH, oid, data)
    args = {"path": PATH, "commit": grant.commit, **query}
    row = document_result(grant, args, lambda *_: doc, lambda: True)
    return grant, args, row, doc


class FindIntervalTests(unittest.TestCase):
    def reject(self, grant, args, row):
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(grant, args, row)

    def accept(self, grant, args, row, doc):
        self.assertEqual(json.loads(_checked_projection(grant, args, row)), row)
        searches = [row["search"]] if "search" in row else row["searches"]
        raw = b"".join(seg.text.encode("utf-8") for seg in doc.segments)
        for search in searches:
            for hit in search["matches"]:
                lo, hi = hit["start_byte"], hit["end_byte"]
                self.assertEqual(raw[lo:hi], hit["excerpt"].encode("utf-8"))
                expected = sorted({i for pos in (lo, hi - 1)
                                   for i, s in enumerate(doc.segments) if s.start <= pos < s.end})
                self.assertEqual(hit["pages"], expected)

    def test_nonadjacent_pages(self):
        g, a, row, _ = fixture(b"NEEDLE\n" + b"x" * (3 * B), find="NEEDLE")
        row["search"]["matches"][0]["pages"] = [0, 2]
        self.reject(g, a, row)

    def test_page_before_excerpt(self):
        g, a, row, _ = fixture(b"x" * (2 * B) + b"\nNEEDLE", find="NEEDLE")
        row["search"]["matches"][0]["pages"] = [0]
        self.reject(g, a, row)

    def test_page_after_excerpt(self):
        g, a, row, _ = fixture(b"NEEDLE\n" + b"x" * (2 * B), find="NEEDLE")
        row["search"]["matches"][0]["pages"] = [1]
        self.reject(g, a, row)

    def test_omitted_crossing_page(self):
        g, a, row, _ = fixture(b"x" * (B - 2) + b"NEEDLE\n" + b"z" * B,
                               find_many=["NEEDLE", "absent"])
        hit = row["searches"][0]["matches"][0]
        self.assertEqual(hit["pages"], [0, 1])
        hit["pages"] = [0]
        self.reject(g, a, row)

    def test_impossible_page_count(self):
        g, a, row, _ = fixture(b"NEEDLE", find="NEEDLE")
        row["segment_count"] = 2
        self.reject(g, a, row)

    def test_count_requires_more_than_one_page_of_bytes(self):
        g, a, row, _ = fixture(b"NEEDLE\n" + b"x" * (B - 7), find="NEEDLE")
        self.assertEqual(row["source_bytes"], B)
        row["segment_count"] = 2
        self.reject(g, a, row)

    def test_count_requires_enough_bytes_for_penultimate_page(self):
        g, a, row, _ = fixture(b"NEEDLE\n" + b"x" * (2 * B - 11), find="NEEDLE")
        self.assertEqual(row["source_bytes"], 2 * B - 4)
        row["segment_count"] = 3
        self.reject(g, a, row)

    def test_reversed_or_overlapping_excerpt_intervals(self):
        g, a, row, _ = fixture(b"NEEDLE\nNEEDLE\n", find="NEEDLE")
        for kind in ("reversed", "overlap"):
            bad = copy.deepcopy(row)
            first, second = bad["search"]["matches"]
            if kind == "reversed":
                for key in ("start_byte", "end_byte"):
                    first[key], second[key] = second[key], first[key]
            else:
                for key in ("start_byte", "end_byte"):
                    second[key] = first[key]
            with self.subTest(kind=kind):
                self.reject(g, a, bad)

    def test_nominal_unicode_boundaries_and_empty(self):
        corpus = [b"", b"NEEDLE\nNEEDLE", b"NEEDLE\r\nNEEDLE", b"NEEDLE\n\nNEEDLE"]
        for scalar in ("x", "\u00e9", "\u20ac", "\U0001f600"):
            for backoff in (1, 2, 3, 4):
                corpus.append(b"x" * (B - backoff) + scalar.encode() + b"NEEDLE\nNEEDLE\n"
                              + b"z" * B + b"\nNEEDLE")
        for data in corpus:
            for query in ({"find": "NEEDLE"}, {"find_many": ["NEEDLE", "absent"]}):
                with self.subTest(size=len(data), query=query):
                    self.accept(*fixture(data, **query))

    def test_single_ascii_cannot_span_two_pages(self):
        g, a, row, _ = fixture(b"x" * (B-2) + b"\nQ\n" + b"z"*B, find="Q")
        hit = row["search"]["matches"][0]
        self.assertEqual((hit["start_byte"], hit["end_byte"], hit["pages"]), (B-1,B,[0]))
        hit["pages"] = [0,1]
        self.reject(g,a,row)

    def test_single_multibyte_scalar_cannot_span_two_pages(self):
        g, a, row, _ = fixture(b"x" * (B-3) + b"\n" + "\U0001f600".encode() + b"\n" + b"z"*B, find="\U0001f600")
        hit = row["search"]["matches"][0]
        self.assertEqual((hit["start_byte"], hit["end_byte"], hit["pages"]), (B-2,B+2,[1]))
        hit["pages"] = [0,1]
        self.reject(g,a,row)

    def test_ascii_interior_cut_cannot_back_off(self):
        g, a, row, _ = fixture(b"x" * (B-4) + b"\nQQ\n" + b"z"*B, find="QQ")
        hit = row["search"]["matches"][0]
        self.assertEqual((hit["start_byte"], hit["end_byte"], hit["pages"]), (B-3,B-1,[0]))
        hit["pages"] = [0,1]
        self.reject(g,a,row)

    def test_offsets_scoped_to_each_search(self):
        g, a, row, doc = fixture(b"ALPHA BETA\nALPHA BETA", find_many=["ALPHA", "BETA"])
        self.accept(g, a, row, doc)
        self.assertEqual(row["searches"][0]["matches"][0]["start_byte"],
                         row["searches"][1]["matches"][0]["start_byte"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
