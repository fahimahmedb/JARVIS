"""M06 compares a real M04-generated receipt with synthetic local Git blobs."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

from dev.m04.owner_scenario import _prepare
from jarvis.core import Refusal, canonical, digest
from jarvis.m04_dossier import inspect_dossier, SCHEMA
from jarvis.m06_literal_review import main, review


class LiteralReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        # Repeated occurrences in one LF line, CRLF, a Unicode line separator
        # (not an LF), unqueried copies, negatives, and case sensitivity.
        words = "DIT DIT\nDIT fictif\r\nDIT\u2028DIT\nnon DIT\nDIT seulement comme exemple\n"
        data = {"ETAT.md": words.encode(), "alias.md": words.encode(),
                "notes.md": "contre-exemple; dit\n".encode(), "autre.md": b"RAPPORT\n"}
        cls.repo, commit, rows = _prepare(cls.root, data)
        for row, terms in zip(rows, [["DIT", "RAPPORT"], [], ["DIT"], ["RAPPORT"]]):
            row["queries"] = terms
        body = dict(schema=SCHEMA, repository="fahimahmedb/JARVIS", mode="LOCAL_MAIN_ONLY",
                    commit=commit, objective="Exemple fictif uniquement.", sources=rows,
                    primary_queries=["DIT", "RAPPORT"], minimum_contents=2)
        cls.raw = canonical(body).encode()
        cls.pin = digest(cls.raw)
        cls.receipt = inspect_dossier(cls.raw, expected_plan_sha256=cls.pin,
                                      root=cls.repo, mode="LOCAL_MAIN_ONLY")

    def checked(self, obj, mode="LOCAL_MAIN_ONLY", pin=None):
        return review(self.raw, self.pin if pin is None else pin,
                      canonical(obj).encode(), root=self.repo, mode=mode)

    def test_real_producer_and_independent_replay(self):
        r = self.checked(self.receipt)
        self.assertEqual((r["paths"], r["distinct_contents"], r["queries"],
                          r["references"], r["displayed_coordinates"]), (4,3,2,2,4))
        d = self.receipt["comparison"]["findings"][0]
        self.assertEqual(d["references"][0]["lines_shown"], [3,4,5])
        self.assertEqual(d["references"][0]["lines_omitted"], 2)
        self.assertEqual(d["not_requested_paths"], ["alias.md","autre.md"])
        self.assertEqual((d["lower_bound"],d["upper_bound"],d["verdict"]), (1,2,"UNKNOWN"))
        self.assertFalse(r["authority_granted"] or r["mission_qualified"])
        self.assertEqual(r["semantic_claim"], "UNKNOWN")
        self.assertNotIn("ETAT.md", canonical(r))

    def test_resealed_wrong_fields_each_refused(self):
        def set_value(root, path, value):
            for k in path[:-1]:
                root = root[k]
            root[path[-1]] = value
        f = ["comparison", "findings", 0]
        ref = f + ["references", 0]
        cases = [(ref+["lines_shown"],[1,2,3]), (ref+["matching_lines"],6),
                 (ref+["lines_omitted"],1), (ref+["path"],"alias.md"),
                 (f+["absent_paths"],["alias.md","notes.md"]),
                 (f+["upper_bound"],3), (f+["lower_bound"],True),
                 (f+["verdict"],"MET"), (f+["query"],"dit"),
                 (["retained_sources",0,"bytes"],0),
                 (["question_candidate","execution"],"DONE"),
                 (["model_used"],0), (["plan_sha256"],"0"*64)]
        for path, value in cases:
            with self.subTest(path=path):
                bad = deepcopy(self.receipt)
                set_value(bad, path, value)
                del bad["result_sha256"]
                bad["result_sha256"] = digest(canonical(bad).encode())
                with self.assertRaises(Refusal):
                    self.checked(bad)

    def test_separate_plan_pin_and_source_mode(self):
        with self.assertRaises(Refusal):
            self.checked(self.receipt, pin="0"*64)
        with self.assertRaises(Refusal):
            self.checked(self.receipt, mode="HISTORICAL_CAPTURE_ONLY")
        with self.assertRaises(Refusal):
            self.checked(dict(self.receipt, result_sha256="0"*64))

    def test_prose_not_endorsed(self):
        other = deepcopy(self.receipt)
        other["summary_fr"] = "La mission a été accomplie."
        del other["result_sha256"]
        other["result_sha256"] = digest(canonical(other).encode())
        checked = self.checked(other)
        self.assertFalse(checked["summary_fr_reviewed"] or checked["mission_qualified"])
        self.assertNotIn(other["summary_fr"], canonical(checked))

    def test_command_is_executable_and_leaves_no_source_in_output(self):
        req, rcpt = self.root / "plan.json", self.root / "receipt.json"
        req.write_bytes(self.raw)
        rcpt.write_text(canonical(self.receipt), encoding="utf-8")
        args = ["--dossier",str(req),"--expected-plan-sha256",self.pin,
                "--receipt",str(rcpt),"--repo-root",str(self.repo)]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(args), 0)
        self.assertEqual(json.loads(out.getvalue()), self.checked(self.receipt))
        rcpt.write_text("not JSON", encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(args), 2)
        self.assertEqual(json.loads(err.getvalue())["status"],"UNVERIFIED")
