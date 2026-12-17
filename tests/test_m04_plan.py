"""Acceptance tests for the pinned manual operator handoff. No external traffic."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dev.m04.owner_scenario import _prepare, _run_git, material
from jarvis.core import Refusal, canonical, digest
from jarvis.m04_plan import main, inspect_plan, parse_plan, PLAN, MAX_BYTES


class FrozenPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="m04-plan-tests-")
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        cls.data = material()
        cls.repo, cls.commit, rows = _prepare(cls.root, cls.data)
        cls.plan = dict(schema=PLAN, repository="fahimahmedb/JARVIS", mode="LOCAL_MAIN_ONLY",
                        objective="Rapprocher les deux libellés, sans conclusion automatique.",
                        commit=cls.commit, sources=[dict(path=x["path"], blob=x["blob_oid"]) for x in rows],
                        queries=["L06=ADMIS", "L06=REFUSÉ", "L06=REPORTÉ", "L06"],
                        minimum_contents=2, max_lines=5)
        cls.raw = (canonical(cls.plan) + "\n").encode()
        cls.pin = digest(cls.raw)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="case-", dir=self.root)
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.planfile = self.work / "request.json"
        self.planfile.write_bytes(self.raw)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-S", "-m", "jarvis.m04_plan", *args],
            cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True,
            env={"PATH": os.defpath, "LANG": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"},
            timeout=15, check=False)

    def options(self):
        return ["--repo-root", str(self.repo), "--plan", str(self.planfile),
                "--expected-plan-sha256", self.pin]

    def test_real_entrypoint_freezes_scope_and_produces_deterministic_receipt(self):
        a, b = [self.cli(*self.options()) for _ in range(2)]
        self.assertEqual((a.returncode, a.stderr, b.returncode, b.stderr), (0, "", 0, ""))
        self.assertEqual(a.stdout, b.stdout)
        output = json.loads(a.stdout)
        signature = output.pop("result_sha256")
        self.assertEqual(signature, digest(canonical(output).encode()))
        self.assertEqual(output["plan_sha256"], self.pin)
        self.assertEqual(output["objective"], self.plan["objective"])
        self.assertEqual(output["mode"], "LOCAL_MAIN_ONLY")
        self.assertEqual(output["remote_freshness"], "NOT_ESTABLISHED_BY_THIS_COMMAND")
        self.assertEqual(output["commit"], self.commit)
        self.assertEqual(output["total_bytes"], 218481)
        self.assertEqual([x["lower_bound"] for x in output["comparison"]["findings"]], [4, 3, 0, 7])
        self.assertEqual([x["upper_bound"] for x in output["comparison"]["findings"]], [4, 3, 0, 7])
        self.assertFalse(output["authority_granted"] or output["mission_qualified"] or output["model_used"])
        self.assertEqual(output["task_finish"], "NOT_EXECUTED")
        self.assertNotIn(str(self.work), a.stdout)
        self.assertNotIn(str(self.repo), a.stdout)
        self.assertNotIn("lecture contrôlée", a.stdout)
        self.assertNotIn("lecture contr\\u00f4l\\u00e9e", a.stdout)
        self.assertEqual(_run_git(self.repo, "status", "--porcelain"), "")
        text = self.cli(*self.options(), "--texte")
        self.assertEqual((text.returncode, text.stderr), (0, ""))
        self.assertTrue(text.stdout.startswith("À rapprocher"))
        self.assertIn(signature, text.stdout)
        self.assertIn("ETAT.md:2254", text.stdout)
        self.assertNotIn("Pièce fictive", text.stdout)

    def test_actual_reader_gets_only_the_selected_members_once(self):
        from jarvis.memory import GitMemory
        reads = []
        method = GitMemory.read_document

        def observe(mem, grant, path):
            reads.append((grant.commit, path))
            return method(mem, grant, path)

        shrunk = deepcopy(self.plan)
        shrunk["sources"] = [s for s in shrunk["sources"] if s["path"] in ("MANDAT.md", "ETAT.md")]
        raw = canonical(shrunk).encode()
        with patch.object(GitMemory, "read_document", new=observe):
            value = inspect_plan(raw, expected_plan_sha256=digest(raw), root=self.repo,
                                 mode="LOCAL_MAIN_ONLY")
        self.assertEqual(reads, [(self.commit, "MANDAT.md"), (self.commit, "ETAT.md")])
        self.assertEqual([r["path"] for r in value["sources"]], ["MANDAT.md", "ETAT.md"])
        self.assertEqual([x["lower_bound"] for x in value["comparison"]["findings"]], [1, 1, 0, 2])

    def test_change_in_plan_bytes_is_refused_before_any_source_access(self):
        self.planfile.write_bytes(self.raw + b"\n")
        out, err = StringIO(), StringIO()
        with patch("jarvis.m04_plan.GitMemory", side_effect=AssertionError("unnecessary read")), \
                redirect_stdout(out), redirect_stderr(err):
            code = main(self.options())
        self.assertEqual((code, out.getvalue()), (2, ""))
        self.assertEqual(json.loads(err.getvalue())["status"], "BLOCK")

    def test_shape_refuses_extra_policy_and_invalid_selection_even_with_matching_digest(self):
        cases = [
            {"root": "/etc"}, {"execute": ["echo", "no"]}, {"repo_url": "https://example.invalid/x"},
            {"repository": "other/private"}, {"mode": "LIVE_GITHUB_GET_ONLY"}, {"minimum_contents": True},
            {"max_lines": 21}, {"objective": "Ordre\x1b[0m"},
            {"queries": ["OK", "NON-OK"]}, {"queries": ["", "autre"]}, {"queries": ["A", ["B"]]},
            {"sources": [{"path": "../a", "blob": "c" * 40}]},
            {"sources": [self.plan["sources"][0]] * 2},
            {"sources": [{"path": "ok.md", "blob": "A" * 40}]},
            {"sources": [], "minimum_contents": 1},
        ]
        for change in cases:
            with self.subTest(change=change):
                raw = canonical(dict(self.plan, **change)).encode()
                with self.assertRaises((Refusal, ValueError)):
                    parse_plan(raw, expected_plan_sha256=digest(raw))
        # Invalid body claimed by separately supplied digest still fails closed.
        for raw in (b"{}", b"{\"schema\":1,\"schema\":2}", b"\xff", b" " * (MAX_BYTES + 1)):
            with self.subTest(prefix=raw[:12]):
                with self.assertRaises((Refusal, ValueError)):
                    parse_plan(raw, expected_plan_sha256=digest(raw))

    def test_capture_is_not_a_local_substitute_before_any_data_access(self):
        raw = canonical(dict(self.plan, mode="HISTORICAL_CAPTURE_ONLY")).encode()
        with patch("jarvis.m04_plan.GitMemory", side_effect=AssertionError("wrong mode")), \
                patch("jarvis.m04_plan.capture_reader", side_effect=AssertionError("wrong mode")):
            with self.assertRaisesRegex(Refusal, "M04_PLAN_MODE"):
                inspect_plan(raw, expected_plan_sha256=digest(raw), root=self.repo,
                             mode="LOCAL_MAIN_ONLY")
        r = self.cli(*self.options(), "--github-live")
        self.assertEqual((r.returncode, r.stdout), (2, ""))

    def test_unmatched_main_or_blob_has_no_partial_report(self):
        for changed in (
            dict(self.plan, commit="1" * 40),
            dict(self.plan, sources=[*self.plan["sources"][:-1],
                                     dict(self.plan["sources"][-1], blob="f" * 40)]),
        ):
            raw = canonical(changed).encode()
            self.planfile.write_bytes(raw)
            proc = self.cli(*self.options()[:-1], digest(raw))
            self.assertEqual((proc.returncode, proc.stdout), (2, ""))
            self.assertEqual(json.loads(proc.stderr)["status"], "BLOCK")

    def test_symlink_fifo_and_extra_input_not_read(self):
        second = self.work / "other.json"
        self.planfile.rename(second)
        self.planfile.symlink_to(second)
        for link in (self.planfile, self.work / "plan-fifo"):
            if link.name == "plan-fifo":
                os.mkfifo(link, 0o600)
            proc = self.cli("--repo-root", str(self.repo), "--plan", str(link),
                            "--expected-plan-sha256", self.pin)
            self.assertEqual((proc.returncode, proc.stdout), (2, ""))
        result = self.cli(*self.options(), "--capture", str(self.work))
        self.assertEqual((result.returncode, result.stdout), (2, ""))

    def test_exact_pinned_capture_returns_no_current_authority(self):
        from test_m04_github_reader import GitHubReaderTests

        fixture = GitHubReaderTests("test_exact_membership_and_pagination")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        root = self.work / "capture"
        root.mkdir()
        ref = fixture.get(fixture.prefix + "ref/heads/main")
        commit = fixture.get(fixture.prefix + "commits/" + fixture.commit)
        trees, oid = {}, commit["tree"]["sha"]
        for part in fixture.path.split("/"):
            tree = fixture.get(fixture.prefix + "trees/" + oid)
            trees[oid] = tree
            oid = next(row["sha"] for row in tree["tree"] if row["path"] == part)
        meta = dict(repository="fahimahmedb/JARVIS", initial=ref, final=ref, commit=commit, trees=trees)
        (root / "github-real-meta.json").write_text(json.dumps(meta))
        (root / ("github-real-blob-" + oid + ".json")).write_text(json.dumps(
            fixture.get(fixture.prefix + "blobs/" + oid)))
        doc = dict(self.plan, mode="HISTORICAL_CAPTURE_ONLY", commit=fixture.commit,
                   sources=[dict(path=fixture.path, blob=oid)],
                   queries=["BLOCK_LATE", "ABSENT_TERM"], minimum_contents=1)
        raw = canonical(doc).encode()
        result = inspect_plan(raw, expected_plan_sha256=digest(raw), root=root,
                              mode="HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(result["mode"], "HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(result["remote_freshness"], "NOT_ESTABLISHED_BY_THIS_COMMAND")
        self.assertFalse(result["authority_granted"])
        self.assertEqual([f["verdict"] for f in result["comparison"]["findings"]], ["MET", "BELOW"])
        self.assertIn("capture historique", result["summary_fr"])
        self.assertNotIn(str(root), canonical(result))


if __name__ == "__main__":
    unittest.main()
