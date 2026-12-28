"""Positive and negative tests for the document page byte/line mapping fixture.

Mission: versioned ``document_page`` contract -- restitution of the lines and
bytes of one documentary page, UTF-8 fixtures with accents, LF separators, a
final line without LF, exact page identity; refusal of invalid indexes and of
pages of another identity; never a claim of having consulted the real document.

Run:
    python3 -m unittest discover -s candidate_next/m04 \
        -p test_owner_1227h_document_page_byte_line_mapping_fixture.py

Scope: isolated DEV candidate tests over in-memory fixture bytes only. No
network, no real document, no repository object read or written (the single
``git hash-object --stdin`` call is a local oracle over the same bytes),
no production effect, no product qualification. Zero skipped tests.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import subprocess
import sys
import unittest
from unittest.mock import patch

_THIS = pathlib.Path(__file__).resolve()
ROOT = _THIS.parents[2]
CANDIDATE = _THIS.parent / "owner_1227h_document_page_byte_line_mapping_fixture.py"
for entry in (str(ROOT), str(_THIS.parent)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from jarvis.core import MAX_BYTES, Refusal
from jarvis.memory import (
    DOCUMENT_PAGE_FIELDS,
    DOCUMENT_SEGMENT_BYTES,
    document_page,
    verify_document_pages,
)

import owner_1227h_document_page_byte_line_mapping_fixture as cand

# UTF-8 fixture: accents, two LF separators, final line without LF.
FIXTURE = ("Élève de première année — ligne avec accents éèêàç.\n"
           "Seconde ligne : Ñ, ü, « guillemets », ƒ.\n"
           "Chaîne finale sans LF")
FIXTURE_PATH = "memoire.txt"
DATA = FIXTURE.encode("utf-8")

# Long fixture: a short accented line, then a 20000-byte accented line that
# straddles the UTF-8 segment boundary, and a final line without LF.
BIG = ("Titre accenté — première ligne. \n" + "é" * 10000 + "\n"
       + "Chaîne finale sans LF")
BIG_DATA = BIG.encode("utf-8")

FOREIGN_DATA = ("Autre document — données privées.\nDernière ligne sans LF").encode("utf-8")

GRANT, DOC = cand.fixture_document(DATA, path=FIXTURE_PATH)
BIG_GRANT, BIG_DOC = cand.fixture_document(BIG_DATA, path="long.txt")
EMPTY_GRANT, EMPTY_DOC = cand.fixture_document(b"")
FOREIGN_GRANT, FOREIGN_DOC = cand.fixture_document(FOREIGN_DATA, path="autre.txt")
# Same bytes and path, different pinned commit: identity must still differ.
TWIN_GRANT, TWIN_DOC = cand.fixture_document(
    DATA, path=FIXTURE_PATH, commit=hashlib.sha1(b"twin-commit").hexdigest())

ALL_DOCS = (("fixture", GRANT, DOC, DATA),
            ("big", BIG_GRANT, BIG_DOC, BIG_DATA),
            ("empty", EMPTY_GRANT, EMPTY_DOC, b""))


def blob_oid(data: bytes) -> str:
    """Independent recomputation of the git blob object id."""
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def git_env():
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    env["GIT_CONFIG_SYSTEM"] = "/dev/null"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def all_pages(doc):
    """Every page of the document (one empty page for an empty document)."""
    return [cand.format_page(doc, i) for i in range(len(doc.segments))] or \
           [cand.format_page(doc, 0)]


def tampered(page, field):
    """A page copy with exactly one field forged."""
    bad = dict(page)
    value = bad[field]
    if field in ("source_bytes", "segment_count", "start", "end"):
        bad[field] = value + 1
    elif field in ("commit", "source_blob"):
        bad[field] = "a" * 40 if value != "a" * 40 else "b" * 40
    elif field in ("source_sha256", "segment_sha256"):
        zero = "0" * 64
        bad[field] = zero if value != zero else "1" * 64
    elif field == "path":
        bad[field] = value + "-forged"
    elif field == "text":
        bad[field] = value + "forgé"
    else:
        raise AssertionError("unhandled field %r" % field)
    return bad


class DocumentPageByteLineMappingFixtureTests(unittest.TestCase):
    """Substantive positive and negative evidence, local fixtures only."""

    # ------------------------------------------------------------------ #

    def test_pages_match_versioned_contract_exactly(self):
        """Every formatted page is byte-identical to document_page and identity-exact."""
        for name, grant, doc, data in ALL_DOCS:
            count = len(doc.segments)
            prev_end = 0
            for i, page in enumerate(all_pages(doc)):
                index = i if count else 0
                with self.subTest(doc=name, index=i):
                    self.assertEqual(set(page), set(DOCUMENT_PAGE_FIELDS))
                    self.assertEqual(page, document_page(doc, index))
                    self.assertEqual(page["commit"], doc.commit)
                    self.assertEqual(page["path"], doc.path)
                    self.assertEqual(page["source_blob"], doc.blob)
                    self.assertEqual(page["source_blob"], blob_oid(data))
                    self.assertEqual(page["source_sha256"],
                                     hashlib.sha256(data).hexdigest())
                    self.assertEqual(page["source_bytes"], len(data))
                    self.assertEqual(page["segment_count"], count)
                    self.assertEqual(page["index"], index)
                    self.assertEqual(page["start"], prev_end)
                    self.assertLessEqual(page["start"], page["end"])
                    raw = page["text"].encode("utf-8")
                    self.assertEqual(page["end"] - page["start"], len(raw))
                    self.assertEqual(page["segment_sha256"],
                                     hashlib.sha256(raw).hexdigest())
                    self.assertLessEqual(len(raw), DOCUMENT_SEGMENT_BYTES)
                prev_end = page["end"]
            self.assertEqual(prev_end, len(data))

    def test_pages_pass_versioned_verify_and_survive_json_round_trip(self):
        """Formatted pages are accepted unchanged by verify_document_pages."""
        for name, grant, doc, data in ALL_DOCS:
            pages = all_pages(doc)
            wire = json.loads(json.dumps(pages, ensure_ascii=False))
            self.assertEqual(wire, pages)
            with self.subTest(doc=name):
                self.assertEqual(verify_document_pages(grant, doc.path, wire), doc)

    def test_line_spans_bytes_terminators_and_final_line_without_lf(self):
        """Accents are bytes, LF separates, the final line has no LF."""
        self.assertIn("\n", FIXTURE)
        self.assertFalse(FIXTURE.endswith("\n"))
        self.assertTrue(any(c in FIXTURE for c in "éèêàçÑüƒâ—«»"))
        expected = FIXTURE.split("\n")
        spans = cand.line_spans(DOC)
        self.assertEqual(len(spans), len(expected))
        pos = 0
        for i, (span, text) in enumerate(zip(spans, expected), 1):
            raw = text.encode("utf-8")
            self.assertEqual(span["line"], i)
            self.assertEqual(span["text"], text)
            self.assertEqual(span["start"], pos)
            self.assertEqual(span["end"], pos + len(raw))
            self.assertEqual(DATA[span["start"]:span["end"]], raw)
            self.assertEqual(span["terminator"], "\n" if i < len(expected) else None)
            pos = span["end"] + (1 if i < len(expected) else 0)
        self.assertEqual(pos, len(DATA))
        self.assertTrue(spans[0]["terminator"])
        self.assertIsNone(spans[-1]["terminator"])
        # Multibyte proof: line byte length differs from character count.
        self.assertNotEqual(spans[0]["end"] - spans[0]["start"], len(spans[0]["text"]))
        self.assertEqual(b"".join(
            (span["text"].encode("utf-8")
             + (b"\n" if span["terminator"] else b"")) for span in spans), DATA)

    def test_format_page_lines_returns_exact_page_and_its_lines(self):
        mapping = cand.format_page_lines(DOC, 0)
        self.assertEqual(set(mapping), {"page", "lines", "attestation"})
        self.assertEqual(mapping["attestation"], cand.FIXTURE_ATTESTATION)
        self.assertEqual(mapping["page"], cand.format_page(DOC, 0))
        self.assertEqual(mapping["page"], document_page(DOC, 0))
        lines = mapping["lines"]
        self.assertEqual([ln["line"] for ln in lines], [1, 2, 3])
        for ln in lines:
            self.assertEqual(DATA[ln["start"]:ln["end"]], ln["text"].encode("utf-8"))
        self.assertEqual(lines[0]["start"], 0)
        self.assertEqual(lines[-1]["end"], len(DATA))
        self.assertIsNone(lines[-1]["terminator"])

    def test_utf8_boundary_backup_and_straddling_line(self):
        """The 16 KiB cut backs up to a UTF-8 boundary; the long line spans both pages."""
        self.assertEqual(len(BIG_DOC.segments), 2)
        cut = BIG_DOC.segments[0].end
        self.assertLessEqual(cut, DOCUMENT_SEGMENT_BYTES)
        self.assertGreaterEqual(cut, DOCUMENT_SEGMENT_BYTES - 3)
        self.assertLess(cut, DOCUMENT_SEGMENT_BYTES)  # backup actually happened
        self.assertNotEqual(BIG_DATA[cut] & 0xC0, 0x80)  # cut on a character boundary
        page0 = cand.format_page_lines(BIG_DOC, 0)
        page1 = cand.format_page_lines(BIG_DOC, 1)
        self.assertEqual([ln["line"] for ln in page0["lines"]], [1, 2])
        self.assertEqual([ln["line"] for ln in page1["lines"]], [2, 3])
        self.assertEqual(cand.line_pages(BIG_DOC, 2), (0, 1))
        self.assertEqual(page0["page"]["end"], page1["page"]["start"])
        self.assertEqual(page1["page"]["end"], len(BIG_DATA))
        self.assertEqual(verify_document_pages(BIG_GRANT, BIG_DOC.path,
                                               [page0["page"], page1["page"]]),
                         BIG_DOC)

    def test_empty_fixture_single_empty_page(self):
        page = cand.format_page(EMPTY_DOC, 0)
        self.assertEqual(page["segment_count"], 0)
        self.assertEqual(page["index"], 0)
        self.assertEqual(page["text"], "")
        self.assertEqual((page["start"], page["end"]), (0, 0))
        self.assertEqual(page["source_bytes"], 0)
        self.assertEqual(page["source_sha256"], hashlib.sha256(b"").hexdigest())
        self.assertEqual(page["source_blob"], blob_oid(b""))
        self.assertEqual(verify_document_pages(EMPTY_GRANT, EMPTY_DOC.path, [page]),
                         EMPTY_DOC)
        self.assertIs(cand.attest_page(EMPTY_DOC, page), page)
        mapping = cand.format_page_lines(EMPTY_DOC, 0)
        self.assertEqual(len(mapping["lines"]), 1)
        self.assertEqual(mapping["lines"][0]["text"], "")
        self.assertEqual(cand.line_pages(EMPTY_DOC, 1), (0,))
        with self.assertRaises(Refusal):
            cand.format_page(EMPTY_DOC, 1)

    def test_line_pages_inverse_mapping(self):
        self.assertEqual(cand.line_pages(DOC, 1), (0,))
        self.assertEqual(cand.line_pages(DOC, 3), (0,))
        self.assertEqual(cand.line_pages(BIG_DOC, 1), (0,))
        self.assertEqual(cand.line_pages(BIG_DOC, 2), (0, 1))
        self.assertEqual(cand.line_pages(BIG_DOC, 3), (1,))
        for bad in (0, -1, 4, 99, "1", None, 1.0, True):
            with self.subTest(bad=bad):
                with self.assertRaises(Refusal) as cm:
                    cand.line_pages(DOC, bad)
                self.assertEqual(str(cm.exception), "DOCUMENT_LINE_INDEX_MISMATCH")

    # ------------------------------------------------------------------ #

    def test_refuse_invalid_page_index(self):
        for doc_name, doc in (("fixture", DOC), ("empty", EMPTY_DOC)):
            for bad in (-1, 1, 5, "0", None, 1.0, True, [0], {"index": 0}):
                with self.subTest(doc=doc_name, index=bad):
                    with self.assertRaises(Refusal) as cm:
                        cand.format_page(doc, bad)
                    self.assertEqual(str(cm.exception),
                                     "DOCUMENT_SCOPE_OR_INDEX_MISMATCH")
                    with self.assertRaises(Refusal) as cm:
                        cand.format_page_lines(doc, bad)
                    self.assertEqual(str(cm.exception),
                                     "DOCUMENT_SCOPE_OR_INDEX_MISMATCH")
        for bad_doc in (None, "doc", 7, {}):
            with self.subTest(doc=bad_doc):
                with self.assertRaises(Refusal):
                    cand.format_page(bad_doc, 0)
                with self.assertRaises(Refusal):
                    cand.line_spans(bad_doc)
        page = cand.format_page(DOC, 0)
        for bad_index in (-1, 1, "0", None, 1.0, True):
            forged = dict(page)
            forged["index"] = bad_index
            with self.subTest(attest_index=bad_index):
                with self.assertRaises(Refusal) as cm:
                    cand.attest_page(DOC, forged)
                self.assertEqual(str(cm.exception),
                                 "DOCUMENT_SCOPE_OR_INDEX_MISMATCH")

    def test_refuse_page_of_another_identity(self):
        page = cand.format_page(DOC, 0)
        foreign = cand.format_page(FOREIGN_DOC, 0)
        twin = cand.format_page(TWIN_DOC, 0)
        self.assertNotEqual(foreign, page)
        self.assertNotEqual(twin, page)
        for label, other in (("foreign", foreign), ("twin-commit", twin)):
            with self.subTest(other=label):
                with self.assertRaises(Refusal) as cm:
                    cand.attest_page(DOC, other)
                self.assertEqual(str(cm.exception), "PAGE_IDENTITY_MISMATCH")
        # Every single-field forgery is refused, not trusted.
        for field in sorted(f for f in DOCUMENT_PAGE_FIELDS if f != "index"):
            forged = tampered(page, field)
            with self.subTest(field=field):
                with self.assertRaises(Refusal) as cm:
                    cand.attest_page(DOC, forged)
                self.assertEqual(str(cm.exception), "PAGE_IDENTITY_MISMATCH")
        # Swapping the index of a real multi-page document's pages.
        big0 = cand.format_page(BIG_DOC, 0)
        big1 = cand.format_page(BIG_DOC, 1)
        with self.assertRaises(Refusal) as cm:
            cand.attest_page(BIG_DOC, dict(big1, index=0))
        self.assertEqual(str(cm.exception), "PAGE_IDENTITY_MISMATCH")
        # Schema violations and non-dict input.
        for bad in (None, [], "page", 7, {}, {"index": 0},
                    {k: v for k, v in page.items() if k != "text"},
                    dict(page, extra=1)):
            with self.subTest(schema=type(bad).__name__ if not isinstance(bad, dict) else sorted(bad)):
                with self.assertRaises(Refusal) as cm:
                    cand.attest_page(DOC, bad)
                self.assertEqual(str(cm.exception), "PAGE_IDENTITY_MISMATCH")

    def test_attest_page_accepts_own_pages(self):
        for doc in (DOC, EMPTY_DOC):
            for page in all_pages(doc):
                self.assertIs(cand.attest_page(doc, page), page)
                wire = json.loads(json.dumps(page, ensure_ascii=False))
                self.assertEqual(cand.attest_page(doc, wire), page)
        for page in (cand.format_page(BIG_DOC, 0), cand.format_page(BIG_DOC, 1)):
            self.assertIs(cand.attest_page(BIG_DOC, page), page)

    # ------------------------------------------------------------------ #

    def test_refuse_invalid_fixture_bytes(self):
        with self.assertRaises(Refusal) as cm:
            cand.fixture_document("pas des octets")
        self.assertEqual(str(cm.exception), "FIXTURE_BYTES_REQUIRED")
        with self.assertRaises(Refusal) as cm:
            cand.fixture_document(b"\xff\xfe\x00\n")
        self.assertEqual(str(cm.exception), "DOCUMENT_NOT_UTF8")
        with self.assertRaises(Refusal) as cm:
            cand.fixture_document(b"x" * (MAX_BYTES + 1))
        self.assertEqual(str(cm.exception), "GIT_BLOB_TOO_LARGE")
        with self.assertRaises(Refusal) as cm:
            cand.fixture_document(b"ok", commit="not-a-commit")
        self.assertEqual(str(cm.exception), "INVALID_DOCUMENT_GRANT")

    def test_refuse_unsafe_grant_paths(self):
        for bad in ("", ".", "..", "../outside.txt", "a/../../b.txt",
                    "café.txt", "/etc/passwd", "dir/..", "x\x00y"):
            with self.subTest(path=bad):
                with self.assertRaises(Refusal) as cm:
                    cand.fixture_document(DATA, path=bad)
                self.assertEqual(str(cm.exception), "INVALID_DOCUMENT_GRANT")
        for bad in ("", "pro jet", "../proj"):
            with self.subTest(project=bad):
                with self.assertRaises(Refusal) as cm:
                    cand.fixture_document(DATA, project=bad)
                self.assertEqual(str(cm.exception), "INVALID_DOCUMENT_GRANT")
        # A nested granted path is a document-path label, not a filesystem read.
        nested_grant, nested_doc = cand.fixture_document(DATA, path="docs/memoire.txt")
        self.assertEqual(cand.format_page(nested_doc, 0)["path"], "docs/memoire.txt")
        self.assertEqual(cand.document_bytes(nested_doc), DATA)

    # ------------------------------------------------------------------ #

    def test_no_filesystem_network_or_subprocess_access(self):
        """Formatting works with open/socket/subprocess made to fail."""
        captured = {}
        with patch("builtins.open", side_effect=AssertionError("filesystem open")), \
             patch("socket.socket.connect", side_effect=AssertionError("network")), \
             patch("subprocess.run", side_effect=AssertionError("subprocess")), \
             patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
            grant, doc = cand.fixture_document(DATA, path=FIXTURE_PATH)
            captured["page"] = cand.format_page(doc, 0)
            captured["mapping"] = cand.format_page_lines(doc, 0)
            captured["spans"] = cand.line_spans(doc)
            captured["bytes"] = cand.document_bytes(doc)
            captured["attested"] = cand.attest_page(doc, cand.format_page(doc, 0))
            captured["attestation"] = cand.attestation()
        self.assertEqual(captured["bytes"], DATA)
        self.assertEqual(captured["page"], cand.format_page(DOC, 0))
        self.assertEqual(captured["mapping"], cand.format_page_lines(DOC, 0))
        self.assertEqual(captured["spans"], cand.line_spans(DOC))
        self.assertIs(captured["attested"], captured["attested"])
        att = captured["attestation"]
        self.assertEqual(att["provenance"], cand.FIXTURE_ATTESTATION)
        self.assertFalse(att["real_document_consulted"])
        self.assertFalse(att["live_head_consulted"])
        self.assertFalse(att["repository_or_network_access"])
        self.assertEqual(att["source"], "caller-supplied in-memory fixture bytes")
        self.assertEqual(att, cand.attestation())
        self.assertEqual(captured["mapping"]["attestation"], cand.FIXTURE_ATTESTATION)

    def test_blob_oid_matches_independent_git_oracle(self):
        """Local read-only oracle: git hashes the same bytes, no object is stored."""
        proc = subprocess.run(["git", "hash-object", "--stdin"], input=DATA,
                               capture_output=True, check=True, env=git_env())
        observed = proc.stdout.decode("ascii").strip()
        self.assertEqual(observed, blob_oid(DATA))
        self.assertEqual(observed, cand.git_blob_oid(DATA))
        self.assertEqual(observed, cand.format_page(DOC, 0)["source_blob"])

    def test_executable_candidate_cli(self):
        """The candidate runs standalone and emits pages plus a fixture attestation."""
        proc = subprocess.run(
            [sys.executable, str(CANDIDATE), "--text", FIXTURE, "--path", FIXTURE_PATH],
            capture_output=True, encoding="utf-8", timeout=60, env=git_env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(set(out), {"grant", "pages", "page_lines", "attestation"})
        self.assertEqual(out["pages"], [cand.format_page(DOC, 0)])
        self.assertEqual(out["page_lines"], [cand.format_page_lines(DOC, 0)])
        self.assertEqual(out["grant"]["commit"], DOC.commit)
        self.assertEqual(out["grant"]["sources"], [[FIXTURE_PATH, blob_oid(DATA)]])
        self.assertFalse(out["attestation"]["real_document_consulted"])
        self.assertEqual(out["attestation"]["provenance"],
                         cand.FIXTURE_ATTESTATION)


if __name__ == "__main__":
    unittest.main()
