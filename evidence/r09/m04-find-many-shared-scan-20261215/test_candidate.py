"""R09 isolated equivalence/STOP tests for the FIND_MANY shared scan candidate."""
import hashlib
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import jarvis.memory as memory
from jarvis.core import Refusal

EXPECTED_MEMORY_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"
EXPECTED_BRIDGE_BLOB = "e77afaed5b0722eb708af82a577d1851cda19d8b"


def git_blob_sha(path):
    data = Path(path).read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


if git_blob_sha(ROOT / "jarvis" / "memory.py") != EXPECTED_MEMORY_BLOB:
    raise SystemExit("MEMORY_SOURCE_PIN_MISMATCH")
if git_blob_sha(ROOT / "jarvis" / "hermes_document.py") != EXPECTED_BRIDGE_BLOB:
    raise SystemExit("BRIDGE_SOURCE_PIN_MISMATCH")

CANDIDATE = Path(__file__).with_name("candidate.py")
exec(compile(CANDIDATE.read_text(encoding="utf-8"), str(CANDIDATE), "exec"),
     memory.__dict__)
document_matches_many = memory.document_matches_many


def fixture(text):
    data = text.encode("utf-8")
    oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    grant = memory.DocumentGrant("fixture", "1" * 40, (("fixture.md", oid),))
    doc = memory.pinned_document_from_bytes(grant, "fixture.md", oid, data)
    return doc, data


def baseline(doc, queries, is_running=lambda: True):
    result = []
    for query in queries:
        if is_running() is not True:
            raise Refusal("DOCUMENT_REVOKED")
        result.append(memory.document_matches(doc, query, 3))
    return result


def byte_oracle(data, query):
    found = []
    offset = 0
    for number, raw in enumerate(data.split(b"\n"), 1):
        line = raw.decode("utf-8")
        column = next((i for i in range(len(line) - len(query) + 1)
                       if line[i:i + len(query)] == query), None)
        if column is not None:
            start = max(0, column - 60)
            end = min(len(line), start + 240)
            begin = offset + len(line[:start].encode("utf-8"))
            found.append({
                "line": number, "column": column + 1,
                "excerpt_start_column": start + 1,
                "excerpt": line[start:end],
                "excerpt_truncated": start > 0 or end < len(line),
                "start_byte": begin,
                "end_byte": begin + len(line[start:end].encode("utf-8")),
            })
        offset += len(raw) + 1
    return len(found), found[-3:]


class SharedFindManyTests(unittest.TestCase):
    def test_exact_baseline_and_independent_byte_oracle(self):
        cases = [
            "", "Q Q\nQ", "aaa\n", "Q\r\nQ\rQ\u2028Q\u0085Q",
            "Q\n\nQ\nx\nQ\nQ\nQ", "a" * 60 + "Q",
            "a" * 61 + "Q", "Q" + "x" * 239, "Q" + "x" * 240,
            "x" * 71 + "Q" + "é" * 240,
            "x" * (16384 - 2) + "😀Q\nQ",
            "é" * (16384 // 2 - 1) + "😀Q\nQ",
            ("alpha " + "é" * 500 + " beta\n") * 100,
            ("x" * 16380 + "ALPHA 😀 BETA\n") * 50,
        ]
        rng = random.Random(20261215)
        alphabet = ["a", "Q", "é", "😀", "\r", "\u2028", "\u0085",
                    "\n", "\u0301", "ALPHA", "BETA"]
        for _ in range(500):
            cases.append("".join(rng.choice(alphabet)
                                 for _ in range(rng.randrange(0, 3000))))
        queries = ["Q", "é", "😀", "ALPHA"]
        outputs = 0
        oracle_cases = 0
        for text in cases:
            doc, data = fixture(text)
            for selected in (queries[:3], queries):
                expected = baseline(doc, selected)
                actual = document_matches_many(doc, selected, lambda: True, 3)
                self.assertEqual(actual, expected)
                for search in actual:
                    count, hits = byte_oracle(data, search["query"])
                    self.assertEqual(search["matching_lines"], count)
                    self.assertEqual(search["shown"], len(hits))
                    self.assertEqual(search["omitted"], count - len(hits))
                    stripped = [{k: v for k, v in hit.items() if k != "pages"}
                                for hit in search["matches"]]
                    self.assertEqual(stripped, hits)
                    oracle_cases += 1
                outputs += len(actual)
        self.assertEqual(len(cases), 514)
        self.assertEqual(outputs, 3598)
        self.assertEqual(oracle_cases, 3598)

    def test_stop_is_observed_during_large_document_scan(self):
        doc, _ = fixture(("alpha beta gamma delta é 😀\n") * 30000)
        calls = {"count": 0}
        def running():
            calls["count"] += 1
            return calls["count"] < 2
        with self.assertRaisesRegex(Refusal, "DOCUMENT_REVOKED"):
            document_matches_many(doc, ["alpha", "beta", "gamma", "delta"],
                                  running, 3)
        self.assertEqual(calls["count"], 2)

    def test_stop_is_observed_between_queries_on_one_long_line(self):
        doc, _ = fixture(" ".join(["ALPHA BETA GAMMA DELTA"] * 30000))
        calls = {"count": 0}
        def running():
            calls["count"] += 1
            return calls["count"] < 2
        with self.assertRaisesRegex(Refusal, "DOCUMENT_REVOKED"):
            document_matches_many(doc, ["ALPHA", "BETA", "GAMMA", "DELTA"],
                                  running, 3)
        self.assertEqual(calls["count"], 2)

    def test_invalid_queries_fail_closed(self):
        doc, _ = fixture("alpha\nbeta\n")
        for queries in (["Q"], ["Q", "Q"], ["Q", "a", "b", "c", "d"],
                        ["Q", []], ["Q", {}], ["\n", "Q"]):
            with self.subTest(queries=queries):
                with self.assertRaisesRegex(Refusal, "DOCUMENT_SEARCH_INVALID"):
                    document_matches_many(doc, queries, lambda: True, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
