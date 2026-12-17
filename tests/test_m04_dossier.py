"""Targeted offline documentary handoff: keep unread distinct from absent."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dev.m04.owner_scenario import _prepare
from dev.m04.run_dossier import (ABSENT, ADMIT, DENY, PATHS, SFD, evaluate, request)
from jarvis.core import Refusal, canonical, digest
from jarvis.m04_dossier import _screen, inspect_dossier, parse_dossier, SCHEMA
from jarvis.memory import GitMemory


class TargetedDossierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="m04-targeted-tests-")
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        cls.repo, cls.docs, cls.body, cls.raw = request(cls.root)
        cls.pin = digest(cls.raw)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="extra-", dir=self.root)
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-S", "-m", "jarvis.m04_dossier", *args],
            cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True,
            env={"PATH": os.defpath, "LANG": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"},
            timeout=15, check=False)

    def test_selective_dossier_has_precise_unknown_and_stable_receipt(self):
        fn = self.work / "dossier.json"
        fn.write_bytes(self.raw)
        opts = ["--repo-root", str(self.repo), "--dossier", str(fn), "--expected-plan-sha256", self.pin]
        a, t = self.cli(*opts), self.cli(*opts, "--texte")
        self.assertEqual((a.returncode, a.stderr, t.returncode, t.stderr), (0, "", 0, ""))
        self.assertEqual(self.cli(*opts).stdout, a.stdout)
        data = json.loads(a.stdout)
        result = evaluate(self.body, self.docs, data)
        self.assertEqual((result[ADMIT]["lower_bound"], result[ADMIT]["upper_bound"],
                          result[ADMIT]["verdict"]), (3, 4, "MET"))
        self.assertEqual((result[DENY]["lower_bound"], result[DENY]["upper_bound"],
                          result[DENY]["verdict"]), (2, 3, "UNKNOWN"))
        self.assertEqual(result[DENY]["not_requested_paths"], [SFD])
        self.assertNotIn(SFD, result[DENY]["absent_paths"])
        self.assertEqual(data["comparison"]["review"], "NO_INDEPENDENT_REVIEW")
        self.assertEqual(data["profile_screen"]["logical_observations"], 54)
        self.assertEqual(data["profile_screen"]["paths"][2]["pages"], 41)
        self.assertEqual(data["profile_screen"]["status"], "M06_REVIEW_STILL_REQUIRED")
        self.assertEqual(data["question_candidate"]["manifest"], self.body["sources"])
        self.assertEqual(data["question_candidate"]["execution"], "NOT_STARTED")
        self.assertNotIn("request_origin", data["question_candidate"])
        self.assertNotIn(str(self.root), a.stdout)
        self.assertNotIn("Dossier synth", a.stdout)
        self.assertIn("Non interrogés : " + SFD, t.stdout)
        self.assertIn("indéterminé", t.stdout)
        self.assertIn("M06", t.stdout)
        sha = data.pop("result_sha256")
        self.assertIn(sha, t.stdout)
        self.assertEqual(sha, digest(canonical(data).encode("utf-8")))

    def test_unknown_copy_does_not_inflate_evidence(self):
        base = dict(self.body)
        docs = {"ETAT.md": b"yes by agreement\n", "copy.md": b"yes by agreement\n",
                "check.md": b"no by verification\n"}
        repo, commit, rows = _prepare(self.work, docs)
        base.update(commit=commit, sources=[
            dict(path=row["path"], blob_oid=row["blob_oid"], sha256=row["sha256"], queries=query)
            for row, query in zip(rows, [["yes"], [], ["no"]], strict=True)],
            primary_queries=["yes", "no"], minimum_contents=2)
        raw = canonical(base).encode()
        result = inspect_dossier(raw, expected_plan_sha256=digest(raw),
                                 root=repo, mode="LOCAL_MAIN_ONLY")
        by_query = {d["query"]: d for d in result["comparison"]["findings"]}
        self.assertEqual(by_query["yes"]["not_requested_paths"], ["copy.md", "check.md"])
        self.assertEqual((by_query["yes"]["lower_bound"], by_query["yes"]["upper_bound"]), (1, 2))
        self.assertEqual(result["comparison"]["distinct_contents"], 2)
        self.assertEqual(result["profile_screen"]["paths"][1]["status"], "NOT_REQUESTED")

    def test_a_global_query_can_be_legal_but_has_no_citable_hit(self):
        repo, docs, body, raw = request(self.work, mode="global")
        result = inspect_dossier(raw, expected_plan_sha256=digest(raw), root=repo,
                                 mode="LOCAL_MAIN_ONLY")
        checked = evaluate(body, docs, result)
        self.assertEqual(checked[ABSENT]["upper_bound"], 0)
        self.assertEqual(len(result["profile_screen"]["paths"]), 7)
        self.assertTrue(all(p["status"] == "NO_LITERAL_MATCH" for p in result["profile_screen"]["paths"]))
        self.assertEqual(result["profile_screen"]["status"], "NOT_READY_FOR_PROFILED_DEV")
        self.assertEqual(result["profile_screen"]["native_receipt"], "NOT_CREATED")
        self.assertFalse(result["profile_screen"]["permission_granted"])

    def test_missing_query_not_the_same_as_no_match(self):
        for mode, expected in (("not_requested", "NOT_REQUESTED"), ("no_match", "NO_LITERAL_MATCH")):
            with self.subTest(mode=mode):
                directory = self.work / mode
                directory.mkdir()
                repo, docs, body, raw = request(directory, mode=mode)
                result = inspect_dossier(raw, expected_plan_sha256=digest(raw), root=repo,
                                         mode="LOCAL_MAIN_ONLY")
                evaluate(body, docs, result)
                screen = result["profile_screen"]
                self.assertEqual(screen["status"], "NOT_READY_FOR_PROFILED_DEV")
                self.assertEqual(screen["paths"][4]["status"], expected)
                self.assertEqual(screen["logical_observations"], 53 if mode == "not_requested" else 54)

    def test_same_commit_same_counts_do_not_mean_the_same_request(self):
        changed = deepcopy(self.body)
        # Move one observed positive from delivery to the log, on the same
        # exact commit. The count survives; the provenance does not.
        changed["sources"][5]["queries"] = [DENY, "Dossier synthétique 6"]
        changed["sources"][6]["queries"].append(ADMIT)
        raw = canonical(changed).encode()
        with self.assertRaisesRegex(Refusal, "M04_DOSSIER_PIN"):
            inspect_dossier(raw, expected_plan_sha256=self.pin, mode="LOCAL_MAIN_ONLY", root=self.repo)
        a = inspect_dossier(self.raw, expected_plan_sha256=self.pin, mode="LOCAL_MAIN_ONLY", root=self.repo)
        b = inspect_dossier(raw, expected_plan_sha256=digest(raw), mode="LOCAL_MAIN_ONLY", root=self.repo)
        first = {row["query"]: row for row in a["comparison"]["findings"]}[ADMIT]
        second = {row["query"]: row for row in b["comparison"]["findings"]}[ADMIT]
        self.assertEqual((first["lower_bound"], first["upper_bound"], first["verdict"]),
                         (second["lower_bound"], second["upper_bound"], second["verdict"]))
        self.assertEqual(a["commit"], b["commit"])
        self.assertNotEqual(first["references"], second["references"])
        self.assertNotEqual(a["question_candidate"], b["question_candidate"])
        self.assertNotEqual(a["result_sha256"], b["result_sha256"])

    def test_source_disagreement_or_revoked_root_withholds_result(self):
        changed = deepcopy(self.body)
        changed["sources"][-1]["sha256"] = "0"*64
        raw = canonical(changed).encode()
        with self.assertRaisesRegex(Refusal, "M04_DOSSIER_SOURCE_PIN"):
            inspect_dossier(raw, expected_plan_sha256=digest(raw), root=self.repo,
                            mode="LOCAL_MAIN_ONLY")

        class Changing:
            def __init__(self, copy, commit):
                self.read_count = 0
                self.head_count = 0
                self.copy, self.commit = copy, commit

            def read_document(self, *args):
                self.read_count += 1
                return self.copy.read_document(*args)

            def head(self):
                self.head_count += 1
                return self.commit if self.head_count == 1 else "e"*40

        changing = Changing(GitMemory(self.repo.parent, self.repo.name, "JARVIS"), self.body["commit"])
        with patch("jarvis.m04_dossier._read", return_value=changing):
            with self.assertRaisesRegex(Refusal, "CANONICAL_HEAD_DRIFT"):
                inspect_dossier(self.raw, expected_plan_sha256=self.pin, root=self.repo,
                                mode="LOCAL_MAIN_ONLY")
        self.assertEqual((changing.read_count, changing.head_count), (7, 2))

    def test_wrong_mode_wrong_pin_and_unapproved_cli_option_do_not_read(self):
        with patch("jarvis.m04_dossier._read", side_effect=AssertionError("opened source")):
            with self.assertRaisesRegex(Refusal, "M04_DOSSIER_MODE"):
                inspect_dossier(self.raw, expected_plan_sha256=self.pin, root=self.repo,
                                mode="HISTORICAL_CAPTURE_ONLY")
            with self.assertRaisesRegex(Refusal, "M04_DOSSIER_PIN"):
                inspect_dossier(self.raw+b" ", expected_plan_sha256=self.pin, root=self.repo,
                                mode="LOCAL_MAIN_ONLY")
        proc = self.cli("--repo-root", str(self.repo), "--dossier", str(self.work / "missing"),
                        "--expected-plan-sha256", self.pin, "--github-live")
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))

    def test_request_shape_ambiguity_fails_closed_even_with_a_hash(self):
        for fields in ({"schema": SCHEMA + "X"}, {"max_lines": 12}, {"request_origin": "fixture-only"},
                       {"source": "/tmp/file"}, {"primary_queries": ["foo", "bar"]},
                       {"primary_queries": ["L06", DENY]},
                       {"minimum_contents": True}, {"mode": "LIVE_GITHUB_GET_ONLY"},
                       {"objective": "Source\x1b[0m"}):
            with self.subTest(fields=fields):
                raw = canonical(dict(self.body, **fields)).encode()
                with self.assertRaises(Refusal):
                    parse_dossier(raw, expected_plan_sha256=digest(raw))
        roots = [dict(self.body["sources"][0], queries=[1, 2]),
                 dict(self.body["sources"][0], queries=["same"]*2),
                 dict(self.body["sources"][0], queries=list("abcde")),
                 dict(self.body["sources"][0], path="x/../y"),
                 dict(self.body["sources"][0], path="different.md", sha256="d"*64)]
        for row in roots:
            with self.subTest(row=row):
                raw = canonical(dict(self.body, sources=[*self.body["sources"], row])).encode()
                with self.assertRaises(Refusal):
                    parse_dossier(raw, expected_plan_sha256=digest(raw))

    def test_profile_screen_refuses_extra_paths_or_pages_not_the_manual_result(self):
        prototype = dict(search=[dict(matching_lines=1)])
        over = [dict(prototype, segments=32, path=str(n)) for n in range(8)]
        result = _screen(dict(sources=over))
        self.assertEqual(result["reasons"], ["MORE_THAN_SEVEN_SOURCES", "OBSERVATION_LIMIT_EXCEEDED"])
        self.assertEqual(result["logical_observations"], 264)
        self.assertFalse(result["permission_granted"])
        self.assertEqual(result["native_receipt"], "NOT_CREATED")

    def test_one_missing_term_is_not_erased_by_positive_result_on_same_piece(self):
        mode = "LOCAL_MAIN_ONLY"
        result = inspect_dossier(self.raw, expected_plan_sha256=self.pin, root=self.repo, mode=mode)
        queries = {d["query"]: d for d in result["comparison"]["findings"]}
        self.assertEqual(queries[ABSENT]["absent_paths"], ["ETAT.md"])
        self.assertEqual(queries[ABSENT]["upper_bound"], 6)
        self.assertEqual(queries[ABSENT]["verdict"], "UNKNOWN")
        self.assertEqual(result["profile_screen"]["paths"][2]["status"], "HAS_LITERAL_MATCH")


if __name__ == "__main__":
    unittest.main()
