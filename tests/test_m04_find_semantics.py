"""M04 DEV: necessary FIND producer semantics, not content authentication."""
import copy
import hashlib
import json
import random
import unittest

from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, DOCUMENT_SEGMENT_BYTES, pinned_document_from_bytes
from jarvis.hermes_document import document_result, _checked_projection

PATH = "fixture.md"


def fixture(data, **query):
    oid = hashlib.sha1(("blob " + str(len(data)) + "\0").encode() + data).hexdigest()
    grant = DocumentGrant("fixture", "1" * 40, ((PATH, oid),))
    doc = pinned_document_from_bytes(grant, PATH, oid, data)
    args = {"path": PATH, "commit": grant.commit, **query}
    return grant, args, document_result(grant, args, lambda *_: doc, lambda: True)


def oracle(data, query):
    """Independent byte-line enumeration and literal slice search."""
    found = []
    offset = 0
    for number, raw in enumerate(data.split(b"\n"), 1):
        line = raw.decode("utf-8")
        pos = next((i for i in range(len(line) - len(query) + 1)
                    if line[i:i + len(query)] == query), None)
        if pos is not None:
            start = pos - min(pos, 60)
            excerpt = line[start:start + 240]
            begin = offset + len(line[:start].encode("utf-8"))
            found.append({"line": number, "column": pos + 1,
                          "excerpt_start_column": start + 1, "excerpt": excerpt,
                          "excerpt_truncated": start != 0 or start + len(excerpt) != len(line),
                          "start_byte": begin, "end_byte": begin + len(excerpt.encode("utf-8"))})
        offset += len(raw) + 1
    return len(found), found[-3:]


class FindSemanticTests(unittest.TestCase):
    def accept(self, grant, args, row):
        self.assertEqual(json.loads(_checked_projection(grant, args, row)), row)

    def reject(self, grant, args, row):
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(grant, args, row)

    def change_hit(self, data, query, change, index=0):
        grant, args, row = fixture(data, find=query)
        self.accept(grant, args, row)
        bad = copy.deepcopy(row)
        change(bad["search"]["matches"][index])
        self.reject(grant, args, bad)

    def test_first_visible_occurrence(self):
        for data, query, later in ((b"Q Q", "Q", 3), (b"aaa", "aa", 2)):
            with self.subTest(data=data, query=query):
                self.change_hit(data, query, lambda hit: hit.update(column=later))

    def test_excerpt_window_start(self):
        self.change_hit(b"0123456789\nabcQtail\nmore", "Q",
                        lambda h: h.update(column=5, excerpt_start_column=2,
                                           excerpt_truncated=True))

    def test_excerpt_cannot_contain_lf(self):
        self.change_hit(b"abcQz\nmore", "Q", lambda h: h.update(excerpt="abcQ\n"))

    def test_truncation_flags(self):
        for data, flag in ((b"Q x", True), (b"x" * 70 + b"Qtail", False)):
            with self.subTest(data=data):
                self.change_hit(data, "Q", lambda h: h.update(excerpt_truncated=flag))

    def test_line_origin_needs_preceding_bytes(self):
        self.change_hit(b"Q\n" + b"x" * 100, "Q", lambda h: h.update(line=2))

    def test_interline_gap_needs_lf_bytes(self):
        self.change_hit(b"Q\nQ\n" + b"x" * 100, "Q",
                        lambda h: h.update(line=3), index=1)

    def test_omitted_matches_must_precede_shown(self):
        grant, args, row = fixture(b"Q\nQ\nQ\nQ\n" + b"x" * 100,
                                   find_many=["Q", "absent"])
        self.accept(grant, args, row)
        bad = copy.deepcopy(row)
        bad["searches"][0].update(matching_lines=5, omitted=2)
        self.reject(grant, args, bad)

    def test_matching_lines_need_query_and_lf_bytes(self):
        grant, args, row = fixture("éé\néé\néé".encode(), find="éé")
        self.accept(grant, args, row)
        bad = copy.deepcopy(row)
        bad["search"].update(matching_lines=4, omitted=1)
        self.reject(grant, args, bad)

    def test_nominal_producer_against_byte_line_oracle(self):
        corpus = ["", "Q Q\nQ", "aaa\n", "Q\r\nQ\rQ\u2028Q\u0085Q",
                  "Q\n\nQ\nx\nQ\nQ\nQ", "a" * 60 + "Q",
                  "a" * 61 + "Q", "Q" + "x" * 239, "Q" + "x" * 240,
                  "x" * 71 + "Q" + "é" * 240,
                  "x" * (DOCUMENT_SEGMENT_BYTES - 2) + "😀Q\nQ",
                  "é" * (DOCUMENT_SEGMENT_BYTES // 2 - 1) + "😀Q\nQ"]
        rng = random.Random(20261214)
        alphabet = ["a", "Q", "é", "😀", "\r", "\u2028", "\u0085", "\n", "\u0301"]
        for _ in range(64):
            corpus.append("".join(rng.choice(alphabet) for _ in range(rng.randrange(601))))
        queries = ["Q", "é", "😀", "aa"]
        for text in corpus:
            data = text.encode("utf-8")
            for query in ({"find": "Q"}, {"find_many": queries}):
                with self.subTest(size=len(data), query=query):
                    grant, args, row = fixture(data, **query)
                    self.accept(grant, args, row)
                    searches = [row["search"]] if "search" in row else row["searches"]
                    for search in searches:
                        count, hits = oracle(data, search["query"])
                        self.assertEqual((search["matching_lines"], search["shown"], search["omitted"]),
                                         (count, len(hits), count - len(hits)))
                        self.assertEqual([{k: v for k, v in h.items() if k != "pages"}
                                          for h in search["matches"]], hits)
        data = ("x" * 71 + "Q" * 128 + "tail").encode()
        grant, args, row = fixture(data, find="Q" * 128)
        self.accept(grant, args, row)
        count, hits = oracle(data, "Q" * 128)
        self.assertEqual(count, 1)
        self.assertEqual([{k: v for k, v in h.items() if k != "pages"}
                          for h in row["search"]["matches"]], hits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
