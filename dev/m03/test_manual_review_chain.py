"""Single-command integration: M04 actual reader, M03 handoff, M06 independent check."""
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dev.m04.run_dossier import request, PATHS, ADMIT
from jarvis.core import canonical, digest
from jarvis.m03_manual_review_chain import main


class ManualReviewCommand(unittest.TestCase):
    def test_one_command_on_two_distinct_synthetic_dossiers(self):
        for changed in (False, True):
            with self.subTest(changed=changed), TemporaryDirectory() as d:
                base = Path(d)
                root, _, _, raw = request(base, counterfactual=changed)
                plan = base / "plan.json"; plan.write_bytes(raw)
                args = ["--plan", str(plan), "--expected-plan-sha256", digest(raw), "--repo-root", str(root)]
                stream = io.StringIO()
                with redirect_stdout(stream):
                    self.assertEqual(main(args), 0)
                data = json.loads(stream.getvalue())
                self.assertEqual(data["status"], "LITERAL_FIELDS_RECOMPUTED")
                self.assertEqual(data["counts"]["paths"], 7)
                self.assertEqual(data["counts"]["queries"], 5)
                self.assertEqual(data["counts"]["bytes"], 696062)
                self.assertEqual(data["counts"]["references"], 8 if changed else 7)
                self.assertEqual(data["counts"]["displayed_coordinates"], 8 if changed else 7)
                self.assertEqual(data["semantic_claim"], "UNKNOWN")
                self.assertFalse(data["authority_granted"] or data["mission_qualified"] or data["model_used"])
                self.assertEqual(data["task_finish"], "NOT_EXECUTED")
                self.assertNotIn(ADMIT, stream.getvalue())
                self.assertNotIn(PATHS[0], stream.getvalue())
                self.assertEqual(data["report_sha256"], digest(canonical({k:v for k,v in data.items() if k != "report_sha256"}).encode()))
                if not changed:
                    original = data
                else:
                    for k in ("commit","plan_sha256","source_receipt_sha256","handoff_sha256",
                              "literal_review_sha256","report_sha256"):
                        self.assertNotEqual(data[k], original[k])

    def test_historical_capture_one_command(self):
        from tests.test_m06_literal_archive import archived_fixture
        with TemporaryDirectory() as d:
            base=Path(d); cap, _, _, raw=archived_fixture(base)
            path=base / "capture-plan.json"; path.write_bytes(raw)
            out=io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["--plan", str(path), "--expected-plan-sha256", digest(raw),
                                      "--capture", str(cap)]), 0)
            report=json.loads(out.getvalue())
            self.assertEqual(report["mode"],"HISTORICAL_CAPTURE_ONLY")
            self.assertEqual(report["counts"]["paths"],7)
            self.assertEqual(report["counts"]["displayed_coordinates"],7)
            self.assertEqual(report["source_receipt_sha256"],
                             "2c9d8605f86cdf1cf234ce338732a0c25f82c966f63556efa096057916613406")
            self.assertEqual(report["handoff_sha256"],
                             "203a965ee6c732abd5e2b9c25bbea7e8ce9919d35dae696e4d505f6e4cfac244")
            self.assertFalse(report["mission_qualified"])

    def test_no_report_on_input_mismatch(self):
        with TemporaryDirectory() as d:
            base = Path(d); root, _, _, raw = request(base)
            plan = base / "plan.json"; plan.write_bytes(raw)
            for args in (["--expected-plan-sha256", "0"*64, "--repo-root", str(root)],
                         ["--expected-plan-sha256", digest(raw), "--capture", str(root)]):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(main(["--plan", str(plan)] + args), 2)
                self.assertFalse(out.getvalue())
                self.assertIn("no completion report", err.getvalue())
