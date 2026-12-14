"""M04 DEV: necessary page-coordinate shape, not independent authenticity."""
import hashlib
import json
import unittest
from jarvis.core import MAX_BYTES, Refusal
from jarvis.memory import (DocumentGrant, DOCUMENT_SEGMENT_BYTES, document_page,
                           pinned_document_from_bytes)
from jarvis.hermes_document import _checked_projection, document_result

B = DOCUMENT_SEGMENT_BYTES
PATH = "fixture.md"


def fixture(data):
    oid = hashlib.sha1(("blob " + str(len(data)) + "\0").encode() + data).hexdigest()
    grant = DocumentGrant("fixture", "1" * 40, ((PATH, oid),))
    return grant, pinned_document_from_bytes(grant, PATH, oid, data)


def args(grant, **kw):
    return {"path": PATH, "commit": grant.commit, **kw}


def with_text(page, text):
    raw = text.encode("utf-8")
    return dict(page, text=text, end=page["start"] + len(raw),
                segment_sha256=hashlib.sha256(raw).hexdigest())


class ProjectionIntervalTests(unittest.TestCase):
    def reject(self, grant, page):
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(grant, args(grant, index=page["index"]), page)

    def accept(self, grant, page):
        wire = _checked_projection(grant, args(grant, index=page["index"]), page)
        self.assertEqual(wire, json.dumps(page, ensure_ascii=False, separators=(",", ":")))

    def test_first_page_shifted(self):
        grant, doc = fixture(b"a" * B + b"tail")
        page = document_page(doc, 0)
        self.reject(grant, dict(page, start=1, end=page["end"] + 1))

    def test_final_page_shifted(self):
        grant, doc = fixture(b"a" * B + b"tail")
        page = document_page(doc, 1)
        self.reject(grant, dict(page, start=page["start"] - 1, end=page["end"] - 1))

    def test_single_page_truncated_with_valid_segment_hash(self):
        grant, doc = fixture(b"abc")
        self.reject(grant, with_text(document_page(doc, 0), "ab"))

    def test_middle_offset_outside_possible_prefix(self):
        grant, doc = fixture(b"a" * (2 * B) + b"tail")
        page = document_page(doc, 1)
        self.reject(grant, dict(page, start=page["start"] - 4, end=page["end"] - 4))

    def test_underfilled_nonfinal_page(self):
        grant, doc = fixture(b"a" * B + b"tail")
        self.reject(grant, with_text(document_page(doc, 0), "a" * (B - 4)))

    def test_impossible_remaining_page_count(self):
        grant, doc = fixture(b"a" * B + b"tail")
        self.reject(grant, dict(document_page(doc, 0), segment_count=3))

    def test_real_canonical_pages_roundtrip(self):
        corpus = [b"", b"x", b"x" * (B - 1), b"x" * B, b"x" * (B + 1)]
        for char in ("x", "\u00e9", "\u20ac", "\U0001f600"):
            for gap in (1, 2, 3, 4):
                corpus.append(b"x" * (B - gap) + char.encode() + b"z" * (B + 7))
        # Force repeated 3-byte backoffs and a 65th page within the 1 MiB cap.
        unit = "\U0001f600".encode() + b"x" * (B - 7)
        long = b"x" * (B - 3) + unit * 63 + "\U0001f600".encode()
        long += b"x" * (MAX_BYTES - len(long))
        self.assertEqual(len(long), MAX_BYTES)
        _, large = fixture(long)
        self.assertEqual(len(large.segments), 65)
        corpus.append(long)
        for data in corpus:
            grant, doc = fixture(data)
            for index in range(max(1, len(doc.segments))):
                with self.subTest(size=len(data), index=index):
                    page = document_page(doc, index)
                    self.accept(grant, page)
                    if len(data) < MAX_BYTES:
                        projected = document_result(grant, args(grant, index=index),
                                                    lambda *_: doc, lambda: True)
                        self.assertEqual(projected, page)

    def test_find_and_find_many_unchanged(self):
        grant, doc = fixture(b"alpha\nbeta\nalpha\n")
        for request in (args(grant, find="alpha"), args(grant, find_many=["beta", "absent"])):
            row = document_result(grant, request, lambda *_: doc, lambda: True)
            self.assertEqual(json.loads(_checked_projection(grant, request, row)), row)
            self.assertEqual(row["model_coverage"], "EXCERPTS_ONLY")

    def test_nonfinal_page_when_remaining_fits_one_page(self):
        grant, doc = fixture(b"a" * B)
        page = dict(document_page(doc, 0), segment_count=2)
        self.reject(grant, with_text(page, "a" * (B - 3)))

    def test_final_page_of_unnecessary_ascii_split(self):
        grant, doc = fixture(b"a" * B)
        page = dict(document_page(doc, 0), index=1, segment_count=2, start=B - 3)
        self.reject(grant, with_text(page, "a" * 3))

    def test_first_scalar_width_excludes_previous_backoff(self):
        grant, doc = fixture(b"a" * (B + 1))
        page = dict(document_page(doc, 1), start=B - 3)
        self.reject(grant, with_text(page, "a" * 4))

    def test_too_many_future_pages_for_remaining_bytes(self):
        grant, doc = fixture(b"a" * (2 * B - 1))
        self.reject(grant, dict(document_page(doc, 0), segment_count=3))


if __name__ == "__main__":
    unittest.main(verbosity=2)
