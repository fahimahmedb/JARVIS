"""Cross-role integration on actual M04 producer, with synthetic fixtures only."""
import copy
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dev.m04.run_dossier import request, ADMIT, DENY, ABSENT, SFD, PATHS
from jarvis.core import canonical, digest, Refusal
from jarvis.m04_dossier import inspect_dossier
from jarvis.m03_manual_handoff import bind, main, SCHEMA


def wire(value):
    return canonical(value).encode("utf-8")


class ManualHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as d:
            repo, _, cls.plan, cls.raw = request(Path(d))
            cls.pin = digest(cls.raw)
            cls.receipt = inspect_dossier(cls.raw, expected_plan_sha256=cls.pin, root=repo,
                                          mode=cls.plan["mode"])
            cls.wire = wire(cls.receipt)

    def test_actual_producer(self):
        out = bind(self.raw, self.pin, self.wire, expected_result_sha256=self.receipt["result_sha256"])
        self.assertEqual(out["schema"], SCHEMA)
        self.assertEqual(out["result_sha256"], self.receipt["result_sha256"])
        self.assertEqual(out["handoff_sha256"], digest(wire({k:v for k,v in out.items() if k != "handoff_sha256"})))
        self.assertFalse(out["mission_qualified"])
        self.assertFalse(out["authority_granted"])
        self.assertEqual(out["task_finish"], "NOT_EXECUTED")
        self.assertEqual(out["semantic_claim"], "UNKNOWN")
        self.assertEqual(out["review"], "PENDING_INDEPENDENT_CHECK")
        self.assertFalse(set(out) & {"lease","events","task","summary_fr","objective"})
        self.assertEqual(len(out["sources"]), 7)
        by_query = {f["query"]: f for f in out["findings"]}
        self.assertIn(SFD, by_query[DENY]["not_requested_paths"])
        self.assertNotIn(SFD, by_query[DENY]["absent_paths"])
        self.assertIn(PATHS[2], by_query[ABSENT]["absent_paths"])
        self.assertTrue(by_query[ADMIT]["references"])
        self.assertEqual(by_query[DENY]["references"], next(f["references"] for f in self.receipt["comparison"]["findings"] if f["query"] == DENY))

    def test_command_on_artifacts(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            plan_file, receipt_file = root / "plan.json", root / "receipt.json"
            plan_file.write_bytes(self.raw); receipt_file.write_bytes(self.wire)
            args = ["--plan", str(plan_file), "--expected-plan-sha256", self.pin, "--receipt", str(receipt_file)]
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(out.getvalue())["result_sha256"], self.receipt["result_sha256"])
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(main(args + ["--expected-result-sha256", "0"*64]), 2)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("no review handoff", err.getvalue())

    def test_separate_pins(self):
        with self.assertRaises(Refusal): bind(self.raw, "0"*64, self.wire)
        with self.assertRaises(Refusal): bind(self.raw, self.pin, self.wire, expected_result_sha256="1"*64)

    def test_not_requested_is_not_absent(self):
        r = copy.deepcopy(self.receipt)
        f = next(f for f in r["comparison"]["findings"] if f["query"] == DENY)
        f["absent_paths"].append(f["not_requested_paths"].pop())
        del r["result_sha256"]; r["result_sha256"] = digest(wire(r))
        with self.assertRaisesRegex(Refusal, "PARTITION"): bind(self.raw, self.pin, wire(r))

    def test_wrong_document_same_positive_count(self):
        r = copy.deepcopy(self.receipt)
        f = next(f for f in r["comparison"]["findings"] if f["query"] == DENY)
        p = f["references"][0]
        p["source_sha256"] = self.plan["sources"][-1]["sha256"]
        del r["result_sha256"]; r["result_sha256"] = digest(wire(r))
        with self.assertRaisesRegex(Refusal, "REF_PIN"): bind(self.raw, self.pin, wire(r))

    def test_invalid_claims(self):
        for key, value in (("authority_granted", True), ("mission_qualified", True), ("task_finish","DONE")):
            with self.subTest(key=key):
                r = dict(self.receipt); r[key] = value; del r["result_sha256"]; r["result_sha256"] = digest(wire(r))
                with self.assertRaisesRegex(Refusal, "SCOPE"): bind(self.raw, self.pin, wire(r))

    def test_partial_coverage_and_bounds(self):
        r = copy.deepcopy(self.receipt)
        f = next(f for f in r["comparison"]["findings"] if f["query"] == ABSENT)
        self.assertLess(f["lower_bound"], f["upper_bound"])
        f["upper_bound"] = f["lower_bound"]
        del r["result_sha256"]; r["result_sha256"] = digest(wire(r))
        with self.assertRaisesRegex(Refusal, "BOUNDS"): bind(self.raw, self.pin, wire(r))


if __name__ == "__main__":
    unittest.main()
