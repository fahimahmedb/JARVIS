"""The offline manual pilot answers a literal question without new permissions."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis import owner_document
from jarvis.core import Refusal


class OwnerBriefTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="m04-findings-")
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "synthetic"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.sources = {
            "decision.md": "Lecture : oui\nDéploiement : non\nLecture : oui\n",
            "copie.md": "Lecture : oui\nDéploiement : non\nLecture : oui\n",
            "preuve.txt": "Lecture : observée\n",
        }
        for path, data in self.sources.items():
            (self.repo / path).write_bytes(data.encode())
        self.git("add", "-A")
        self.git("commit", "-qm", "Synthetic D04")
        self.commit = self.git("rev-parse", "HEAD")
        self.args = ["--repo-root", str(self.repo), "--commit", self.commit]
        for path in self.sources:
            self.args.extend(["--source", path + "=" + self.git("rev-parse", "HEAD:" + path)])

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null", "-c",
             "user.name=Fixture", "-c", "user.email=fixture@local.invalid", *args],
            cwd=self.repo, text=True, env={"PATH": os.defpath, "LANG": "C",
                                         "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                                         "GIT_TERMINAL_PROMPT": "0"}).strip()

    def cli(self, *extra):
        # Exercise the actual module entry point, not just its parser.
        return subprocess.run(
            [sys.executable, "-B", "-S", "-m", "jarvis.owner_document", *self.args, *extra],
            cwd=Path(__file__).resolve().parents[1], text=True,
            env={"PATH": os.defpath, "LANG": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"},
            timeout=15, capture_output=True, check=False)

    def test_questions_on_three_paths_two_contents_and_no_duplicate_credit(self):
        initial = self.git("status", "--porcelain")
        options = ("--find", "Lecture", "--find", "Déploiement", "--find", "Absent",
                   "--find", "lecture", "--limit", "1")
        proc = self.cli(*options, "--minimum-contents", "2")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        result = json.loads(proc.stdout)
        brief = result.pop("literal_brief")
        # No regression of the original report or any of its exact excerpts.
        self.assertEqual(result, json.loads(self.cli(*options).stdout))
        self.assertEqual(brief["minimum_distinct_contents"], 2)
        self.assertEqual((brief["paths"], brief["distinct_contents"]), (3, 2))
        self.assertEqual(brief["independence"], "UNKNOWN")
        self.assertEqual(brief["semantic_claim"], "UNKNOWN")
        self.assertFalse(brief["authority_granted"])
        first, second, absent, lowercase = brief["findings"]
        self.assertEqual(first["verdict"], "MET")
        self.assertEqual((first["lower_bound"], first["upper_bound"]), (2, 2))
        self.assertEqual(first["matching_paths"], list(self.sources))
        self.assertEqual(first["references"][0]["lines_shown"], [3])
        self.assertEqual(first["references"][0]["lines_omitted"], 1)
        self.assertEqual(second["verdict"], "BELOW")
        self.assertIn("2 chemins", second["summary_fr"])
        self.assertEqual((second["lower_bound"], second["upper_bound"]), (1, 1))
        self.assertEqual(second["matching_paths"], ["decision.md", "copie.md"])
        self.assertEqual(second["absent_paths"], ["preuve.txt"])
        self.assertEqual(second["references"][0]["lines_shown"], [2])
        self.assertEqual(second["references"][0]["blob"], self.git("rev-parse", "HEAD:decision.md"))
        self.assertEqual(second["references"][0]["source_sha256"], result["sources"][0]["sha256"])
        for item in (absent, lowercase):
            self.assertEqual(item["verdict"], "BELOW")
            self.assertEqual(item["upper_bound"], 0)
            self.assertEqual(item["references"], [])
        self.assertEqual(self.git("status", "--porcelain"), initial)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.commit)

    def test_compare_disagreement_visible_even_below_threshold_without_document_text(self):
        # The second literal occurs once, not enough to pass 2. Never discard it.
        proc = self.cli("--minimum-contents", "2", "--compare-fr", "--find", "Lecture : oui",
                        "--find", "Lecture : observée", "--find", "Déploiement", "--limit", "1")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertTrue(proc.stdout.startswith("À rapprocher"))
        self.assertIn(self.commit, proc.stdout)
        self.assertIn("3 chemins ; 2 contenus distincts", proc.stdout)
        self.assertIn("decision.md:3 (+1 non affichée)", proc.stdout)
        self.assertIn("copie.md:3 (+1 non affichée)", proc.stdout)
        self.assertIn("preuve.txt:1", proc.stdout)
        self.assertIn("seuil non atteint", proc.stdout)
        self.assertIn("Complément", proc.stdout)
        self.assertIn("aucune autorisation", proc.stdout)
        self.assertNotIn("Déploiement : non", proc.stdout)  # raw source stays out

    def test_compare_alternatives_and_terminal_controls(self):
        for left, right, expected in (("Lecture", "Absent", "Premier libellé seul"),
                                      ("Absent", "Lecture", "Second libellé seul"),
                                      ("Absent", "Autre", "Aucun des deux libellés")):
            proc = self.cli("--minimum-contents", "1", "--compare-fr", "--find", left, "--find", right)
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            self.assertTrue(proc.stdout.startswith(expected))
            self.assertIn("sens non vérifié", proc.stdout)
        controls = "non\u202eVISIBLE\u2028X\x85"
        proc = self.cli("--minimum-contents", "1", "--compare-fr", "--find", controls, "--find", "Lecture")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertIn(repr(controls), proc.stdout)
        for invisible in ("\u202e", "\u2028", "\x85"):
            self.assertNotIn(invisible, proc.stdout)

    def test_compare_refuses_ambiguous_pairs_live_or_lost_pages_before_read(self):
        base = ["--compare-fr", "--minimum-contents", "2"]
        pair = ["--find", "Lecture", "--find", "Déploiement"]
        for args in [self.args + base + ["--find", "Lecture"],
                     self.args + base + ["--find", "Lecture", "--find", "Lecture : non"],
                     self.args + base + ["--find", " ", "--find", "Autre"],
                     self.args + base + pair + ["--page", "copie.md=0"],
                     self.args + pair + ["--compare-fr"],
                     ["--github-live", "--confirm-read-only", *self.args[2:], *base, *pair]]:
            with self.subTest(args=args):
                out, err = io.StringIO(), io.StringIO()
                with patch.object(owner_document, "inspect_live", side_effect=AssertionError("not offline")), \
                        patch.object(owner_document, "GitMemory", side_effect=AssertionError("unnecessary access")), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = owner_document.main(args)
                self.assertEqual((code, out.getvalue()), (2, ""))
                self.assertEqual(json.loads(err.getvalue())["status"], "BLOCK")

    def test_no_partial_output_on_failed_source_or_invalid_threshold(self):
        for extra in [("--find", "Lecture", "--source", "missing.md=" + "0" * 40),
                      ("--find", "Lecture", "--minimum-contents", "0"),
                      ("--find", "Lecture", "--minimum-contents", "4"),
                      ("--find", "Lecture", "--minimum-contents", "not-a-number"), ()]:
            with self.subTest(extra=extra):
                proc = self.cli("--minimum-contents", "2", *extra)
                self.assertEqual((proc.returncode, proc.stdout), (2, ""))
                self.assertEqual(json.loads(proc.stderr)["status"], "BLOCK")

    def test_historical_capture_scope_and_provenance(self):
        from test_m04_github_reader import GitHubReaderTests
        f = GitHubReaderTests("test_exact_membership_and_pagination")
        self.addCleanup(f.doCleanups)
        f.setUp()
        capture = self.repo.parent / "capture"
        capture.mkdir()
        ref = f.get(f.prefix + "ref/heads/main")
        commit = f.get(f.prefix + "commits/" + f.commit)
        oid, trees = commit["tree"]["sha"], {}
        for component in f.path.split("/"):
            tree = f.get(f.prefix + "trees/" + oid)
            trees[oid] = tree
            oid = next(item["sha"] for item in tree["tree"] if item["path"] == component)
        meta = dict(repository="fahimahmedb/JARVIS", initial=ref, final=ref, commit=commit, trees=trees)
        (capture / "github-real-meta.json").write_text(json.dumps(meta))
        (capture / ("github-real-blob-" + oid + ".json")).write_text(json.dumps(f.get(f.prefix + "blobs/" + oid)))
        self.args = ["--capture", str(capture), "--commit", f.commit, "--source", f.path + "=" + oid]
        proc = self.cli("--minimum-contents", "1", "--find", "BLOCK_LATE")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        result = json.loads(proc.stdout)
        self.assertEqual(result["literal_brief"]["mode"], "HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(result["remote_freshness"], "NOT_ESTABLISHED_BY_THIS_COMMAND")
        self.assertEqual(result["literal_brief"]["review"], "NO_INDEPENDENT_REVIEW")
        self.assertEqual(result["literal_brief"]["findings"][0]["verdict"], "MET")
        text = self.cli("--compare-fr", "--minimum-contents", "1", "--find", "BLOCK_LATE", "--find", "Absent")
        self.assertEqual((text.returncode, text.stderr), (0, ""))
        self.assertIn("capture historique", text.stdout)
        self.assertIn("actualité distante non vérifiée", text.stdout)

    def test_same_content_cannot_disagree_on_matching_line_count(self):
        from jarvis.m04_findings import owner_brief
        report = json.loads(self.cli("--find", "Lecture").stdout)
        copy = report["sources"][1]["search"][0]
        copy.update(matching_lines=0, shown=0, omitted=0, matches=[])
        with self.assertRaisesRegex(Refusal, "IDENTICAL_CONTENT_CONFLICT"):
            owner_brief(report, minimum_contents=2)

    def test_live_request_refused_before_any_reader(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(owner_document, "inspect_live", side_effect=AssertionError("not offline")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = owner_document.main(["--github-live", "--confirm-read-only", *self.args[2:],
                                      "--find", "Lecture", "--minimum-contents", "1"])
        self.assertEqual((rc, out.getvalue()), (2, ""))
        self.assertEqual(json.loads(err.getvalue())["status"], "BLOCK")


if __name__ == "__main__":
    unittest.main()
